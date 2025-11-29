from typing import List, Dict, Any
from app.repositories.lineage_repository import LineageRepository
from app.repositories.dataset_repository import DatasetRepository
from app.database.connection import get_db_context
from app.core.config import settings
from app.core.logging import get_logger
from datetime import datetime, timezone
logger = get_logger(__name__)


class MaintenanceService:
    """Service for maintenance operations like archiving stale datasets."""

    def archive_stale_datasets(self, days: int = None) -> Dict[str, Any]:
        """
        Archive datasets that haven't been updated in specified days.

        Args:
            days: Number of days to consider as stale (default from settings)

        Returns:
            Dictionary with archiving results
        """
        if days is None:
            days = settings.ARCHIVE_STALE_DAYS

        logger.info(f"Starting archive process for datasets stale for {days} days")

        archived_datasets = []
        failed_datasets = []

        with get_db_context() as db:
            lineage_repo = LineageRepository(db)
            dataset_repo = DatasetRepository(db)

            # Find stale datasets
            stale_lineages = lineage_repo.get_stale_datasets(days)
            logger.info(f"Found {len(stale_lineages)} stale datasets")

            for lineage in stale_lineages:
                dataset_name = lineage.dataset_name
                table_name = lineage.table_name

                try:
                    # Move table to archive schema
                    if dataset_repo.table_exists(table_name):
                        dataset_repo.move_table_to_archive(
                            table_name,
                            settings.ARCHIVE_SCHEMA_NAME
                        )

                        # Mark lineage as archived
                        lineage_repo.mark_as_archived(dataset_name)

                        archived_datasets.append({
                            "dataset_name": dataset_name,
                            "table_name": table_name,
                            "last_ingestion": lineage.ingestion_timestamp.isoformat(),
                            "row_count": lineage.row_count,
                            "status": "archived"
                        })

                        logger.info(f"Archived dataset '{dataset_name}'")
                    else:
                        logger.warning(f"Table '{table_name}' not found, skipping")
                        failed_datasets.append({
                            "dataset_name": dataset_name,
                            "reason": "Table not found"
                        })

                except Exception as e:
                    logger.error(f"Failed to archive dataset '{dataset_name}': {e}")
                    failed_datasets.append({
                        "dataset_name": dataset_name,
                        "reason": str(e)
                    })

        result = {
            "archived_count": len(archived_datasets),
            "failed_count": len(failed_datasets),
            "threshold_days": days,
            "archived_datasets": archived_datasets,
            "failed_datasets": failed_datasets
        }

        logger.info(
            f"Archive process completed: {len(archived_datasets)} archived, "
            f"{len(failed_datasets)} failed"
        )

        return result

    def get_archivable_datasets(self, days: int = None) -> List[Dict[str, Any]]:
        """
        Get list of datasets that would be archived without actually archiving them.

        Args:
            days: Number of days to consider as stale (default from settings)

        Returns:
            List of datasets eligible for archiving
        """
        if days is None:
            days = settings.ARCHIVE_STALE_DAYS

        with get_db_context() as db:
            lineage_repo = LineageRepository(db)
            stale_lineages = lineage_repo.get_stale_datasets(days)

            return [
                {
                    "dataset_name": lineage.dataset_name,
                    "table_name": lineage.table_name,
                    "last_ingestion": lineage.ingestion_timestamp.isoformat(),
                    "row_count": lineage.row_count,
                    "days_since_update":( datetime.now(timezone.utc) - lineage.ingestion_timestamp
                    ).days
                }
                for lineage in stale_lineages
            ]



