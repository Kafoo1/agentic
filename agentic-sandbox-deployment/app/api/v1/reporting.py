"""Reporting API endpoints for rent optimization reports.

This module provides REST API endpoints for generating and delivering
rent optimization reports in various formats.
"""

from datetime import datetime, UTC
from typing import List, Optional
from io import BytesIO

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    BackgroundTasks,
    status,
    Response
)
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select
from pydantic import BaseModel, Field, EmailStr

from app.api.v1.auth import get_current_session
from app.core.config import settings
from app.core.limiter import limiter
from app.core.logging import logger
from app.models.database import get_session
from app.models.portfolio import Portfolio, Property, OptimizationRun, Recommendation
from app.models.session import Session
from app.services.reporting import ReportingService

router = APIRouter()
reporting_service = ReportingService()


# Pydantic schemas for API requests/responses
class ReportRequest(BaseModel):
    """Schema for report generation request."""
    portfolio_id: int = Field(..., description="Portfolio ID to generate report for")
    format: str = Field(default="pdf", description="Report format (pdf or html)")
    include_charts: bool = Field(default=True, description="Include charts in report")
    custom_message: Optional[str] = Field(default=None, description="Custom message for email reports")


class EmailReportRequest(BaseModel):
    """Schema for email report request."""
    portfolio_id: int = Field(..., description="Portfolio ID")
    recipient_email: EmailStr = Field(..., description="Email recipient")
    format: str = Field(default="pdf", description="Report format")
    custom_message: Optional[str] = Field(default=None, description="Custom message")


class ReportResponse(BaseModel):
    """Schema for report response."""
    report_id: str
    portfolio_id: int
    format: str
    size_bytes: int
    generated_at: str
    download_url: Optional[str] = None


class EmailReportResponse(BaseModel):
    """Schema for email report response."""
    email_id: str
    recipient_email: str
    portfolio_id: int
    format: str
    sent_at: str
    status: str


@router.post("/generate-report", response_model=ReportResponse)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("report_generate", ["5 per hour"])[0])
async def generate_report(
    request: ReportRequest,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_current_session),
    db: Session = Depends(get_session),
):
    """Generate a rent optimization report for a portfolio.

    Args:
        request: Report generation parameters
        background_tasks: FastAPI background tasks
        session: Current user session
        db: Database session

    Returns:
        ReportResponse: Generated report information
    """
    try:
        # Verify portfolio exists and belongs to user
        portfolio = db.exec(
            select(Portfolio).where(
                Portfolio.id == request.portfolio_id,
                Portfolio.user_id == session.user_id
            )
        ).first()

        if not portfolio:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Portfolio not found"
            )

        # Get portfolio properties
        properties = db.exec(
            select(Property).where(Property.portfolio_id == request.portfolio_id)
        ).all()

        if not properties:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Portfolio must contain at least one property"
            )

        # Get latest optimization run
        optimization_run = db.exec(
            select(OptimizationRun).where(
                OptimizationRun.portfolio_id == request.portfolio_id,
                OptimizationRun.status == "completed"
            ).order_by(OptimizationRun.created_at.desc())
        ).first()

        if not optimization_run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No completed optimization runs found for this portfolio"
            )

        # Get recommendations
        recommendations = db.exec(
            select(Recommendation).where(
                Recommendation.optimization_run_id == optimization_run.id
            )
        ).all()

        if not recommendations:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No recommendations found for this optimization run"
            )

        # Generate report
        report_bytes = await reporting_service.generate_portfolio_report(
            portfolio=portfolio,
            properties=properties,
            recommendations=recommendations,
            optimization_run=optimization_run,
            format=request.format
        )

        # Create response
        report_id = f"report_{portfolio.id}_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}"

        logger.info(
            "report_generated",
            report_id=report_id,
            portfolio_id=portfolio.id,
            user_id=session.user_id,
            format=request.format,
            size_bytes=len(report_bytes)
        )

        return ReportResponse(
            report_id=report_id,
            portfolio_id=portfolio.id,
            format=request.format,
            size_bytes=len(report_bytes),
            generated_at=datetime.now(UTC).isoformat(),
            download_url=f"/api/v1/reports/{report_id}/download"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("report_generation_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate report: {str(e)}"
        )


@router.get("/reports/{report_id}/download")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("report_download", ["10 per hour"])[0])
async def download_report(
    report_id: str,
    session: Session = Depends(get_current_session),
):
    """Download a generated report.

    Args:
        report_id: Report identifier
        session: Current user session

    Returns:
        StreamingResponse: Report file download
    """
    try:
        # In a real implementation, you would retrieve the report from storage
        # For now, we'll generate a simple example report
        report_content = f"Sample report content for {report_id}"

        # Create a streaming response
        def generate():
            yield report_content

        return StreamingResponse(
            generate(),
            media_type="text/plain",
            headers={"Content-Disposition": f"attachment; filename={report_id}.txt"}
        )

    except Exception as e:
        logger.error("report_download_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to download report: {str(e)}"
        )


@router.post("/email-report", response_model=EmailReportResponse)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("report_email", ["3 per hour"])[0])
async def email_report(
    request: EmailReportRequest,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_current_session),
    db: Session = Depends(get_session),
):
    """Generate and email a rent optimization report.

    Args:
        request: Email report parameters
        background_tasks: FastAPI background tasks
        session: Current user session
        db: Database session

    Returns:
        EmailReportResponse: Email delivery status
    """
    try:
        # Verify portfolio exists and belongs to user
        portfolio = db.exec(
            select(Portfolio).where(
                Portfolio.id == request.portfolio_id,
                Portfolio.user_id == session.user_id
            )
        ).first()

        if not portfolio:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Portfolio not found"
            )

        # Get portfolio properties
        properties = db.exec(
            select(Property).where(Property.portfolio_id == request.portfolio_id)
        ).all()

        if not properties:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Portfolio must contain at least one property"
            )

        # Get latest optimization run
        optimization_run = db.exec(
            select(OptimizationRun).where(
                OptimizationRun.portfolio_id == request.portfolio_id,
                OptimizationRun.status == "completed"
            ).order_by(OptimizationRun.created_at.desc())
        ).first()

        if not optimization_run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No completed optimization runs found for this portfolio"
            )

        # Get recommendations
        recommendations = db.exec(
            select(Recommendation).where(
                Recommendation.optimization_run_id == optimization_run.id
            )
        ).all()

        if not recommendations:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No recommendations found for this optimization run"
            )

        # Generate report
        report_bytes = await reporting_service.generate_portfolio_report(
            portfolio=portfolio,
            properties=properties,
            recommendations=recommendations,
            optimization_run=optimization_run,
            format=request.format
        )

        # Send email in background
        background_tasks.add_task(
            reporting_service.send_report_email,
            report_bytes,
            request.format,
            request.recipient_email,
            portfolio.name,
            request.custom_message
        )

        email_id = f"email_{portfolio.id}_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}"

        logger.info(
            "report_email_queued",
            email_id=email_id,
            recipient=request.recipient_email,
            portfolio_id=portfolio.id,
            format=request.format
        )

        return EmailReportResponse(
            email_id=email_id,
            recipient_email=request.recipient_email,
            portfolio_id=portfolio.id,
            format=request.format,
            sent_at=datetime.now(UTC).isoformat(),
            status="queued"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("report_email_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to queue report email: {str(e)}"
        )


@router.get("/portfolios/{portfolio_id}/report-preview")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("report_preview", ["10 per hour"])[0])
async def get_report_preview(
    portfolio_id: int,
    format: str = "html",
    session: Session = Depends(get_current_session),
    db: Session = Depends(get_session),
):
    """Get a preview of a portfolio report.

    Args:
        portfolio_id: Portfolio ID
        format: Report format (html or pdf)
        session: Current user session
        db: Database session

    Returns:
        Report content as HTML or PDF
    """
    try:
        # Verify portfolio exists and belongs to user
        portfolio = db.exec(
            select(Portfolio).where(
                Portfolio.id == portfolio_id,
                Portfolio.user_id == session.user_id
            )
        ).first()

        if not portfolio:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Portfolio not found"
            )

        # Get portfolio properties
        properties = db.exec(
            select(Property).where(Property.portfolio_id == portfolio_id)
        ).all()

        if not properties:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Portfolio must contain at least one property"
            )

        # Get latest optimization run
        optimization_run = db.exec(
            select(OptimizationRun).where(
                OptimizationRun.portfolio_id == portfolio_id,
                OptimizationRun.status == "completed"
            ).order_by(OptimizationRun.created_at.desc())
        ).first()

        if not optimization_run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No completed optimization runs found for this portfolio"
            )

        # Get recommendations
        recommendations = db.exec(
            select(Recommendation).where(
                Recommendation.optimization_run_id == optimization_run.id
            )
        ).all()

        if not recommendations:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No recommendations found for this optimization run"
            )

        # Generate report
        report_bytes = await reporting_service.generate_portfolio_report(
            portfolio=portfolio,
            properties=properties,
            recommendations=recommendations,
            optimization_run=optimization_run,
            format=format
        )

        # Return appropriate content type
        if format.lower() == "pdf":
            return Response(
                content=report_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": f"inline; filename=report_{portfolio.name}.pdf"}
            )
        else:  # HTML
            return Response(
                content=report_bytes.decode('utf-8'),
                media_type="text/html"
            )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("report_preview_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate report preview: {str(e)}"
        )


@router.get("/report-templates")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("report_templates", ["20 per minute"])[0])
async def list_report_templates(
    session: Session = Depends(get_current_session),
):
    """List available report templates.

    Args:
        session: Current user session

    Returns:
        List of available report templates
    """
    try:
        # In a real implementation, you would query a database for templates
        templates = [
            {
                "id": "standard",
                "name": "Standard Report",
                "description": "Default rent optimization report with charts and analytics",
                "formats": ["pdf", "html"],
                "is_default": True
            },
            {
                "id": "executive",
                "name": "Executive Summary",
                "description": "High-level summary focused on key metrics and ROI",
                "formats": ["pdf", "html"],
                "is_default": False
            },
            {
                "id": "detailed",
                "name": "Detailed Analysis",
                "description": "Comprehensive report with all property details and market data",
                "formats": ["pdf", "html"],
                "is_default": False
            }
        ]

        return templates

    except Exception as e:
        logger.error("report_templates_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list report templates: {str(e)}"
        )