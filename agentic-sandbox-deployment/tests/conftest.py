"""Pytest configuration and shared fixtures for testing."""

import asyncio
import os
from typing import AsyncGenerator, Generator

import pytest
from httpx import AsyncClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from app.core.config import Settings, get_environment
from app.main import app
from app.models.database import get_session


# Test database configuration
TEST_DATABASE_URL = "sqlite:///./test.db"


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    """Create test-specific settings."""
    # Set test environment variables
    os.environ.update({
        "APP_ENV": "test",
        "DATABASE_URL": TEST_DATABASE_URL,
        "LLM_API_KEY": "test-key",
        "JWT_SECRET_KEY": "test-secret",
        "SENDGRID_API_KEY": "test-sendgrid-key",
        "POSTGRES_HOST": "localhost",
        "POSTGRES_DB": "test_db",
        "POSTGRES_USER": "test_user",
        "POSTGRES_PASSWORD": "test_password",
    })

    return Settings()


@pytest.fixture(scope="session")
def engine():
    """Create test database engine."""
    engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return engine


@pytest.fixture
def db_session(engine) -> Generator[Session, None, None]:
    """Create a fresh database session for each test."""
    with Session(engine) as session:
        yield session


@pytest.fixture
def override_get_session(db_session):
    """Override the get_session dependency to use test database."""
    def _get_test_session():
        return db_session

    app.dependency_overrides[get_session] = _get_test_session
    yield
    app.dependency_overrides.clear()


@pytest.fixture
async def client(override_get_session) -> AsyncGenerator[AsyncClient, None]:
    """Create test client with overridden dependencies."""
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac


@pytest.fixture
def mock_rentcast_response():
    """Mock response from RentCast API."""
    return {
        "average_rent": 2500,
        "median_rent": 2400,
        "min_rent": 1800,
        "max_rent": 3200,
        "sample_size": 45,
        "market_trend": "stable",
        "last_updated": "2024-01-15"
    }


@pytest.fixture
def mock_grok_response():
    """Mock response from Grok LLM."""
    return {
        "recommended_rents": [2200, 2400, 2600, 2800],
        "risk_assessment": ["low", "medium", "low", "high"],
        "implementation_timeline": ["1-2 months", "2-3 months", "3-6 months", "6+ months"],
        "expected_uplift": 8.5,
        "overall_risk": "medium",
        "market_analysis": "Market shows steady growth with low vacancy rates"
    }


@pytest.fixture
def sample_portfolio_data():
    """Sample portfolio data for testing."""
    return {
        "id": 1,
        "name": "Test Portfolio",
        "description": "Test portfolio for unit testing",
        "target_uplift": 5.0,
        "current_occupancy": 95.0,
        "properties": [
            {
                "id": 1,
                "address": "123 Main St, Anytown, ST 12345",
                "bedrooms": 2,
                "bathrooms": 1.0,
                "square_feet": 1000,
                "property_type": "apartment",
                "current_rent": 2000
            },
            {
                "id": 2,
                "address": "456 Oak Ave, Somewhere, ST 67890",
                "bedrooms": 3,
                "bathrooms": 2.0,
                "square_feet": 1500,
                "property_type": "house",
                "current_rent": 3000
            }
        ]
    }


@pytest.fixture
def sample_optimization_results():
    """Sample optimization results for testing."""
    return {
        "recommendations": [
            {
                "property_id": 1,
                "current_rent": 2000,
                "recommended_rent": 2200,
                "uplift_percentage": 10.0,
                "risk_level": "low",
                "implementation_timeline": "1-2 months"
            },
            {
                "property_id": 2,
                "current_rent": 3000,
                "recommended_rent": 3200,
                "uplift_percentage": 6.7,
                "risk_level": "medium",
                "implementation_timeline": "2-3 months"
            }
        ],
        "roi_analysis": {
            "summary": {
                "total_current_annual": 60000,
                "total_recommended_annual": 64800,
                "total_annual_increase": 4800,
                "average_roi": 12.5,
                "risk_adjusted_roi": 10.2
            }
        },
        "report_data": {
            "portfolio_summary": {
                "id": 1,
                "name": "Test Portfolio",
                "property_count": 2
            }
        }
    }


# Event loop fixture for async tests
@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()