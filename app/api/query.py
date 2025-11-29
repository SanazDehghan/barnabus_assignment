from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from app.services.query_service import QueryService
from app.services.cache_service import CacheService
from app.core.logging import get_logger
import time

logger = get_logger(__name__)
router = APIRouter(prefix="/query", tags=["query"])

# Initialize services
cache_service = CacheService()


class FilterDefinition(BaseModel):
    """Model for a single filter definition."""
    id: str = Field(..., description="Unique identifier for this filter")
    column: str = Field(..., description="Column name to filter on")
    operator: str = Field(..., description="Operator: =, !=, >, <, >=, <=, between, in, contains")
    value: Any = Field(..., description="Value to filter by")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "id": "f1",
                    "column": "age",
                    "operator": ">=",
                    "value": 65
                }
            ]
        }
    }


class QueryRequest(BaseModel):
    """Request model for dynamic query endpoint."""
    dataset: str = Field(..., description="Name of the dataset to query")
    filters: List[FilterDefinition] = Field(default=[], description="List of filter definitions")
    logic: str = Field(default="", description="Boolean logic expression using filter IDs (e.g., '(f1 AND f2) OR f3')")
    limit: Optional[int] = Field(default=50, description="Maximum number of rows to return")
    offset: int = Field(default=0, description="Number of rows to skip")
    order_by: Optional[str] = Field(default=None, description="Column to order by")
    order_direction: str = Field(default="asc", description="Sort direction: asc or desc")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "dataset": "patients",
                    "filters": [
                        {"id": "f1", "column": "age", "operator": ">=", "value": 65},
                        {"id": "f2", "column": "status", "operator": "in", "value": ["ICU", "WARD"]},
                        {"id": "f3", "column": "unit", "operator": "=", "value": "ED"}
                    ],
                    "logic": "(f1 AND f2) OR f3",
                    "limit": 50,
                    "offset": 0,
                    "order_by": "age",
                    "order_direction": "desc"
                }
            ]
        }
    }


class QueryResponse(BaseModel):
    """Response model for query endpoint."""
    rows: List[Dict[str, Any]]
    total_count: int
    returned_count: int
    limit: int
    offset: int
    applied_filters: str
    query_duration_ms: float
    source: str = Field(description="'cache' or 'db'")


@router.post("/", response_model=QueryResponse, status_code=status.HTTP_200_OK)
async def execute_query(request: QueryRequest):
    """
    Execute a dynamic query with nested filters.

    This endpoint supports:
    - Multiple filter operators (=, !=, >, <, >=, <=, between, in, contains)
    - Complex boolean logic with nested conditions
    - Pagination with limit and offset
    - Sorting by any column
    - Query result caching with Redis

    The logic expression allows combining filters with AND/OR operations and parentheses.
    Each filter is referenced by its unique ID.

    Example logic expressions:
    - "f1 AND f2" - Both filters must match
    - "f1 OR f2" - Either filter can match
    - "(f1 AND f2) OR f3" - Nested conditions

    Args:
        request: Query request with dataset, filters, logic, and pagination

    Returns:
        Query results with metadata and source indicator (cache/db)
    """
    start_time = time.time()

    logger.info(f"Received query request for dataset '{request.dataset}'")

    # Try to get from cache
    cached_result = cache_service.get_cached_query(
        dataset=request.dataset,
        filters=[f.model_dump() for f in request.filters],
        logic=request.logic,
        limit=request.limit,
        offset=request.offset,
        order_by=request.order_by,
        order_direction=request.order_direction
    )

    if cached_result:
        cache_service.increment_cache_hit()
        logger.info(f"Query served from cache in {(time.time() - start_time) * 1000:.2f}ms")
        return cached_result

    # Cache miss - execute query
    cache_service.increment_cache_miss()

    try:
        query_service = QueryService()
        result = query_service.execute_query(
            dataset=request.dataset,
            filters=[f.model_dump() for f in request.filters],
            logic=request.logic,
            limit=request.limit,
            offset=request.offset,
            order_by=request.order_by,
            order_direction=request.order_direction
        )

        # Cache the result
        cache_service.set_cached_query(
            dataset=request.dataset,
            filters=[f.model_dump() for f in request.filters],
            logic=request.logic,
            limit=request.limit,
            offset=request.offset,
            order_by=request.order_by,
            order_direction=request.order_direction,
            result=result
        )

        # Record metrics in Redis
        if cache_service.redis_client:
            try:
                cache_service.redis_client.incr("metrics:total_queries")
                cache_service.redis_client.set(
                    "metrics:last_query_duration_ms",
                    result['query_duration_ms']
                )
            except Exception as e:
                logger.error(f"Failed to record metrics: {e}")

        return result

    except Exception as e:
        logger.error(f"Query execution failed: {e}")
        raise