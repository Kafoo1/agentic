"""This file contains the main application entry point."""

import os
from contextlib import asynccontextmanager
from datetime import datetime
from typing import (
    Any,
    Dict,
)

from dotenv import load_dotenv
from fastapi import (
    FastAPI,
    Request,
    status,
    HTTPException,
)
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from langfuse import Langfuse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

# Create a simple demo API for frontend testing
from fastapi import APIRouter

demo_router = APIRouter()

@demo_router.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "message": "RentOptimizer API is running (Demo Mode)",
        "version": "1.0.0",
        "database": "demo_mode",
        "autonomous": True,
        "features": ["portfolio_management", "ai_optimization", "automated_reporting"]
    }

@demo_router.get("/portfolios")
async def get_portfolios():
    """Get demo portfolios."""
    return [
        {
            "id": 1,
            "name": "Demo Rental Portfolio",
            "description": "Sample portfolio for testing the dashboard",
            "target_uplift": 5.0,
            "current_occupancy": 95.0,
            "is_active": True,
            "property_count": 3,
            "created_at": "2025-01-15T10:00:00Z"
        }
    ]

@demo_router.get("/portfolios/{portfolio_id}/properties")
async def get_portfolio_properties(portfolio_id: int):
    """Get demo properties for a portfolio."""
    properties = [
        {
            "id": 1,
            "address": "123 Main St, Seattle, WA 98101",
            "bedrooms": 2,
            "bathrooms": 1.5,
            "square_feet": 1000,
            "property_type": "apartment",
            "current_rent": 2500,
            "portfolio_id": portfolio_id,
            "created_at": "2025-01-15T10:00:00Z"
        },
        {
            "id": 2,
            "address": "456 Oak Ave, Portland, OR 97205",
            "bedrooms": 3,
            "bathrooms": 2.0,
            "square_feet": 1500,
            "property_type": "house",
            "current_rent": 3200,
            "portfolio_id": portfolio_id,
            "created_at": "2025-01-15T10:00:00Z"
        },
        {
            "id": 3,
            "address": "789 Pine St, Denver, CO 80202",
            "bedrooms": 1,
            "bathrooms": 1.0,
            "square_feet": 800,
            "property_type": "condo",
            "current_rent": 1800,
            "portfolio_id": portfolio_id,
            "created_at": "2025-01-15T10:00:00Z"
        }
    ]
    return properties

@demo_router.post("/portfolio/run-optimization")
async def run_optimization(request: dict):
    """Demo optimization endpoint with realistic results."""
    portfolio_id = request.get("portfolio_id", 1)

    # Get properties for this portfolio
    properties = await get_portfolio_properties(portfolio_id)

    # Generate realistic optimization recommendations
    recommendations = []
    for prop in properties:
        # Simulate 5-15% uplift based on property type and current rent
        uplift_base = 0.05 if prop["current_rent"] < 2000 else 0.08
        if prop["property_type"] == "house":
            uplift_base += 0.02  # Houses get slightly higher uplift

        recommended_rent = int(prop["current_rent"] * (1 + uplift_base))
        uplift_percentage = round(((recommended_rent - prop["current_rent"]) / prop["current_rent"]) * 100, 1)

        recommendations.append({
            "property_id": prop["id"],
            "current_rent": prop["current_rent"],
            "recommended_rent": recommended_rent,
            "uplift_percentage": uplift_percentage,
            "risk_level": "low" if uplift_percentage <= 8 else "medium",
            "implementation_timeline": "1-2 months" if uplift_percentage <= 10 else "2-3 months"
        })

    return {
        "run_id": 1,
        "status": "completed",
        "message": f"Optimization completed for {len(properties)} properties",
        "portfolio_id": portfolio_id,
        "recommendations": recommendations,
        "summary": {
            "total_current_annual": sum(p["current_rent"] for p in properties) * 12,
            "total_recommended_annual": sum(r["recommended_rent"] for r in recommendations) * 12,
            "total_annual_increase": sum(r["recommended_rent"] - p["current_rent"] for r, p in zip(recommendations, properties)) * 12,
            "average_uplift": round(sum(r["uplift_percentage"] for r in recommendations) / len(recommendations), 1)
        }
    }

@demo_router.get("/scheduler/status")
async def get_scheduler_status():
    """Demo scheduler status with realistic data."""
    return {
        "status": "running",
        "scheduler": {
            "jobs": [
                {
                    "id": "weekly_optimization",
                    "name": "Weekly Portfolio Optimization",
                    "next_run": "2025-01-22T02:00:00Z",
                    "trigger": "cron[0 2 * * mon]"
                },
                {
                    "id": "daily_reports",
                    "name": "Daily Report Generation",
                    "next_run": "2025-01-16T06:00:00Z",
                    "trigger": "cron[0 6 * * *]"
                }
            ],
            "running_tasks": 0
        },
        "circuit_breakers": {
            "rentcast_api": {"state": "closed", "failure_count": 0},
            "grok_api": {"state": "closed", "failure_count": 0},
            "sendgrid_api": {"state": "closed", "failure_count": 0}
        }
    }

@demo_router.get("/dashboard/metrics")
async def get_dashboard_metrics(portfolio_id: int = None):
    """Get dashboard metrics for demo."""
    return {
        "total_units": 3,
        "avg_uplift": 8.5,
        "projected_gain": 45600,
        "occupancy_rate": 95.0,
        "portfolio_id": portfolio_id
    }
from app.core.config import settings, Environment
from app.core.limiter import limiter
from app.core.logging import logger
from app.core.metrics import setup_metrics
from app.core.middleware import MetricsMiddleware
# Temporarily disable full API router due to database issues
# from app.api.v1.api import api_router
# Temporarily disable database and scheduler for demo
# from app.services.database import database_service
# from app.services.scheduler import SchedulerService

# Load environment variables
load_dotenv()

# Initialize Langfuse
langfuse = Langfuse(
    public_key=os.getenv("LANGFUSE_PUBLIC_KEY"),
    secret_key=os.getenv("LANGFUSE_SECRET_KEY"),
    host=os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com"),
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Handle application startup and shutdown events."""
    logger.info(
        "application_startup",
        project_name=settings.PROJECT_NAME,
        version=settings.VERSION,
        api_prefix=settings.API_V1_STR,
    )

    # Initialize and start scheduler if enabled
    scheduler = None
    if settings.SCHEDULER_ENABLED:
        try:
            scheduler = SchedulerService()
            await scheduler.start()
            logger.info("scheduler_started_at_startup")
        except Exception as e:
            logger.error("scheduler_startup_failed", error=str(e))
            # Don't fail the entire application if scheduler fails
            scheduler = None

    yield

    # Cleanup: stop scheduler
    if scheduler:
        try:
            await scheduler.stop()
            logger.info("scheduler_stopped_at_shutdown")
        except Exception as e:
            logger.error("scheduler_shutdown_failed", error=str(e))

    logger.info("application_shutdown")


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description=settings.DESCRIPTION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    lifespan=lifespan,
)

# Set up Prometheus metrics
setup_metrics(app)

# Add custom metrics middleware
app.add_middleware(MetricsMiddleware)

# CRITICAL FIX: Add security middleware
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["*"])  # Configure properly for production

# CRITICAL FIX: Add request size limits to prevent DoS
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Add security headers and validate request size."""
    # Check request size (prevent DoS)
    content_length = request.headers.get("content-length")
    if content_length and int(content_length) > 10 * 1024 * 1024:  # 10MB limit
        raise HTTPException(
            status_code=413,
            detail="Request too large. Maximum size is 10MB."
        )

    response = await call_next(request)

    # Add security headers - CRITICAL FIX: Comprehensive security headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = "default-src 'self'"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"

    return response

# Set up rate limiter exception handler
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# Add validation exception handler
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Handle validation errors from request data.

    Args:
        request: The request that caused the validation error
        exc: The validation error

    Returns:
        JSONResponse: A formatted error response
    """
    # Log the validation error
    logger.error(
        "validation_error",
        client_host=request.client.host if request.client else "unknown",
        path=request.url.path,
        errors=str(exc.errors()),
    )

    # Format the errors to be more user-friendly
    formatted_errors = []
    for error in exc.errors():
        loc = " -> ".join([str(loc_part) for loc_part in error["loc"] if loc_part != "body"])
        formatted_errors.append({"field": loc, "message": error["msg"]})

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": "Validation error", "errors": formatted_errors},
    )


# Set up CORS middleware - SECURITY FIX: Proper origin validation
def get_cors_origins():
    """Get properly validated CORS origins based on environment."""
    origins = settings.ALLOWED_ORIGINS

    # CRITICAL FIX: Never allow credentials with wildcard origins
    if "*" in origins and settings.ENVIRONMENT != Environment.DEVELOPMENT:
        # In production, require explicit origins
        return []  # Block all cross-origin requests in production

    # Development: Allow localhost with credentials for testing
    if settings.ENVIRONMENT == Environment.DEVELOPMENT:
        return ["http://localhost:3000", "http://localhost:8000", "http://127.0.0.1:3000", "http://127.0.0.1:8000"]

    return origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=settings.ENVIRONMENT == Environment.DEVELOPMENT,  # Only in development
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],  # Specific methods only
    allow_headers=["Content-Type", "Authorization", "X-Requested-With"],  # Specific headers only
)

# Include demo router for testing (temporarily replace full API router)
app.include_router(demo_router, prefix=settings.API_V1_STR)


@app.get("/")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["root"][0])
async def root(request: Request):
    """Root endpoint returning basic API information."""
    logger.info("root_endpoint_called")
    return {
        "name": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "status": "healthy",
        "environment": settings.ENVIRONMENT.value,
        "swagger_url": "/docs",
        "redoc_url": "/redoc",
    }


@app.get("/health")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["health"][0])
async def health_check(request: Request) -> Dict[str, Any]:
    """Health check endpoint with environment-specific information.

    Returns:
        Dict[str, Any]: Health status information
    """
    logger.info("health_check_called")

    # CRITICAL FIX: Comprehensive health checks
    db_healthy = await database_service.health_check()

    # Check external services
    external_services = {}
    try:
        # Test RentCast API key configuration
        from app.core.langgraph.tools.rentcast import RentCastConfig
        rentcast_config = RentCastConfig()
        external_services["rentcast"] = "configured" if rentcast_config.api_key else "missing_key"
    except Exception:
        external_services["rentcast"] = "error"

    try:
        # Test LLM API key configuration
        external_services["llm"] = "configured" if settings.LLM_API_KEY else "missing_key"
    except Exception:
        external_services["llm"] = "error"

    # Determine overall health
    all_healthy = db_healthy and all(status == "configured" for status in external_services.values())
    overall_status = "healthy" if all_healthy else "degraded"

    response = {
        "status": overall_status,
        "version": settings.VERSION,
        "environment": settings.ENVIRONMENT.value,
        "components": {
            "api": "healthy",
            "database": "healthy" if db_healthy else "unhealthy",
            "external_services": external_services
        },
        "timestamp": datetime.now().isoformat(),
    }

    # If DB is unhealthy, set the appropriate status code
    status_code = status.HTTP_200_OK if db_healthy else status.HTTP_503_SERVICE_UNAVAILABLE

    return JSONResponse(content=response, status_code=status_code)
