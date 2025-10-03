"""Structured error handling and categorization for production use.

This module provides comprehensive error handling with proper categorization,
tracking, and user-friendly error responses.
"""

import time
import traceback
from enum import Enum
from typing import Any, Dict, Optional
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from app.core.logging import logger


class ErrorCategory(Enum):
    """Categories of errors for better tracking and handling."""
    VALIDATION = "validation"
    AUTHENTICATION = "authentication"
    AUTHORIZATION = "authorization"
    DATABASE = "database"
    EXTERNAL_API = "external_api"
    BUSINESS_LOGIC = "business_logic"
    SYSTEM = "system"
    SECURITY = "security"


class ErrorSeverity(Enum):
    """Severity levels for errors."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AppError(Exception):
    """Base application error with categorization."""

    def __init__(
        self,
        message: str,
        category: ErrorCategory = ErrorCategory.SYSTEM,
        severity: ErrorSeverity = ErrorSeverity.MEDIUM,
        status_code: int = 500,
        details: Optional[Dict[str, Any]] = None,
        user_message: Optional[str] = None
    ):
        super().__init__(message)
        self.message = message
        self.category = category
        self.severity = severity
        self.status_code = status_code
        self.details = details or {}
        self.user_message = user_message or "An error occurred"
        self.timestamp = time.time()

    def to_dict(self) -> Dict[str, Any]:
        """Convert error to dictionary for logging."""
        return {
            "error": self.message,
            "category": self.category.value,
            "severity": self.severity.value,
            "status_code": self.status_code,
            "details": self.details,
            "timestamp": self.timestamp
        }


def categorize_exception(exc: Exception) -> tuple[ErrorCategory, ErrorSeverity]:
    """Categorize an exception for proper handling."""
    from sqlalchemy.exc import SQLAlchemyError, IntegrityError, OperationalError
    from fastapi.exceptions import RequestValidationError
    from jwt.exceptions import InvalidTokenError, ExpiredSignatureError
    import requests

    if isinstance(exc, RequestValidationError):
        return ErrorCategory.VALIDATION, ErrorSeverity.LOW

    if isinstance(exc, (InvalidTokenError, ExpiredSignatureError)):
        return ErrorCategory.AUTHENTICATION, ErrorSeverity.HIGH

    if isinstance(exc, SQLAlchemyError):
        if isinstance(exc, IntegrityError):
            return ErrorCategory.DATABASE, ErrorSeverity.HIGH
        if isinstance(exc, OperationalError):
            return ErrorCategory.DATABASE, ErrorSeverity.CRITICAL
        return ErrorCategory.DATABASE, ErrorSeverity.HIGH

    if isinstance(exc, requests.RequestException):
        return ErrorCategory.EXTERNAL_API, ErrorSeverity.MEDIUM

    if isinstance(exc, HTTPException):
        if exc.status_code == 403:
            return ErrorCategory.AUTHORIZATION, ErrorSeverity.HIGH
        if exc.status_code == 404:
            return ErrorCategory.BUSINESS_LOGIC, ErrorSeverity.LOW
        return ErrorCategory.BUSINESS_LOGIC, ErrorSeverity.MEDIUM

    return ErrorCategory.SYSTEM, ErrorSeverity.MEDIUM


def handle_error(request: Request, exc: Exception) -> JSONResponse:
    """Handle errors with proper categorization and logging."""
    error_id = f"err_{int(time.time() * 1000)}"

    # Categorize the error
    category, severity = categorize_exception(exc)

    # Create structured error
    if isinstance(exc, AppError):
        app_error = exc
    else:
        app_error = AppError(
            message=str(exc),
            category=category,
            severity=severity,
            status_code=getattr(exc, 'status_code', 500)
        )

    # Add request context
    app_error.details.update({
        "error_id": error_id,
        "path": str(request.url.path),
        "method": request.method,
        "client_host": request.client.host if request.client else "unknown",
        "traceback": traceback.format_exc() if severity == ErrorSeverity.CRITICAL else None
    })

    # Log the error with appropriate level
    log_data = app_error.to_dict()

    if severity == ErrorSeverity.CRITICAL:
        logger.error("critical_error", **log_data)
    elif severity == ErrorSeverity.HIGH:
        logger.error("high_severity_error", **log_data)
    elif severity == ErrorSeverity.MEDIUM:
        logger.warning("medium_severity_error", **log_data)
    else:
        logger.info("low_severity_error", **log_data)

    # Return user-friendly response
    return JSONResponse(
        status_code=app_error.status_code,
        content={
            "error": app_error.user_message,
            "error_id": error_id,
            "timestamp": app_error.timestamp
        }
    )


# Convenience functions for creating specific errors
def validation_error(message: str, details: Optional[Dict] = None) -> AppError:
    """Create a validation error."""
    return AppError(
        message=message,
        category=ErrorCategory.VALIDATION,
        severity=ErrorSeverity.LOW,
        status_code=422,
        details=details,
        user_message="Invalid input data provided"
    )


def authentication_error(message: str = "Authentication failed") -> AppError:
    """Create an authentication error."""
    return AppError(
        message=message,
        category=ErrorCategory.AUTHENTICATION,
        severity=ErrorSeverity.HIGH,
        status_code=401,
        user_message="Authentication required"
    )


def authorization_error(message: str = "Access denied") -> AppError:
    """Create an authorization error."""
    return AppError(
        message=message,
        category=ErrorCategory.AUTHORIZATION,
        severity=ErrorSeverity.HIGH,
        status_code=403,
        user_message="Access denied"
    )


def database_error(message: str, details: Optional[Dict] = None) -> AppError:
    """Create a database error."""
    return AppError(
        message=message,
        category=ErrorCategory.DATABASE,
        severity=ErrorSeverity.HIGH,
        status_code=500,
        details=details,
        user_message="Database operation failed"
    )


def external_api_error(service: str, message: str) -> AppError:
    """Create an external API error."""
    return AppError(
        message=message,
        category=ErrorCategory.EXTERNAL_API,
        severity=ErrorSeverity.MEDIUM,
        status_code=502,
        details={"service": service},
        user_message=f"External service {service} is currently unavailable"
    )