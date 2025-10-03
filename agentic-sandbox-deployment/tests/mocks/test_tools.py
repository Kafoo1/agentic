"""Mock implementations for external tools and services."""

from unittest.mock import AsyncMock, Mock
import pytest


class MockRentCastTool:
    """Mock implementation of RentCast API tool."""

    def __init__(self, response_data=None):
        """Initialize mock with response data."""
        self.response_data = response_data or {
            "average_rent": 2500,
            "median_rent": 2400,
            "min_rent": 1800,
            "max_rent": 3200,
            "sample_size": 45,
            "market_trend": "stable",
            "last_updated": "2024-01-15"
        }

    async def ainvoke(self, params):
        """Mock invoke method."""
        return self.response_data


class MockGrokLLMTool:
    """Mock implementation of Grok LLM tool."""

    def __init__(self, response_data=None):
        """Initialize mock with response data."""
        self.response_data = response_data or {
            "recommended_rents": [2200, 2400, 2600, 2800],
            "risk_assessment": ["low", "medium", "low", "high"],
            "implementation_timeline": ["1-2 months", "2-3 months", "3-6 months", "6+ months"],
            "expected_uplift": 8.5,
            "overall_risk": "medium",
            "market_analysis": "Market shows steady growth with low vacancy rates"
        }

    async def ainvoke(self, params):
        """Mock invoke method."""
        return self.response_data


class MockSendGridClient:
    """Mock implementation of SendGrid client."""

    def __init__(self, success=True):
        """Initialize mock with success status."""
        self.success = success
        self.status_code = 202 if success else 500
        self.body = b"OK" if success else b"Internal Server Error"

    def send(self, request_body):
        """Mock send method."""
        return MockSendGridResponse(self.status_code, self.body)


class MockSendGridResponse:
    """Mock SendGrid response."""

    def __init__(self, status_code, body):
        """Initialize mock response."""
        self.status_code = status_code
        self.body = body


@pytest.fixture
def mock_rentcast_tool():
    """Create mock RentCast tool."""
    return MockRentCastTool()


@pytest.fixture
def mock_grok_tool():
    """Create mock Grok LLM tool."""
    return MockGrokLLMTool()


@pytest.fixture
def mock_sendgrid_client():
    """Create mock SendGrid client."""
    return MockSendGridClient()


@pytest.fixture
def mock_optimization_agent():
    """Create mock optimization agent."""
    agent = Mock()
    agent.run_optimization = AsyncMock(return_value={
        "recommendations": [
            {
                "property_id": 1,
                "current_rent": 2000,
                "recommended_rent": 2200,
                "uplift_percentage": 10.0,
                "risk_level": "low",
                "implementation_timeline": "1-2 months"
            }
        ],
        "roi_analysis": {
            "summary": {
                "total_current_annual": 24000,
                "total_recommended_annual": 26400,
                "total_annual_increase": 2400,
                "average_roi": 12.0
            }
        }
    })
    return agent


# Test fixtures for different scenarios
@pytest.fixture
def rentcast_success_response():
    """Successful RentCast API response."""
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
def rentcast_error_response():
    """Error response from RentCast API."""
    return {
        "error": "API rate limit exceeded",
        "code": "RATE_LIMIT_EXCEEDED"
    }


@pytest.fixture
def grok_success_response():
    """Successful Grok LLM response."""
    return {
        "recommended_rents": [2200, 2400, 2600, 2800],
        "risk_assessment": ["low", "medium", "low", "high"],
        "implementation_timeline": ["1-2 months", "2-3 months", "3-6 months", "6+ months"],
        "expected_uplift": 8.5,
        "overall_risk": "medium",
        "market_analysis": "Market shows steady growth with low vacancy rates"
    }


@pytest.fixture
def grok_error_response():
    """Error response from Grok LLM."""
    return {
        "error": "Model timeout",
        "code": "MODEL_TIMEOUT"
    }


@pytest.fixture
def sendgrid_success_response():
    """Successful SendGrid response."""
    return MockSendGridResponse(202, b"OK")


@pytest.fixture
def sendgrid_error_response():
    """Error response from SendGrid."""
    return MockSendGridResponse(500, b"Internal Server Error")