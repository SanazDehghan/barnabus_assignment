from fastapi import APIRouter, status
from pydantic import BaseModel
from app.database.connection import check_database_connection
from app.services.cache_service import CacheService
from app.core.logging import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/health", tags=["health"])


class HealthResponse(BaseModel):
    """Response model for health check."""
    status: str
    database: str
    redis: str
    details: dict = {}


@router.get("/", response_model=HealthResponse, status_code=status.HTTP_200_OK)
async def health_check():
    """
    Check the health status of the application and its dependencies.

    This endpoint checks:
    - Database connection (PostgreSQL)
    - Redis connection

    Returns:
        Health status with connection details for each service
    """
    # Check database
    db_status = "healthy" if check_database_connection() else "unhealthy"

    # Check Redis
    cache_service = CacheService()
    redis_status = "healthy" if cache_service.check_connection() else "unhealthy"

    # Overall status
    overall_status = "healthy" if db_status == "healthy" and redis_status == "healthy" else "degraded"

    if db_status == "unhealthy":
        overall_status = "unhealthy"

    logger.info(
        f"Health check: status={overall_status}, db={db_status}, redis={redis_status}"
    )

    return {
        "status": overall_status,
        "database": db_status,
        "redis": redis_status,
        "details": {
            "database_connected": db_status == "healthy",
            "redis_connected": redis_status == "healthy"
        }
    }