import json
import hashlib
import redis
from typing import Dict, Any, Optional
from app.core.config import settings
from app.core.logging import get_logger
from app.core.errors import CacheException

logger = get_logger(__name__)


class CacheService:
    """Service for Redis caching operations."""

    def __init__(self):
        try:
            self.redis_client = redis.from_url(
                settings.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=5
            )
            # Test connection
            self.redis_client.ping()
            logger.info("Redis connection established")
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {e}")
            self.redis_client = None

    def get_cached_query(
            self,
            dataset: str,
            filters: list,
            logic: str,
            limit: int,
            offset: int,
            order_by: Optional[str],
            order_direction: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get cached query result if available.

        Args:
            dataset: Dataset name
            filters: Filter definitions
            logic: Logic expression
            limit: Query limit
            offset: Query offset
            order_by: Order by column
            order_direction: Sort direction

        Returns:
            Cached result or None if not found
        """
        if not self.redis_client:
            return None

        try:
            cache_key = self._generate_cache_key(
                dataset, filters, logic, limit, offset, order_by, order_direction
            )

            cached_data = self.redis_client.get(cache_key)

            if cached_data:
                logger.info(f"Cache hit for key: {cache_key}")
                result = json.loads(cached_data)
                result['source'] = 'cache'
                return result
            else:
                logger.debug(f"Cache miss for key: {cache_key}")
                return None

        except Exception as e:
            logger.error(f"Error retrieving from cache: {e}")
            return None

    def set_cached_query(
            self,
            dataset: str,
            filters: list,
            logic: str,
            limit: int,
            offset: int,
            order_by: Optional[str],
            order_direction: str,
            result: Dict[str, Any]
    ) -> bool:
        """
        Cache query result.

        Args:
            dataset: Dataset name
            filters: Filter definitions
            logic: Logic expression
            limit: Query limit
            offset: Query offset
            order_by: Order by column
            order_direction: Sort direction
            result: Query result to cache

        Returns:
            True if successful, False otherwise
        """
        if not self.redis_client:
            return False

        try:
            cache_key = self._generate_cache_key(
                dataset, filters, logic, limit, offset, order_by, order_direction
            )

            # Serialize result
            cached_data = json.dumps(result)

            # Set with TTL
            self.redis_client.setex(
                cache_key,
                settings.REDIS_CACHE_TTL,
                cached_data
            )

            logger.info(f"Cached result with key: {cache_key}")
            return True

        except Exception as e:
            logger.error(f"Error caching result: {e}")
            return False

    def invalidate_dataset_cache(self, dataset: str) -> int:
        """
        Invalidate all cached queries for a dataset.

        Args:
            dataset: Dataset name

        Returns:
            Number of keys deleted
        """
        if not self.redis_client:
            return 0

        try:
            pattern = f"query:{dataset}:*"
            keys = list(self.redis_client.scan_iter(match=pattern))

            if keys:
                deleted = self.redis_client.delete(*keys)
                logger.info(f"Invalidated {deleted} cache keys for dataset '{dataset}'")
                return deleted

            return 0

        except Exception as e:
            logger.error(f"Error invalidating cache: {e}")
            return 0

    def check_connection(self) -> bool:
        """Check if Redis connection is healthy."""
        if not self.redis_client:
            return False

        try:
            self.redis_client.ping()
            return True
        except Exception as e:
            logger.error(f"Redis health check failed: {e}")
            return False

    def _generate_cache_key(
            self,
            dataset: str,
            filters: list,
            logic: str,
            limit: int,
            offset: int,
            order_by: Optional[str],
            order_direction: str
    ) -> str:
        """
        Generate unique cache key based on query parameters.

        Args:
            dataset: Dataset name
            filters: Filter definitions
            logic: Logic expression
            limit: Query limit
            offset: Query offset
            order_by: Order by column
            order_direction: Sort direction

        Returns:
            Cache key string
        """
        # Create a deterministic string from all parameters
        key_parts = {
            'dataset': dataset,
            'filters': sorted(filters, key=lambda x: x.get('id', '')),
            'logic': logic,
            'limit': limit,
            'offset': offset,
            'order_by': order_by,
            'order_direction': order_direction
        }

        key_string = json.dumps(key_parts, sort_keys=True)
        key_hash = hashlib.sha256(key_string.encode()).hexdigest()[:16]

        return f"query:{dataset}:{key_hash}"

    def get_metrics(self) -> Dict[str, Any]:
        """
        Get cache metrics from Redis.

        Returns:
            Dictionary with cache metrics
        """
        if not self.redis_client:
            return {
                "cache_hits": 0,
                "cache_misses": 0,
                "cache_enabled": False
            }

        try:
            hits = int(self.redis_client.get("metrics:cache_hits") or 0)
            misses = int(self.redis_client.get("metrics:cache_misses") or 0)

            return {
                "cache_hits": hits,
                "cache_misses": misses,
                "cache_enabled": True,
                "hit_rate": round(hits / (hits + misses), 2) if (hits + misses) > 0 else 0
            }
        except Exception as e:
            logger.error(f"Error getting cache metrics: {e}")
            return {
                "cache_hits": 0,
                "cache_misses": 0,
                "cache_enabled": False
            }

    def increment_cache_hit(self):
        """Increment cache hit counter."""
        if self.redis_client:
            try:
                self.redis_client.incr("metrics:cache_hits")
            except Exception as e:
                logger.error(f"Error incrementing cache hit: {e}")

    def increment_cache_miss(self):
        """Increment cache miss counter."""
        if self.redis_client:
            try:
                self.redis_client.incr("metrics:cache_misses")
            except Exception as e:
                logger.error(f"Error incrementing cache miss: {e}")