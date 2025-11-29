from fastapi import APIRouter, Query, status
from pydantic import BaseModel, Field
from typing import List, Dict, Any
from app.services.maintenance_service import MaintenanceService
from app.core.logging import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/maintenance", tags=["maintenance"])


class ArchivableDataset(BaseModel):
    """Model for a dataset eligible for archiving."""
    dataset_name: str
    table_name: str
    last_ingestion: str
    row_count: int
    days_since_update: int


class ArchivedDataset(BaseModel):
    """Model for an archived dataset."""
    dataset_name: str
    table_name: str
    last_ingestion: str
    row_count: int
    status: str


class ArchiveResponse(BaseModel):
    """Response model for archive operation."""
    archived_count: int
    failed_count: int
    threshold_days: int
    archived_datasets: List[ArchivedDataset]
    failed_datasets: List[Dict[str, str]] = []


@router.get("/archivable", response_model=List[ArchivableDataset], status_code=status.HTTP_200_OK)
async def get_archivable_datasets(
        days: int = Query(default=None, description="Number of days to consider as stale")
):
    """
    Get list of datasets eligible for archiving without actually archiving them.

    This endpoint allows you to preview which datasets would be archived
    based on the specified threshold.

    Args:
        days: Number of days of inactivity to consider a dataset stale.
              If not provided, uses the default from settings (ARCHIVE_STALE_DAYS).

    Returns:
        List of datasets that haven't been updated within the threshold period
    """
    logger.info(f"Retrieving archivable datasets (threshold: {days} days)")

    maintenance_service = MaintenanceService()
    archivable = maintenance_service.get_archivable_datasets(days)

    return archivable


@router.post("/archive_stale", response_model=ArchiveResponse, status_code=status.HTTP_200_OK)
async def archive_stale_datasets(
        days: int = Query(default=None, description="Number of days to consider as stale")
):
    """
    Archive datasets that haven't been ingested in the specified number of days.

    This endpoint:
    - Identifies datasets not updated within the threshold period
    - Moves their tables to the archive schema
    - Updates lineage records to mark them as archived

    Archiving helps maintain database performance by moving inactive data
    to a separate schema. The data is not deleted and can be accessed
    in the archive schema if needed.

    In production, this endpoint should be scheduled using:
    - Cron jobs
    - Celery Beat
    - Kubernetes CronJobs
    - Cloud scheduler services (AWS EventBridge, GCP Cloud Scheduler)

    Args:
        days: Number of days of inactivity to consider a dataset stale.
              If not provided, uses the default from settings (ARCHIVE_STALE_DAYS).

    Returns:
        Summary of archiving operation with counts and details
    """
    logger.info(f"Starting archive operation (threshold: {days} days)")

    try:
        maintenance_service = MaintenanceService()
        result = maintenance_service.archive_stale_datasets(days)

        logger.info(
            f"Archive operation completed: {result['archived_count']} archived, "
            f"{result['failed_count']} failed"
        )

        return result

    except Exception as e:
        logger.error(f"Archive operation failed: {e}")
        raise