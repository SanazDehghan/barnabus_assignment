import hashlib
import pandas as pd
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, Any
from fastapi import UploadFile
from app.repositories.dataset_repository import DatasetRepository
from app.repositories.lineage_repository import LineageRepository
from app.database.connection import get_db_context
from app.core.config import settings
from app.core.logging import get_logger
from app.core.errors import DatabaseException

logger = get_logger(__name__)


class IngestionService:
    """Service for handling data ingestion operations."""

    def __init__(self):
        self.raw_data_path = Path(settings.RAW_DATA_PATH)
        self.lineage_data_path = Path(settings.LINEAGE_DATA_PATH)

        # Ensure directories exist
        self.raw_data_path.mkdir(parents=True, exist_ok=True)
        self.lineage_data_path.mkdir(parents=True, exist_ok=True)

    async def ingest_csv(
            self,
            file: UploadFile,
            dataset_name: str
    ) -> Dict[str, Any]:
        """
        Ingest CSV file into the database.

        Args:
            file: Uploaded CSV file
            dataset_name: Name of the dataset

        Returns:
            Dictionary with ingestion results
        """
        logger.info(f"Starting ingestion for dataset '{dataset_name}'")

        # Read file content
        file_content = await file.read()
        file_md5 = self._calculate_md5(file_content)

        # Check idempotency - has this file been ingested before?
        with get_db_context() as db:
            lineage_repo = LineageRepository(db)
            existing_lineage = lineage_repo.get_by_file_md5(file_md5)

            if existing_lineage:
                logger.info(f"File already ingested (MD5: {file_md5})")
                return {
                    "status": "skipped",
                    "message": "File already ingested",
                    "dataset_name": dataset_name,
                    "file_md5": file_md5,
                    "previous_ingestion": existing_lineage.to_dict()
                }

        # Save raw file
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        dataset_dir = self.raw_data_path / dataset_name
        dataset_dir.mkdir(parents=True, exist_ok=True)

        raw_file_path = dataset_dir / f"{timestamp}.csv"
        with open(raw_file_path, 'wb') as f:
            f.write(file_content)
        logger.info(f"Raw file saved to {raw_file_path}")

        # Parse CSV
        try:
            df = pd.read_csv(raw_file_path)
        except Exception as e:
            logger.error(f"Failed to parse CSV: {e}")
            raise DatabaseException(f"Invalid CSV file: {str(e)}")

        if df.empty:
            raise DatabaseException("CSV file is empty")

        # Detect column types
        columns = self._detect_column_types(df)
        table_name = f"dataset_{dataset_name}"

        # Insert data into database
        with get_db_context() as db:
            dataset_repo = DatasetRepository(db)
            lineage_repo = LineageRepository(db)

            # Create or recreate table
            if dataset_repo.table_exists(table_name):
                logger.info(f"Table '{table_name}' already exists, will append data")
            else:
                dataset_repo.create_table_from_columns(table_name, columns)

            # Convert DataFrame to list of dicts
            data = df.to_dict('records')

            # Insert data
            row_count = dataset_repo.insert_data(table_name, data)

            # Create lineage record
            lineage = lineage_repo.create_lineage(
                dataset_name=dataset_name,
                table_name=table_name,
                columns=columns,
                row_count=row_count,
                file_md5=file_md5,
                source="upload",
                status="success"
            )

            # Save lineage JSON
            self._save_lineage_json(dataset_name, timestamp, lineage.to_dict())

            logger.info(f"Ingestion completed for dataset '{dataset_name}': {row_count} rows")

            return {
                "status": "success",
                "message": f"Ingested {row_count} rows",
                "dataset_name": dataset_name,
                "table_name": table_name,
                "row_count": row_count,
                "columns": columns,
                "file_md5": file_md5,
                "raw_file_path": str(raw_file_path),
                "lineage": lineage.to_dict()
            }

    def _detect_column_types(self, df: pd.DataFrame) -> Dict[str, str]:
        """
        Detect SQL column types from pandas DataFrame.

        Args:
            df: Pandas DataFrame

        Returns:
            Dictionary mapping column names to SQL types
        """
        type_mapping = {
            'int64': 'INTEGER',
            'float64': 'DOUBLE PRECISION',
            'bool': 'BOOLEAN',
            'datetime64[ns]': 'TIMESTAMP',
            'object': 'TEXT'
        }

        columns = {}
        for col_name in df.columns:
            dtype = str(df[col_name].dtype)
            sql_type = type_mapping.get(dtype, 'TEXT')
            columns[col_name] = sql_type

        return columns

    def _calculate_md5(self, content: bytes) -> str:
        """Calculate MD5 hash of file content."""
        return hashlib.md5(content).hexdigest()

    def _save_lineage_json(
            self,
            dataset_name: str,
            timestamp: str,
            lineage_data: Dict[str, Any]
    ) -> None:
        """Save lineage information as JSON file."""
        lineage_dir = self.lineage_data_path / dataset_name
        lineage_dir.mkdir(parents=True, exist_ok=True)

        lineage_file = lineage_dir / f"{timestamp}_lineage.json"
        with open(lineage_file, 'w') as f:
            json.dump(lineage_data, f, indent=2)

        logger.info(f"Lineage JSON saved to {lineage_file}")