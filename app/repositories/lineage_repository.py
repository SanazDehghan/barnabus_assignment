from sqlalchemy.orm import Session
from sqlalchemy import and_, func
from datetime import datetime, timedelta
from typing import List, Optional
from app.models.lineage import IngestionLineage
from app.core.logging import get_logger

logger = get_logger(__name__)


class LineageRepository:
    """Repository for lineage-related database operations."""

    def __init__(self, db: Session):
        self.db = db

    def create_lineage(
            self,
            dataset_name: str,
            table_name: str,
            columns: dict,
            row_count: int,
            file_md5: str,
            source: str = "upload",
            status: str = "success"
    ) -> IngestionLineage:
        """
        Create a new lineage record.

        Args:
            dataset_name: Name of the dataset
            table_name: Name of the database table
            columns: Column definitions as dictionary
            row_count: Number of rows ingested
            file_md5: MD5 hash of the source file
            source: Source of the data (default: "upload")
            status: Status of ingestion (default: "success")

        Returns:
            Created IngestionLineage object
        """
        lineage = IngestionLineage(
            dataset_name=dataset_name,
            table_name=table_name,
            columns=columns,
            row_count=row_count,
            file_md5=file_md5,
            source=source,
            status=status
        )

        self.db.add(lineage)
        self.db.commit()
        self.db.refresh(lineage)

        logger.info(f"Lineage record created for dataset '{dataset_name}'")
        return lineage

    def get_by_file_md5(self, file_md5: str) -> Optional[IngestionLineage]:
        """
        Get lineage record by file MD5 hash.

        Args:
            file_md5: MD5 hash of the file

        Returns:
            IngestionLineage object if found, None otherwise
        """
        return self.db.query(IngestionLineage).filter(
            IngestionLineage.file_md5 == file_md5
        ).first()

    def get_latest_by_dataset(self, dataset_name: str) -> Optional[IngestionLineage]:
        """
        Get the most recent lineage record for a dataset.

        Args:
            dataset_name: Name of the dataset

        Returns:
            Most recent IngestionLineage object if found, None otherwise
        """
        return self.db.query(IngestionLineage).filter(
            IngestionLineage.dataset_name == dataset_name
        ).order_by(IngestionLineage.ingestion_timestamp.desc()).first()

    def get_all_by_dataset(self, dataset_name: str) -> List[IngestionLineage]:
        """
        Get all lineage records for a dataset.

        Args:
            dataset_name: Name of the dataset

        Returns:
            List of IngestionLineage objects
        """
        return self.db.query(IngestionLineage).filter(
            IngestionLineage.dataset_name == dataset_name
        ).order_by(IngestionLineage.ingestion_timestamp.desc()).all()

    def get_stale_datasets(self, days: int) -> List[IngestionLineage]:
        """
        Get datasets that haven't been updated in the specified number of days.

        Args:
            days: Number of days to consider as stale

        Returns:
            List of most recent IngestionLineage objects for stale datasets
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days)

        # Subquery to get the latest ingestion timestamp for each dataset
        subquery = self.db.query(
            IngestionLineage.dataset_name,
            func.max(IngestionLineage.ingestion_timestamp).label('max_timestamp')
        ).filter(
            IngestionLineage.archived == False
        ).group_by(IngestionLineage.dataset_name).subquery()

        # Get lineage records that match the latest timestamp and are older than cutoff
        stale = self.db.query(IngestionLineage).join(
            subquery,
            and_(
                IngestionLineage.dataset_name == subquery.c.dataset_name,
                IngestionLineage.ingestion_timestamp == subquery.c.max_timestamp
            )
        ).filter(
            IngestionLineage.ingestion_timestamp < cutoff_date,
            IngestionLineage.archived == False
        ).all()

        return stale

    def mark_as_archived(self, dataset_name: str) -> int:
        """
        Mark all lineage records for a dataset as archived.

        Args:
            dataset_name: Name of the dataset

        Returns:
            Number of records updated
        """
        result = self.db.query(IngestionLineage).filter(
            IngestionLineage.dataset_name == dataset_name,
            IngestionLineage.archived == False
        ).update({
            'archived': True,
            'archived_at': datetime.utcnow()
        })

        self.db.commit()
        logger.info(f"Marked {result} lineage records as archived for dataset '{dataset_name}'")
        return result

    def get_all_active_datasets(self) -> List[str]:
        """
        Get list of all active (non-archived) dataset names.

        Returns:
            List of dataset names
        """
        results = self.db.query(IngestionLineage.dataset_name).filter(
            IngestionLineage.archived == False
        ).distinct().all()

        return [r[0] for r in results]