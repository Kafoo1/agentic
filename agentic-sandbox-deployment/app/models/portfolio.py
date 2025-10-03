"""Portfolio and property models for rent optimization.

This module contains SQLModel definitions for portfolio management,
property tracking, and optimization recommendations.
"""

from datetime import datetime, UTC
from typing import Dict, List, Optional, TYPE_CHECKING
import json

from sqlmodel import Field, Relationship, JSON, Column
from sqlalchemy import Text

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.user import User


class Property(BaseModel, table=True):
    """Property model for storing individual rental property information.

    Attributes:
        id: Primary key
        address: Full property address
        bedrooms: Number of bedrooms
        bathrooms: Number of bathrooms
        square_feet: Property size in square feet
        property_type: Type of property (apartment, house, condo, etc.)
        current_rent: Current monthly rent amount
        portfolio_id: Foreign key to portfolio
        portfolio: Relationship to parent portfolio
        created_at: When the property was added
    """
    id: int = Field(default=None, primary_key=True)
    address: str = Field(index=True)
    bedrooms: int = Field(default=1)
    bathrooms: float = Field(default=1.0)
    square_feet: Optional[int] = Field(default=None)
    property_type: str = Field(default="apartment")  # apartment, house, condo, etc.
    current_rent: float = Field(default=0.0)
    portfolio_id: int = Field(foreign_key="portfolio.id")
    portfolio: "Portfolio" = Relationship(back_populates="properties")


class Portfolio(BaseModel, table=True):
    """Portfolio model for storing rental property portfolios.

    Attributes:
        id: Primary key
        name: Portfolio name
        description: Portfolio description
        user_id: Owner of the portfolio
        user: Relationship to owner
        properties: List of properties in portfolio
        target_uplift: Target rent increase percentage
        current_occupancy: Current occupancy rate
        settings: JSON configuration for optimization settings
        is_active: Whether portfolio is active for optimization
        created_at: When the portfolio was created
    """
    id: int = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    description: Optional[str] = Field(default=None)
    user_id: int = Field(foreign_key="user.id")
    user: "User" = Relationship(back_populates="portfolios")
    properties: List[Property] = Relationship(
        back_populates="portfolio",
        cascade_delete=True
    )
    target_uplift: float = Field(default=5.0)  # Target rent increase %
    current_occupancy: float = Field(default=95.0)  # Current occupancy rate %
    settings: Dict = Field(
        default_factory=dict,
        sa_column=Column(JSON)
    )
    is_active: bool = Field(default=True)
    properties: List[Property] = Relationship(back_populates="portfolio")


class OptimizationRun(BaseModel, table=True):
    """Optimization run model for tracking rent optimization executions.

    Attributes:
        id: Primary key
        portfolio_id: Portfolio being optimized
        portfolio: Relationship to portfolio
        status: Run status (pending, running, completed, failed)
        started_at: When optimization started
        completed_at: When optimization finished
        error_message: Error details if failed
        results: JSON results of optimization
        created_at: When the run record was created
    """
    id: int = Field(default=None, primary_key=True)
    portfolio_id: int = Field(foreign_key="portfolio.id")
    portfolio: Portfolio = Relationship()
    status: str = Field(default="pending")  # pending, running, completed, failed
    started_at: Optional[datetime] = Field(default=None)
    completed_at: Optional[datetime] = Field(default=None)
    error_message: Optional[str] = Field(default=None, sa_column=Column(Text))
    results: Dict = Field(
        default_factory=dict,
        sa_column=Column(JSON)
    )


class Recommendation(BaseModel, table=True):
    """Recommendation model for storing individual property recommendations.

    Attributes:
        id: Primary key
        optimization_run_id: Related optimization run
        optimization_run: Relationship to optimization run
        property_id: Property being optimized
        property: Relationship to property
        current_rent: Current rent at time of analysis
        recommended_rent: Recommended new rent
        uplift_percentage: Percentage increase
        risk_level: Risk assessment (low, medium, high)
        implementation_timeline: Suggested timeline
        market_data: JSON market data used
        roi_projection: JSON ROI calculations
        is_approved: Whether recommendation was approved
        is_implemented: Whether recommendation was implemented
        created_at: When recommendation was created
    """
    id: int = Field(default=None, primary_key=True)
    optimization_run_id: int = Field(foreign_key="optimizationrun.id")
    optimization_run: OptimizationRun = Relationship()
    property_id: int = Field(foreign_key="property.id")
    property: Property = Relationship()
    current_rent: float
    recommended_rent: float
    uplift_percentage: float
    risk_level: str = Field(default="medium")  # low, medium, high
    implementation_timeline: str = Field(default="3-6 months")
    market_data: Dict = Field(
        default_factory=dict,
        sa_column=Column(JSON)
    )
    roi_projection: Dict = Field(
        default_factory=dict,
        sa_column=Column(JSON)
    )
    is_approved: bool = Field(default=False)
    is_implemented: bool = Field(default=False)


# Add relationships to User model
def add_portfolio_relationships():
    """Add portfolio relationships to User model to avoid circular imports."""
    try:
        from app.models.user import User
        User.portfolios = Relationship(back_populates="user", cascade_delete=True)
    except ImportError:
        # Handle case where User model is not available
        pass