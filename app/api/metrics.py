from fastapi import APIRouter, status
from pydantic import BaseModel
from app.services.cache_service import CacheService
from app.core.logging import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/metrics", tags=["metrics"])


class MetricsResponse(BaseModel):
    """Response model for metrics endpoint."""
    total_queries: int
    cache_hits: int
    cache_misses: int
    cache_hit_rate: float
    last_query_duration_ms: float


@router.get("/", response_model=MetricsResponse, status_code=status.HTTP_200_OK)
async def get_metrics():
    """
    Get application metrics.

    This endpoint returns:
    - Total number of queries executed
    - Cache hit and miss counts
    - Cache hit rate percentage
    - Duration of the last query

    Metrics are stored in Redis and persist across application restarts.

    Returns:
        Current application metrics
    """
    cache_service = CacheService()

    if not cache_service.redis_client:
        logger.warning("Redis unavailable, returning zero metrics")
        return {
            "total_queries": 0,
            "cache_hits": 0,
            "cache_misses": 0,
            "cache_hit_rate": 0.0,
            "last_query_duration_ms": 0.0
        }

    try:
        # Get metrics from Redis
        total_queries = int(cache_service.redis_client.get("metrics:total_queries") or 0)
        cache_metrics = cache_service.get_metrics()
        last_duration = float(cache_service.redis_client.get("metrics:last_query_duration_ms") or 0)

        return {
            "total_queries": total_queries,
            "cache_hits": cache_metrics["cache_hits"],
            "cache_misses": cache_metrics["cache_misses"],
            "cache_hit_rate": cache_metrics.get("hit_rate", 0.0),
            "last_query_duration_ms": last_duration
        }

    except Exception as e:
        logger.error(f"Error retrieving metrics: {e}")
        return {
            "total_queries": 0,
            "cache_hits": 0,
            "cache_misses": 0,
            "cache_hit_rate": 0.0,
            "last_query_duration_ms": 0.0
        }