from fastapi import APIRouter, UploadFile, File, Form, HTTPException, status
from pydantic import BaseModel, Field
from typing import Dict, Any
from app.services.ingestion_service import IngestionService
from app.core.logging import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/ingest", tags=["ingestion"])


class IngestionResponse(BaseModel):
    """Response model for ingestion endpoint."""
    status: str
    message: str
    dataset_name: str
    table_name: str = None
    row_count: int = None
    columns: Dict[str, str] = None
    file_md5: str
    raw_file_path: str = None
    lineage: Dict[str, Any] = None
    previous_ingestion: Dict[str, Any] = None


@router.post("/", response_model=IngestionResponse, status_code=status.HTTP_200_OK)
async def ingest_csv(
        file: UploadFile = File(..., description="CSV file to ingest"),
        dataset_name: str = Form(..., description="Name of the dataset")
):
    """
    Ingest a CSV file into the database.

    This endpoint:
    - Saves the raw CSV file
    - Creates or updates a PostgreSQL table
    - Auto-detects column types
    - Tracks lineage information
    - Ensures idempotency using file MD5

    Args:
        file: CSV file to upload
        dataset_name: Name of the dataset (will create table as dataset_{name})

    Returns:
        Ingestion result with status, row count, and lineage information
    """
    # Validate file type
    if not file.filename.endswith('.csv'):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only CSV files are supported"
        )

    # Validate dataset name
    if not dataset_name.replace('_', '').isalnum():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dataset name must contain only alphanumeric characters and underscores"
        )

    logger.info(f"Received ingestion request for dataset '{dataset_name}'")

    try:
        ingestion_service = IngestionService()
        result = await ingestion_service.ingest_csv(file, dataset_name)
        return result

    except Exception as e:
        logger.error(f"Ingestion failed: {e}")
        raise