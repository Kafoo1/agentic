"""Portfolio API endpoints for rent optimization.

This module provides REST API endpoints for portfolio management,
property tracking, and optimization workflow execution.
"""

import csv
import io
from datetime import datetime, UTC
from typing import List, Optional
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from sqlmodel import Session, select
from pydantic import BaseModel, Field

from app.api.v1.auth import get_current_session
from app.core.config import settings
from app.core.limiter import limiter
from app.core.logging import logger
from app.models.database import get_session
from app.models.portfolio import Portfolio, Property, OptimizationRun, Recommendation
from app.models.session import Session
from app.core.langgraph.agents import RentOptimizerAgent

router = APIRouter()

# CRITICAL FIX: Use dependency injection instead of global state
def get_optimizer_agent():
    """Get optimizer agent instance - avoids global state issues."""
    return RentOptimizerAgent()


# Pydantic schemas for API requests/responses
class PropertyCreate(BaseModel):
    """Schema for creating a new property."""
    address: str = Field(..., description="Property address")
    bedrooms: int = Field(default=1, description="Number of bedrooms")
    bathrooms: float = Field(default=1.0, description="Number of bathrooms")
    square_feet: Optional[int] = Field(default=None, description="Property size")
    property_type: str = Field(default="apartment", description="Type of property")
    current_rent: float = Field(default=0.0, description="Current monthly rent")


class PortfolioCreate(BaseModel):
    """Schema for creating a new portfolio."""
    name: str = Field(..., description="Portfolio name")
    description: Optional[str] = Field(default=None, description="Portfolio description")
    target_uplift: float = Field(default=5.0, description="Target rent increase %")
    current_occupancy: float = Field(default=95.0, description="Current occupancy rate %")
    properties: List[PropertyCreate] = Field(default_factory=list, description="List of properties")


class PortfolioResponse(BaseModel):
    """Schema for portfolio response."""
    id: int
    name: str
    description: Optional[str]
    target_uplift: float
    current_occupancy: float
    is_active: bool
    property_count: int
    created_at: str


class PropertyResponse(BaseModel):
    """Schema for property response."""
    id: int
    address: str
    bedrooms: int
    bathrooms: float
    square_feet: Optional[int]
    property_type: str
    current_rent: float
    created_at: str


class OptimizationRequest(BaseModel):
    """Schema for optimization request."""
    portfolio_id: int = Field(..., description="Portfolio to optimize")


class OptimizationStatus(BaseModel):
    """Schema for optimization status response."""
    run_id: int
    status: str
    message: str
    progress: Optional[float] = None


@router.post("/portfolios", response_model=PortfolioResponse)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("portfolio_create", ["10 per hour"])[0])
async def create_portfolio(
    portfolio_data: PortfolioCreate,
    session: Session = Depends(get_current_session),
    db: Session = Depends(get_session),
):
    """Create a new portfolio with properties.

    Args:
        portfolio_data: Portfolio creation data
        session: Current user session
        db: Database session

    Returns:
        PortfolioResponse: Created portfolio information
    """
    try:
        # Create portfolio
        portfolio = Portfolio(
            name=portfolio_data.name,
            description=portfolio_data.description,
            user_id=session.user_id,
            target_uplift=portfolio_data.target_uplift,
            current_occupancy=portfolio_data.current_occupancy,
            is_active=True
        )

        db.add(portfolio)
        db.commit()
        db.refresh(portfolio)

        # Create properties
        for prop_data in portfolio_data.properties:
            property_obj = Property(
                address=prop_data.address,
                bedrooms=prop_data.bedrooms,
                bathrooms=prop_data.bathrooms,
                square_feet=prop_data.square_feet,
                property_type=prop_data.property_type,
                current_rent=prop_data.current_rent,
                portfolio_id=portfolio.id
            )
            db.add(property_obj)

        db.commit()

        logger.info(
            "portfolio_created",
            portfolio_id=portfolio.id,
            user_id=session.user_id,
            property_count=len(portfolio_data.properties)
        )

        return PortfolioResponse(
            id=portfolio.id,
            name=portfolio.name,
            description=portfolio.description,
            target_uplift=portfolio.target_uplift,
            current_occupancy=portfolio.current_occupancy,
            is_active=portfolio.is_active,
            property_count=len(portfolio_data.properties),
            created_at=portfolio.created_at.isoformat()
        )

    except Exception as e:
        try:
            db.rollback()
        except Exception as rollback_error:
            logger.error("rollback_failed", error=str(rollback_error), original_error=str(e))
        logger.error("portfolio_creation_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create portfolio due to internal error"
        )


@router.post("/portfolios/{portfolio_id}/properties")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("property_create", ["20 per hour"])[0])
async def add_property(
    portfolio_id: int,
    property_data: PropertyCreate,
    session: Session = Depends(get_current_session),
    db: Session = Depends(get_session),
):
    """Add a property to an existing portfolio.

    Args:
        portfolio_id: Portfolio ID
        property_data: Property data
        session: Current user session
        db: Database session

    Returns:
        PropertyResponse: Created property information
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

        # Create property
        property_obj = Property(
            address=property_data.address,
            bedrooms=property_data.bedrooms,
            bathrooms=property_data.bathrooms,
            square_feet=property_data.square_feet,
            property_type=property_data.property_type,
            current_rent=property_data.current_rent,
            portfolio_id=portfolio_id
        )

        db.add(property_obj)
        db.commit()
        db.refresh(property_obj)

        logger.info(
            "property_added",
            portfolio_id=portfolio_id,
            property_id=property_obj.id,
            address=property_data.address
        )

        return PropertyResponse(
            id=property_obj.id,
            address=property_obj.address,
            bedrooms=property_obj.bedrooms,
            bathrooms=property_obj.bathrooms,
            square_feet=property_obj.square_feet,
            property_type=property_obj.property_type,
            current_rent=property_obj.current_rent,
            created_at=property_obj.created_at.isoformat()
        )

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error("property_creation_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to add property: {str(e)}"
        )


@router.post("/onboard/portfolio")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("portfolio_upload", ["5 per hour"])[0])
async def onboard_portfolio_csv(
    file: UploadFile = File(...),
    portfolio_name: str = "Imported Portfolio",
    session: Session = Depends(get_current_session),
    db: Session = Depends(get_session),
):
    """Create a portfolio from CSV file upload.

    Expected CSV format:
    address,bedrooms,bathrooms,square_feet,property_type,current_rent

    Args:
        file: CSV file with property data
        portfolio_name: Name for the new portfolio
        session: Current user session
        db: Database session

    Returns:
        PortfolioResponse: Created portfolio information
    """
    try:
        if not file.filename.endswith('.csv'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File must be a CSV file"
            )

        # CRITICAL FIX: Add file size validation to prevent DoS
        if file.size and file.size > 5 * 1024 * 1024:  # 5MB limit
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="CSV file too large. Maximum size is 5MB."
            )

        # Read CSV content with size limit
        content = await file.read()
        if len(content) > 5 * 1024 * 1024:  # Additional check
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="CSV file too large. Maximum size is 5MB."
            )

        csv_content = content.decode('utf-8')

        # Parse CSV
        csv_reader = csv.DictReader(io.StringIO(csv_content))
        properties_data = []

        for row_num, row in enumerate(csv_reader, start=2):  # Start at 2 for header row
            try:
                property_data = PropertyCreate(
                    address=row['address'],
                    bedrooms=int(row['bedrooms']),
                    bathrooms=float(row['bathrooms']),
                    square_feet=int(row['square_feet']) if row.get('square_feet') else None,
                    property_type=row.get('property_type', 'apartment'),
                    current_rent=float(row['current_rent'])
                )
                properties_data.append(property_data)
            except (KeyError, ValueError) as e:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid data in row {row_num}: {str(e)}"
                )

        if not properties_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="CSV file must contain at least one property"
            )

        # Create portfolio with properties
        portfolio_create = PortfolioCreate(
            name=portfolio_name,
            properties=properties_data
        )

        # Use existing create_portfolio logic
        portfolio = Portfolio(
            name=portfolio_create.name,
            description=f"Imported from {file.filename}",
            user_id=session.user_id,
            target_uplift=5.0,  # Default value
            current_occupancy=95.0,  # Default value
            is_active=True
        )

        db.add(portfolio)
        db.commit()
        db.refresh(portfolio)

        # Create properties
        for prop_data in portfolio_create.properties:
            property_obj = Property(
                address=prop_data.address,
                bedrooms=prop_data.bedrooms,
                bathrooms=prop_data.bathrooms,
                square_feet=prop_data.square_feet,
                property_type=prop_data.property_type,
                current_rent=prop_data.current_rent,
                portfolio_id=portfolio.id
            )
            db.add(property_obj)

        db.commit()

        logger.info(
            "portfolio_csv_imported",
            portfolio_id=portfolio.id,
            user_id=session.user_id,
            property_count=len(properties_data),
            filename=file.filename
        )

        return PortfolioResponse(
            id=portfolio.id,
            name=portfolio.name,
            description=portfolio.description,
            target_uplift=portfolio.target_uplift,
            current_occupancy=portfolio.current_occupancy,
            is_active=portfolio.is_active,
            property_count=len(properties_data),
            created_at=portfolio.created_at.isoformat()
        )

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error("portfolio_csv_import_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to import portfolio: {str(e)}"
        )


@router.get("/portfolios", response_model=List[PortfolioResponse])
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("portfolio_list", ["30 per minute"])[0])
async def list_portfolios(
    session: Session = Depends(get_current_session),
    db: Session = Depends(get_session),
):
    """List all portfolios for the current user.

    Args:
        session: Current user session
        db: Database session

    Returns:
        List[PortfolioResponse]: List of user's portfolios
    """
    try:
        portfolios = db.exec(
            select(Portfolio).where(Portfolio.user_id == session.user_id)
        ).all()

        # CRITICAL FIX: Use JOIN instead of N+1 queries
        from sqlalchemy import func

        # Get portfolios with property counts using LEFT JOIN
        portfolios_with_counts = db.exec(
            select(
                Portfolio,
                func.count(Property.id).label('property_count')
            )
            .outerjoin(Property, Portfolio.id == Property.portfolio_id)
            .where(Portfolio.user_id == session.user_id)
            .group_by(Portfolio.id)
        ).all()

        result = []
        for portfolio, property_count in portfolios_with_counts:
            result.append(PortfolioResponse(
                id=portfolio.id,
                name=portfolio.name,
                description=portfolio.description,
                target_uplift=portfolio.target_uplift,
                current_occupancy=portfolio.current_occupancy,
                is_active=portfolio.is_active,
                property_count=property_count,
                created_at=portfolio.created_at.isoformat()
            ))

        return result

    except Exception as e:
        logger.error("portfolio_list_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list portfolios: {str(e)}"
        )


@router.get("/portfolios/{portfolio_id}", response_model=PortfolioResponse)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("portfolio_get", ["30 per minute"])[0])
async def get_portfolio(
    portfolio_id: int,
    session: Session = Depends(get_current_session),
    db: Session = Depends(get_session),
):
    """Get detailed information about a specific portfolio.

    Args:
        portfolio_id: Portfolio ID
        session: Current user session
        db: Database session

    Returns:
        PortfolioResponse: Portfolio details
    """
    try:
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

        # Count properties
        property_count = db.exec(
            select(Property).where(Property.portfolio_id == portfolio_id)
        ).first()

        return PortfolioResponse(
            id=portfolio.id,
            name=portfolio.name,
            description=portfolio.description,
            target_uplift=portfolio.target_uplift,
            current_occupancy=portfolio.current_occupancy,
            is_active=portfolio.is_active,
            property_count=property_count if property_count else 0,
            created_at=portfolio.created_at.isoformat()
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("portfolio_get_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get portfolio: {str(e)}"
        )


@router.get("/portfolios/{portfolio_id}/properties", response_model=List[PropertyResponse])
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("property_list", ["50 per minute"])[0])
async def list_properties(
    portfolio_id: int,
    session: Session = Depends(get_current_session),
    db: Session = Depends(get_session),
):
    """List all properties in a portfolio.

    Args:
        portfolio_id: Portfolio ID
        session: Current user session
        db: Database session

    Returns:
        List[PropertyResponse]: List of properties in the portfolio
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

        properties = db.exec(
            select(Property).where(Property.portfolio_id == portfolio_id)
        ).all()

        result = []
        for property_obj in properties:
            result.append(PropertyResponse(
                id=property_obj.id,
                address=property_obj.address,
                bedrooms=property_obj.bedrooms,
                bathrooms=property_obj.bathrooms,
                square_feet=property_obj.square_feet,
                property_type=property_obj.property_type,
                current_rent=property_obj.current_rent,
                created_at=property_obj.created_at.isoformat()
            ))

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error("property_list_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list properties: {str(e)}"
        )


@router.post("/run-optimization", response_model=OptimizationStatus)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("optimization_run", ["5 per hour"])[0])
async def run_optimization(
    request: OptimizationRequest,
    session: Session = Depends(get_current_session),
    db: Session = Depends(get_session),
):
    """Run rent optimization on a portfolio.

    Args:
        request: Optimization request with portfolio_id
        session: Current user session
        db: Database session

    Returns:
        OptimizationStatus: Status of the optimization run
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

        # Create optimization run record
        optimization_run = OptimizationRun(
            portfolio_id=request.portfolio_id,
            status="running",
            started_at=datetime.now(UTC)
        )

        db.add(optimization_run)
        db.commit()
        db.refresh(optimization_run)

        # Prepare portfolio data for optimization
        portfolio_data = {
            "id": portfolio.id,
            "name": portfolio.name,
            "target_uplift": portfolio.target_uplift,
            "current_occupancy": portfolio.current_occupancy,
            "properties": [
                {
                    "id": prop.id,
                    "address": prop.address,
                    "bedrooms": prop.bedrooms,
                    "current_rent": prop.current_rent,
                    "property_type": prop.property_type
                }
                for prop in properties
            ]
        }

        # Run optimization in background (for now, run synchronously)
        try:
            session_id = str(uuid4())
            # CRITICAL FIX: Use dependency injection instead of global state
            agent = get_optimizer_agent()
            result = await agent.run_optimization(portfolio_data, session_id)

            # Update optimization run with results
            optimization_run.status = "completed"
            optimization_run.completed_at = datetime.now(UTC)
            optimization_run.results = result

            # Create recommendation records
            recommendations = result.get("recommendations", [])
            for rec in recommendations:
                recommendation = Recommendation(
                    optimization_run_id=optimization_run.id,
                    property_id=rec["property_id"],
                    current_rent=rec["current_rent"],
                    recommended_rent=rec["recommended_rent"],
                    uplift_percentage=rec["uplift_percentage"],
                    risk_level=rec["risk_level"],
                    implementation_timeline=rec["implementation_timeline"],
                    roi_projection=result.get("roi_analysis", {})
                )
                db.add(recommendation)

            db.commit()

            logger.info(
                "optimization_completed",
                run_id=optimization_run.id,
                portfolio_id=request.portfolio_id,
                property_count=len(properties),
                recommendation_count=len(recommendations)
            )

            return OptimizationStatus(
                run_id=optimization_run.id,
                status="completed",
                message=f"Optimization completed for {len(properties)} properties",
                progress=100.0
            )

        except Exception as e:
            # Update optimization run with error
            optimization_run.status = "failed"
            optimization_run.completed_at = datetime.now(UTC)
            optimization_run.error_message = str(e)
            db.commit()

            logger.error(
                "optimization_failed",
                run_id=optimization_run.id,
                portfolio_id=request.portfolio_id,
                error=str(e)
            )

            return OptimizationStatus(
                run_id=optimization_run.id,
                status="failed",
                message=f"Optimization failed: {str(e)}"
            )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("optimization_run_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to run optimization: {str(e)}"
        )


@router.get("/portfolios/{portfolio_id}/recommendations", response_model=List[Dict])
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("recommendation_list", ["30 per minute"])[0])
async def get_optimization_recommendations(
    portfolio_id: int,
    session: Session = Depends(get_current_session),
    db: Session = Depends(get_session),
):
    """Get optimization recommendations for a portfolio.

    Args:
        portfolio_id: Portfolio ID
        session: Current user session
        db: Database session

    Returns:
        List[Dict]: List of optimization recommendations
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

        result = []
        for rec in recommendations:
            property_info = db.exec(
                select(Property).where(Property.id == rec.property_id)
            ).first()

            result.append({
                "recommendation_id": rec.id,
                "property_id": rec.property_id,
                "property_address": property_info.address if property_info else "Unknown",
                "current_rent": rec.current_rent,
                "recommended_rent": rec.recommended_rent,
                "uplift_percentage": rec.uplift_percentage,
                "risk_level": rec.risk_level,
                "implementation_timeline": rec.implementation_timeline,
                "is_approved": rec.is_approved,
                "is_implemented": rec.is_implemented,
                "created_at": rec.created_at.isoformat()
            })

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error("recommendation_get_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get recommendations: {str(e)}"
        )


@router.get("/optimization-runs/{run_id}", response_model=Dict)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS.get("optimization_status", ["30 per minute"])[0])
async def get_optimization_run_status(
    run_id: int,
    session: Session = Depends(get_current_session),
    db: Session = Depends(get_session),
):
    """Get detailed status of an optimization run.

    Args:
        run_id: Optimization run ID
        session: Current user session
        db: Database session

    Returns:
        Dict: Detailed optimization run information
    """
    try:
        # Get optimization run with portfolio verification
        optimization_run = db.exec(
            select(OptimizationRun)
            .join(Portfolio)
            .where(
                OptimizationRun.id == run_id,
                Portfolio.user_id == session.user_id
            )
        ).first()

        if not optimization_run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Optimization run not found"
            )

        # Calculate progress for running optimizations
        progress = None
        if optimization_run.status == "running":
            # Simple progress calculation based on time elapsed
            elapsed = datetime.now(UTC) - optimization_run.started_at
            # Assume 2-3 minutes for full optimization
            estimated_duration = 180  # seconds
            progress = min(95.0, (elapsed.total_seconds() / estimated_duration) * 100)

        return {
            "run_id": optimization_run.id,
            "portfolio_id": optimization_run.portfolio_id,
            "status": optimization_run.status,
            "started_at": optimization_run.started_at.isoformat() if optimization_run.started_at else None,
            "completed_at": optimization_run.completed_at.isoformat() if optimization_run.completed_at else None,
            "progress": progress,
            "error_message": optimization_run.error_message,
            "recommendation_count": len(db.exec(
                select(Recommendation).where(
                    Recommendation.optimization_run_id == run_id
                )
            ).all())
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error("optimization_status_get_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get optimization status: {str(e)}"
        )