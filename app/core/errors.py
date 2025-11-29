"""
Comprehensive error handling for ETL Query Engine.
Includes custom exceptions, error handlers, and middleware.
"""

from fastapi import Request, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError, IntegrityError, OperationalError
from redis.exceptions import RedisError, ConnectionError as RedisConnectionError
from typing import Union, Dict, Any
import traceback
from app.core.logging import get_logger

logger = get_logger(__name__)


# ============================================================================
# Base Exception Classes
# ============================================================================

class ETLException(Exception):
    """Base exception for ETL application."""

    def __init__(
            self,
            message: str,
            status_code: int = 500,
            error_code: str = None,
            details: Dict[str, Any] = None
    ):
        self.message = message
        self.status_code = status_code
        self.error_code = error_code or self.__class__.__name__
        self.details = details or {}
        super().__init__(self.message)

    def to_dict(self) -> Dict[str, Any]:
        """Convert exception to dictionary for JSON response."""
        response = {
            "error": self.message,
            "error_code": self.error_code,
            "status_code": self.status_code
        }
        if self.details:
            response["details"] = self.details
        return response


# ============================================================================
# Dataset & Data Exceptions
# ============================================================================

class DatasetNotFoundException(ETLException):
    """Raised when a dataset is not found."""

    def __init__(self, dataset_name: str):
        super().__init__(
            message=f"Dataset '{dataset_name}' not found",
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="DATASET_NOT_FOUND",
            details={"dataset_name": dataset_name}
        )


class DatasetAlreadyExistsException(ETLException):
    """Raised when attempting to create a dataset that already exists."""

    def __init__(self, dataset_name: str):
        super().__init__(
            message=f"Dataset '{dataset_name}' already exists",
            status_code=status.HTTP_409_CONFLICT,
            error_code="DATASET_ALREADY_EXISTS",
            details={"dataset_name": dataset_name}
        )


class InvalidDatasetNameException(ETLException):
    """Raised when dataset name is invalid."""

    def __init__(self, dataset_name: str, reason: str = None):
        message = f"Invalid dataset name: '{dataset_name}'"
        if reason:
            message += f" - {reason}"
        super().__init__(
            message=message,
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_DATASET_NAME",
            details={"dataset_name": dataset_name, "reason": reason}
        )


class EmptyDatasetException(ETLException):
    """Raised when attempting to process an empty dataset."""

    def __init__(self, dataset_name: str = None):
        message = "Dataset is empty"
        details = {}
        if dataset_name:
            message = f"Dataset '{dataset_name}' is empty"
            details["dataset_name"] = dataset_name
        super().__init__(
            message=message,
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="EMPTY_DATASET",
            details=details
        )


# ============================================================================
# File & Ingestion Exceptions
# ============================================================================

class InvalidFileFormatException(ETLException):
    """Raised when file format is invalid or unsupported."""

    def __init__(self, filename: str, expected_format: str = "CSV"):
        super().__init__(
            message=f"Invalid file format for '{filename}'. Expected: {expected_format}",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_FILE_FORMAT",
            details={"filename": filename, "expected_format": expected_format}
        )


class FileParsingException(ETLException):
    """Raised when file cannot be parsed."""

    def __init__(self, filename: str, reason: str):
        super().__init__(
            message=f"Failed to parse file '{filename}': {reason}",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="FILE_PARSING_ERROR",
            details={"filename": filename, "reason": reason}
        )


class FileTooLargeException(ETLException):
    """Raised when uploaded file exceeds size limit."""

    def __init__(self, file_size: int, max_size: int):
        super().__init__(
            message=f"File size ({file_size} bytes) exceeds maximum allowed ({max_size} bytes)",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            error_code="FILE_TOO_LARGE",
            details={"file_size": file_size, "max_size": max_size}
        )


class DuplicateIngestionException(ETLException):
    """Raised when attempting to ingest duplicate data (idempotency check)."""

    def __init__(self, file_md5: str, previous_ingestion_id: int = None):
        super().__init__(
            message=f"File already ingested (MD5: {file_md5})",
            status_code=status.HTTP_409_CONFLICT,
            error_code="DUPLICATE_INGESTION",
            details={
                "file_md5": file_md5,
                "previous_ingestion_id": previous_ingestion_id
            }
        )


# ============================================================================
# Query & Filter Exceptions
# ============================================================================

class InvalidFilterException(ETLException):
    """Raised when filter syntax is invalid."""

    def __init__(self, message: str, filter_id: str = None, details: Dict = None):
        super().__init__(
            message=f"Invalid filter: {message}",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_FILTER",
            details={"filter_id": filter_id, **(details or {})}
        )


class UnsupportedOperatorException(ETLException):
    """Raised when filter operator is not supported."""

    def __init__(self, operator: str, supported_operators: list):
        super().__init__(
            message=f"Unsupported operator: '{operator}'",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="UNSUPPORTED_OPERATOR",
            details={
                "operator": operator,
                "supported_operators": supported_operators
            }
        )


class InvalidLogicExpressionException(ETLException):
    """Raised when boolean logic expression is invalid."""

    def __init__(self, logic: str, reason: str):
        super().__init__(
            message=f"Invalid logic expression: {reason}",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_LOGIC_EXPRESSION",
            details={"logic": logic, "reason": reason}
        )


class ColumnNotFoundException(ETLException):
    """Raised when specified column doesn't exist in dataset."""

    def __init__(self, column_name: str, dataset_name: str, available_columns: list = None):
        super().__init__(
            message=f"Column '{column_name}' not found in dataset '{dataset_name}'",
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="COLUMN_NOT_FOUND",
            details={
                "column_name": column_name,
                "dataset_name": dataset_name,
                "available_columns": available_columns
            }
        )


class QueryExecutionException(ETLException):
    """Raised when query execution fails."""

    def __init__(self, message: str, query: str = None):
        super().__init__(
            message=f"Query execution failed: {message}",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_code="QUERY_EXECUTION_ERROR",
            details={"query": query}
        )


class QueryLimitExceededException(ETLException):
    """Raised when query limit exceeds maximum allowed."""

    def __init__(self, requested_limit: int, max_limit: int):
        super().__init__(
            message=f"Query limit {requested_limit} exceeds maximum allowed {max_limit}",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="QUERY_LIMIT_EXCEEDED",
            details={"requested_limit": requested_limit, "max_limit": max_limit}
        )


# ============================================================================
# Database Exceptions
# ============================================================================

class DatabaseException(ETLException):
    """Raised when database operations fail."""

    def __init__(self, message: str, operation: str = None, original_error: Exception = None):
        details = {"operation": operation}
        if original_error:
            details["original_error"] = str(original_error)

        super().__init__(
            message=f"Database error: {message}",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_code="DATABASE_ERROR",
            details=details
        )


class DatabaseConnectionException(ETLException):
    """Raised when database connection fails."""

    def __init__(self, message: str = "Failed to connect to database"):
        super().__init__(
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="DATABASE_CONNECTION_ERROR"
        )


class TransactionException(ETLException):
    """Raised when database transaction fails."""

    def __init__(self, message: str, operation: str = None):
        super().__init__(
            message=f"Transaction failed: {message}",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_code="TRANSACTION_ERROR",
            details={"operation": operation}
        )


# ============================================================================
# Cache Exceptions
# ============================================================================

class CacheException(ETLException):
    """Raised when cache operations fail."""

    def __init__(self, message: str, operation: str = None):
        super().__init__(
            message=f"Cache error: {message}",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_code="CACHE_ERROR",
            details={"operation": operation}
        )


class CacheConnectionException(ETLException):
    """Raised when Redis connection fails."""

    def __init__(self, message: str = "Failed to connect to Redis"):
        super().__init__(
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="CACHE_CONNECTION_ERROR"
        )


# ============================================================================
# Maintenance Exceptions
# ============================================================================

class ArchiveException(ETLException):
    """Raised when archiving operation fails."""

    def __init__(self, dataset_name: str, reason: str):
        super().__init__(
            message=f"Failed to archive dataset '{dataset_name}': {reason}",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_code="ARCHIVE_ERROR",
            details={"dataset_name": dataset_name, "reason": reason}
        )


# ============================================================================
# Configuration & System Exceptions
# ============================================================================

class ConfigurationException(ETLException):
    """Raised when configuration is invalid or missing."""

    def __init__(self, parameter: str, reason: str = None):
        message = f"Invalid configuration for '{parameter}'"
        if reason:
            message += f": {reason}"
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_code="CONFIGURATION_ERROR",
            details={"parameter": parameter, "reason": reason}
        )


class ResourceNotFoundException(ETLException):
    """Raised when a required resource is not found."""

    def __init__(self, resource_type: str, resource_id: str):
        super().__init__(
            message=f"{resource_type} '{resource_id}' not found",
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="RESOURCE_NOT_FOUND",
            details={"resource_type": resource_type, "resource_id": resource_id}
        )


# ============================================================================
# Exception Handlers
# ============================================================================

async def etl_exception_handler(request: Request, exc: ETLException) -> JSONResponse:
    """
    Handle custom ETL exceptions.

    Args:
        request: FastAPI request object
        exc: ETL exception instance

    Returns:
        JSON response with error details
    """
    logger.error(
        f"ETL Exception: {exc.message}",
        extra={
            "error_code": exc.error_code,
            "path": request.url.path,
            "method": request.method,
            "status_code": exc.status_code,
            "details": exc.details
        }
    )

    response_data = exc.to_dict()
    response_data["path"] = request.url.path
    response_data["method"] = request.method

    return JSONResponse(
        status_code=exc.status_code,
        content=response_data
    )


async def validation_exception_handler(
        request: Request,
        exc: RequestValidationError
) -> JSONResponse:
    """
    Handle Pydantic validation errors.

    Args:
        request: FastAPI request object
        exc: Validation exception

    Returns:
        JSON response with validation errors
    """
    errors = exc.errors()
    logger.warning(
        "Validation error",
        extra={
            "path": request.url.path,
            "method": request.method,
            "errors": errors
        }
    )

    # Format errors for better readability
    formatted_errors = []
    for error in errors:
        formatted_errors.append({
            "field": " -> ".join(str(loc) for loc in error["loc"]),
            "message": error["msg"],
            "type": error["type"]
        })

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": "Validation error",
            "error_code": "VALIDATION_ERROR",
            "path": request.url.path,
            "method": request.method,
            "details": formatted_errors
        }
    )


async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """
    Handle SQLAlchemy database errors.

    Args:
        request: FastAPI request object
        exc: SQLAlchemy exception

    Returns:
        JSON response with error details
    """
    logger.error(
        f"Database error: {str(exc)}",
        extra={
            "path": request.url.path,
            "method": request.method,
            "exception_type": type(exc).__name__
        },
        exc_info=True
    )

    # Determine status code based on exception type
    if isinstance(exc, IntegrityError):
        status_code = status.HTTP_409_CONFLICT
        message = "Data integrity constraint violated"
    elif isinstance(exc, OperationalError):
        status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        message = "Database operation failed"
    else:
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        message = "Database error occurred"

    return JSONResponse(
        status_code=status_code,
        content={
            "error": message,
            "error_code": "DATABASE_ERROR",
            "path": request.url.path,
            "method": request.method
        }
    )


async def redis_exception_handler(request: Request, exc: RedisError) -> JSONResponse:
    """
    Handle Redis cache errors.

    Args:
        request: FastAPI request object
        exc: Redis exception

    Returns:
        JSON response with error details
    """
    logger.error(
        f"Redis error: {str(exc)}",
        extra={
            "path": request.url.path,
            "method": request.method,
            "exception_type": type(exc).__name__
        },
        exc_info=True
    )

    # Determine status code
    if isinstance(exc, RedisConnectionError):
        status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        message = "Cache service unavailable"
    else:
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        message = "Cache error occurred"

    return JSONResponse(
        status_code=status_code,
        content={
            "error": message,
            "error_code": "CACHE_ERROR",
            "path": request.url.path,
            "method": request.method
        }
    )


async def general_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    Handle unexpected exceptions.

    Args:
        request: FastAPI request object
        exc: General exception

    Returns:
        JSON response with error details
    """
    # Log full traceback
    logger.exception(
        "Unexpected error occurred",
        extra={
            "path": request.url.path,
            "method": request.method,
            "exception_type": type(exc).__name__,
            "traceback": traceback.format_exc()
        }
    )

    # Don't expose internal details in production
    from app.core.config import settings

    error_details = {
        "error": "Internal server error",
        "error_code": "INTERNAL_ERROR",
        "path": request.url.path,
        "method": request.method
    }

    # Include exception details only in debug mode
    if settings.DEBUG:
        error_details["details"] = {
            "exception_type": type(exc).__name__,
            "message": str(exc)
        }

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=error_details
    )


# ============================================================================
# Error Response Models (for API documentation)
# ============================================================================

from pydantic import BaseModel, Field
from typing import Optional, List


class ErrorDetail(BaseModel):
    """Model for error detail."""
    field: str = Field(..., description="Field that caused the error")
    message: str = Field(..., description="Error message")
    type: str = Field(..., description="Error type")


class ErrorResponse(BaseModel):
    """Standard error response model."""
    error: str = Field(..., description="Error message")
    error_code: str = Field(..., description="Unique error code")
    path: str = Field(..., description="Request path")
    method: str = Field(..., description="HTTP method")
    status_code: int = Field(..., description="HTTP status code")
    details: Optional[Dict[str, Any]] = Field(None, description="Additional error details")

    class Config:
        json_schema_extra = {
            "example": {
                "error": "Dataset 'patients' not found",
                "error_code": "DATASET_NOT_FOUND",
                "path": "/query/",
                "method": "POST",
                "status_code": 404,
                "details": {"dataset_name": "patients"}
            }
        }


class ValidationErrorResponse(BaseModel):
    """Validation error response model."""
    error: str = Field(..., description="Error message")
    error_code: str = Field(default="VALIDATION_ERROR", description="Error code")
    path: str = Field(..., description="Request path")
    method: str = Field(..., description="HTTP method")
    details: List[ErrorDetail] = Field(..., description="Validation errors")

    class Config:
        json_schema_extra = {
            "example": {
                "error": "Validation error",
                "error_code": "VALIDATION_ERROR",
                "path": "/ingest/",
                "method": "POST",
                "details": [
                    {
                        "field": "dataset_name",
                        "message": "field required",
                        "type": "value_error.missing"
                    }
                ]
            }
        }