"""
Middleware for request/response logging and monitoring.
"""

import time
import uuid
from typing import Callable
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp
from app.core.logging import get_logger, RequestLogger

logger = get_logger(__name__)
request_logger = RequestLogger()


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """
    Middleware for logging all HTTP requests and responses.
    Adds request ID to each request and logs timing information.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """
        Process request and log details.

        Args:
            request: FastAPI request
            call_next: Next middleware/endpoint

        Returns:
            Response object
        """
        # Generate unique request ID
        request_id = str(uuid.uuid4())

        # Add request ID to request state
        request.state.request_id = request_id

        # Get client IP
        client_ip = request.client.host if request.client else None

        # Log incoming request
        request_logger.log_request(
            logger=logger,
            method=request.method,
            path=request.url.path,
            client_ip=client_ip,
            request_id=request_id,
            extra={
                "query_params": dict(request.query_params),
                "headers": dict(request.headers)
            }
        )

        # Start timer
        start_time = time.time()

        # Process request
        try:
            response = await call_next(request)

            # Calculate duration
            duration_ms = (time.time() - start_time) * 1000

            # Log response
            request_logger.log_response(
                logger=logger,
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                duration_ms=duration_ms,
                request_id=request_id
            )

            # Add request ID to response headers
            response.headers["X-Request-ID"] = request_id

            return response

        except Exception as e:
            # Calculate duration
            duration_ms = (time.time() - start_time) * 1000

            # Log error
            logger.error(
                f"Request failed: {request.method} {request.url.path}",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "duration_ms": duration_ms,
                    "error": str(e)
                },
                exc_info=True
            )

            raise


class MetricsMiddleware(BaseHTTPMiddleware):
    """
    Middleware for collecting application metrics.
    """

    def __init__(self, app: ASGIApp):
        super().__init__(app)
        self.request_count = 0
        self.total_duration = 0.0

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """
        Process request and collect metrics.

        Args:
            request: FastAPI request
            call_next: Next middleware/endpoint

        Returns:
            Response object
        """
        start_time = time.time()

        # Increment request counter
        self.request_count += 1

        # Process request
        response = await call_next(request)

        # Calculate duration
        duration = time.time() - start_time
        self.total_duration += duration

        # Add metrics headers
        response.headers["X-Response-Time"] = f"{duration * 1000:.2f}ms"

        return response