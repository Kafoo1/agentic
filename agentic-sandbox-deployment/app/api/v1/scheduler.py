"""Scheduler API endpoints for managing automated tasks.

This module provides REST API endpoints for managing scheduled
rent optimization tasks and monitoring scheduler status.
"""

from datetime import datetime, UTC, timedelta
from typing import Dict, List, Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    BackgroundTasks,
    status,
)
from pydantic import BaseModel, Field
from sqlmodel import Session

from app.api.v1.auth import get_current_session
from app.core.config import settings
from app.core.limiter import limiter
from app.core.logging import logger
from app.models.database import get_session
from app.models.session import Session
from app.services.scheduler import SchedulerService

router = APIRouter()
scheduler_service = SchedulerService()


# Pydantic schemas for API requests/responses
class ScheduleOptimizationRequest(BaseModel):
    """Schema for scheduling optimization request."""
    portfolio_id: int = Field(..., description="Portfolio ID to optimize")
    schedule_time: Optional[datetime] = Field(
        default=None,
        description="When to run the optimization (defaults to now + 1 hour)"
    )
    job_id: Optional[str] = Field(default=None, description="Custom job ID")


class SchedulerStatusResponse(BaseModel):
    """Schema for scheduler status response."""
    status: str
    scheduler: Dict
    timestamp: str


class ScheduledJobResponse(BaseModel):
    """Schema for scheduled job response."""
    job_id: str
    name: str
    next_run: Optional[str]
    trigger: str
    portfolio_id: Optional[int] = None


@router.post("/schedule-optimization", response_model=ScheduledJobResponse)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("schedule_optimization", ["10 per hour"])[0])
async def schedule_optimization(
    request: ScheduleOptimizationRequest,
    session: Session = Depends(get_current_session),
):
    """Schedule a portfolio optimization to run at a specific time.

    Args:
        request: Schedule optimization parameters
        session: Current user session

    Returns:
        ScheduledJobResponse: Information about the scheduled job
    """
    try:
        # Set default schedule time if not provided
        schedule_time = request.schedule_time
        if not schedule_time:
            schedule_time = datetime.now(UTC) + timedelta(hours=1)

        # Validate schedule time is in the future
        if schedule_time <= datetime.now(UTC):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Schedule time must be in the future"
            )

        # Schedule the optimization
        job_id = request.job_id or f"portfolio_{request.portfolio_id}_{schedule_time.strftime('%Y%m%d_%H%M')}"

        scheduler_service.schedule_portfolio_optimization(
            portfolio_id=request.portfolio_id,
            schedule_time=schedule_time,
            job_id=job_id
        )

        logger.info(
            "optimization_scheduled",
            portfolio_id=request.portfolio_id,
            schedule_time=schedule_time.isoformat(),
            job_id=job_id,
            user_id=session.user_id
        )

        return ScheduledJobResponse(
            job_id=job_id,
            name=f"Portfolio Optimization {request.portfolio_id}",
            next_run=schedule_time.isoformat(),
            trigger=f"date[{schedule_time.isoformat()}]",
            portfolio_id=request.portfolio_id
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("schedule_optimization_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to schedule optimization: {str(e)}"
        )


@router.get("/status", response_model=SchedulerStatusResponse)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("scheduler_status", ["30 per minute"])[0])
async def get_scheduler_status(
    session: Session = Depends(get_current_session),
):
    """Get current scheduler status and running jobs.

    Args:
        session: Current user session

    Returns:
        SchedulerStatusResponse: Current scheduler status
    """
    try:
        status_data = scheduler_service.get_scheduler_status()

        return SchedulerStatusResponse(
            status=status_data["status"],
            scheduler=status_data,
            timestamp=datetime.now(UTC).isoformat()
        )

    except Exception as e:
        logger.error("get_scheduler_status_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get scheduler status: {str(e)}"
        )


@router.get("/jobs", response_model=List[ScheduledJobResponse])
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("scheduler_jobs", ["20 per minute"])[0])
async def list_scheduled_jobs(
    session: Session = Depends(get_current_session),
):
    """List all scheduled optimization jobs.

    Args:
        session: Current user session

    Returns:
        List[ScheduledJobResponse]: List of scheduled jobs
    """
    try:
        status_data = scheduler_service.get_scheduler_status()

        jobs = []
        for job_info in status_data.get("jobs", []):
            # Extract portfolio ID from job ID if possible
            portfolio_id = None
            job_id = job_info["id"]

            if job_id.startswith("portfolio_optimization_"):
                try:
                    portfolio_id = int(job_id.split("_")[2])
                except (ValueError, IndexError):
                    pass
            elif job_id.startswith("portfolio_"):
                try:
                    portfolio_id = int(job_id.split("_")[1])
                except (ValueError, IndexError):
                    pass

            jobs.append(ScheduledJobResponse(
                job_id=job_info["id"],
                name=job_info["name"],
                next_run=job_info["next_run"],
                trigger=job_info["trigger"],
                portfolio_id=portfolio_id
            ))

        return jobs

    except Exception as e:
        logger.error("list_scheduled_jobs_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list scheduled jobs: {str(e)}"
        )


@router.delete("/jobs/{job_id}")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("scheduler_job_delete", ["10 per minute"])[0])
async def delete_scheduled_job(
    job_id: str,
    session: Session = Depends(get_current_session),
):
    """Delete a scheduled optimization job.

    Args:
        job_id: Job ID to delete
        session: Current user session

    Returns:
        dict: Deletion confirmation
    """
    try:
        if not scheduler_service.scheduler:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Scheduler not initialized"
            )

        # Check if job exists
        job = scheduler_service.scheduler.get_job(job_id)
        if not job:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Job '{job_id}' not found"
            )

        # Delete the job
        scheduler_service.scheduler.remove_job(job_id)

        logger.info(
            "scheduled_job_deleted",
            job_id=job_id,
            user_id=session.user_id
        )

        return {
            "message": f"Job '{job_id}' deleted successfully",
            "job_id": job_id
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error("delete_scheduled_job_error", job_id=job_id, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete job: {str(e)}"
        )


@router.post("/start")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("scheduler_start", ["5 per minute"])[0])
async def start_scheduler(
    session: Session = Depends(get_current_session),
):
    """Start the scheduler service.

    Args:
        session: Current user session

    Returns:
        dict: Start confirmation
    """
    try:
        await scheduler_service.start()

        logger.info("scheduler_started_via_api", user_id=session.user_id)

        return {
            "message": "Scheduler started successfully",
            "timestamp": datetime.now(UTC).isoformat()
        }

    except Exception as e:
        logger.error("start_scheduler_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start scheduler: {str(e)}"
        )


@router.post("/stop")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("scheduler_stop", ["5 per minute"])[0])
async def stop_scheduler(
    session: Session = Depends(get_current_session),
):
    """Stop the scheduler service.

    Args:
        session: Current user session

    Returns:
        dict: Stop confirmation
    """
    try:
        await scheduler_service.stop()

        logger.info("scheduler_stopped_via_api", user_id=session.user_id)

        return {
            "message": "Scheduler stopped successfully",
            "timestamp": datetime.now(UTC).isoformat()
        }

    except Exception as e:
        logger.error("stop_scheduler_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to stop scheduler: {str(e)}"
        )


@router.get("/health")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("scheduler_health", ["30 per minute"])[0])
async def scheduler_health_check(
    session: Session = Depends(get_current_session),
):
    """Health check for scheduler service.

    Args:
        session: Current user session

    Returns:
        dict: Health status information
    """
    try:
        health_data = await scheduler_service.health_check()

        return health_data

    except Exception as e:
        logger.error("scheduler_health_check_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Scheduler health check failed: {str(e)}"
        )


@router.get("/circuit-breakers")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("circuit_breaker_status", ["20 per minute"])[0])
async def get_circuit_breaker_status(
    session: Session = Depends(get_current_session),
):
    """Get status of all circuit breakers.

    Args:
        session: Current user session

    Returns:
        dict: Circuit breaker states
    """
    try:
        from app.utils.circuit_breaker import circuit_breaker_manager

        states = circuit_breaker_manager.get_all_states()

        return {
            "circuit_breakers": states,
            "timestamp": datetime.now(UTC).isoformat()
        }

    except Exception as e:
        logger.error("circuit_breaker_status_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get circuit breaker status: {str(e)}"
        )


@router.post("/circuit-breakers/reset")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("circuit_breaker_reset", ["3 per minute"])[0])
async def reset_circuit_breakers(
    session: Session = Depends(get_current_session),
):
    """Reset all circuit breakers to closed state.

    Args:
        session: Current user session

    Returns:
        dict: Reset confirmation
    """
    try:
        from app.utils.circuit_breaker import circuit_breaker_manager

        circuit_breaker_manager.reset_all()

        logger.info("circuit_breakers_reset", user_id=session.user_id)

        return {
            "message": "All circuit breakers reset successfully",
            "timestamp": datetime.now(UTC).isoformat()
        }

    except Exception as e:
        logger.error("circuit_breaker_reset_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to reset circuit breakers: {str(e)}"
        )