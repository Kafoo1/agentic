"""Integration tests for portfolio API endpoints."""

import json
from unittest.mock import patch
import pytest
from sqlmodel import Session

from app.models.portfolio import Portfolio, Property, OptimizationRun, Recommendation


class TestPortfolioAPI:
    """Test cases for portfolio API endpoints."""

    @pytest.fixture
    def auth_headers(self):
        """Create authentication headers for testing."""
        return {"Authorization": "Bearer test-token"}

    @pytest.fixture
    def sample_portfolio_data(self):
        """Sample portfolio data for testing."""
        return {
            "name": "Test Portfolio",
            "description": "Test portfolio for API testing",
            "target_uplift": 5.0,
            "current_occupancy": 95.0,
            "properties": [
                {
                    "address": "123 Main St, Anytown, ST 12345",
                    "bedrooms": 2,
                    "bathrooms": 1.0,
                    "square_feet": 1000,
                    "property_type": "apartment",
                    "current_rent": 2000
                }
            ]
        }

    @pytest.mark.asyncio
    async def test_create_portfolio_success(self, client, auth_headers, sample_portfolio_data):
        """Test successful portfolio creation."""
        response = await client.post(
            "/api/v1/portfolio/portfolios",
            json=sample_portfolio_data,
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Test Portfolio"
        assert data["target_uplift"] == 5.0
        assert data["property_count"] == 1
        assert "id" in data
        assert "created_at" in data

    @pytest.mark.asyncio
    async def test_create_portfolio_invalid_data(self, client, auth_headers):
        """Test portfolio creation with invalid data."""
        invalid_data = {
            "name": "",  # Invalid: empty name
            "target_uplift": -5.0  # Invalid: negative uplift
        }

        response = await client.post(
            "/api/v1/portfolio/portfolios",
            json=invalid_data,
            headers=auth_headers
        )

        assert response.status_code == 422  # Validation error

    @pytest.mark.asyncio
    async def test_list_portfolios(self, client, auth_headers, sample_portfolio_data):
        """Test listing user portfolios."""
        # Create a portfolio first
        await client.post(
            "/api/v1/portfolio/portfolios",
            json=sample_portfolio_data,
            headers=auth_headers
        )

        # List portfolios
        response = await client.get(
            "/api/v1/portfolio/portfolios",
            headers=auth_headers
        )

        assert response.status_code == 200
        portfolios = response.json()
        assert isinstance(portfolios, list)
        assert len(portfolios) >= 1

        # Check portfolio data
        portfolio = portfolios[0]
        assert portfolio["name"] == "Test Portfolio"
        assert "id" in portfolio
        assert "property_count" in portfolio

    @pytest.mark.asyncio
    async def test_get_portfolio_success(self, client, auth_headers, sample_portfolio_data):
        """Test getting a specific portfolio."""
        # Create a portfolio first
        create_response = await client.post(
            "/api/v1/portfolio/portfolios",
            json=sample_portfolio_data,
            headers=auth_headers
        )
        portfolio_id = create_response.json()["id"]

        # Get the portfolio
        response = await client.get(
            f"/api/v1/portfolio/portfolios/{portfolio_id}",
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == portfolio_id
        assert data["name"] == "Test Portfolio"
        assert data["target_uplift"] == 5.0

    @pytest.mark.asyncio
    async def test_get_portfolio_not_found(self, client, auth_headers):
        """Test getting a non-existent portfolio."""
        response = await client.get(
            "/api/v1/portfolio/portfolios/999",
            headers=auth_headers
        )

        assert response.status_code == 404
        assert "Portfolio not found" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_add_property_to_portfolio(self, client, auth_headers, sample_portfolio_data):
        """Test adding a property to an existing portfolio."""
        # Create a portfolio first
        create_response = await client.post(
            "/api/v1/portfolio/portfolios",
            json=sample_portfolio_data,
            headers=auth_headers
        )
        portfolio_id = create_response.json()["id"]

        # Add a property
        property_data = {
            "address": "789 Oak St, Newtown, ST 11111",
            "bedrooms": 3,
            "bathrooms": 2.0,
            "square_feet": 1500,
            "property_type": "house",
            "current_rent": 2500
        }

        response = await client.post(
            f"/api/v1/portfolio/portfolios/{portfolio_id}/properties",
            json=property_data,
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()
        assert data["address"] == "789 Oak St, Newtown, ST 11111"
        assert data["bedrooms"] == 3
        assert data["current_rent"] == 2500

    @pytest.mark.asyncio
    async def test_list_properties(self, client, auth_headers, sample_portfolio_data):
        """Test listing properties in a portfolio."""
        # Create a portfolio first
        create_response = await client.post(
            "/api/v1/portfolio/portfolios",
            json=sample_portfolio_data,
            headers=auth_headers
        )
        portfolio_id = create_response.json()["id"]

        # List properties
        response = await client.get(
            f"/api/v1/portfolio/portfolios/{portfolio_id}/properties",
            headers=auth_headers
        )

        assert response.status_code == 200
        properties = response.json()
        assert isinstance(properties, list)
        assert len(properties) == 1

        # Check property data
        property_data = properties[0]
        assert "123 Main St" in property_data["address"]
        assert property_data["bedrooms"] == 2
        assert property_data["current_rent"] == 2000

    @pytest.mark.asyncio
    async def test_run_optimization_success(
        self,
        client,
        auth_headers,
        sample_portfolio_data,
        mock_rentcast_response,
        mock_grok_response
    ):
        """Test successful optimization run."""
        # Create a portfolio first
        create_response = await client.post(
            "/api/v1/portfolio/portfolios",
            json=sample_portfolio_data,
            headers=auth_headers
        )
        portfolio_id = create_response.json()["id"]

        # Mock the optimization agent
        with patch('app.api.v1.portfolio.optimizer_agent') as mock_agent:
            mock_agent.run_optimization.return_value = {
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
            }

            # Run optimization
            response = await client.post(
                "/api/v1/portfolio/run-optimization",
                json={"portfolio_id": portfolio_id},
                headers=auth_headers
            )

            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "completed"
            assert "run_id" in data
            assert "Optimization completed" in data["message"]

    @pytest.mark.asyncio
    async def test_run_optimization_portfolio_not_found(self, client, auth_headers):
        """Test optimization run with non-existent portfolio."""
        response = await client.post(
            "/api/v1/portfolio/run-optimization",
            json={"portfolio_id": 999},
            headers=auth_headers
        )

        assert response.status_code == 404
        assert "Portfolio not found" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_run_optimization_no_properties(self, client, auth_headers):
        """Test optimization run with portfolio having no properties."""
        # Create portfolio without properties
        portfolio_data = {
            "name": "Empty Portfolio",
            "description": "Portfolio without properties",
            "target_uplift": 5.0,
            "current_occupancy": 95.0,
            "properties": []
        }

        create_response = await client.post(
            "/api/v1/portfolio/portfolios",
            json=portfolio_data,
            headers=auth_headers
        )
        portfolio_id = create_response.json()["id"]

        # Try to run optimization
        response = await client.post(
            "/api/v1/portfolio/run-optimization",
            json={"portfolio_id": portfolio_id},
            headers=auth_headers
        )

        assert response.status_code == 400
        assert "Portfolio must contain at least one property" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_get_optimization_recommendations(
        self,
        client,
        auth_headers,
        sample_portfolio_data
    ):
        """Test getting optimization recommendations."""
        # Create a portfolio first
        create_response = await client.post(
            "/api/v1/portfolio/portfolios",
            json=sample_portfolio_data,
            headers=auth_headers
        )
        portfolio_id = create_response.json()["id"]

        # Get recommendations (should return empty if no optimization run)
        response = await client.get(
            f"/api/v1/portfolio/portfolios/{portfolio_id}/recommendations",
            headers=auth_headers
        )

        assert response.status_code == 404
        assert "No completed optimization runs found" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_csv_upload_success(
        self,
        client,
        auth_headers
    ):
        """Test successful CSV portfolio upload."""
        csv_content = """address,bedrooms,bathrooms,square_feet,property_type,current_rent
123 Main St,2,1.0,1000,apartment,2000
456 Oak Ave,3,2.0,1500,house,3000
789 Pine St,1,1.0,800,condo,1500"""

        response = await client.post(
            "/api/v1/portfolio/onboard/portfolio",
            files={"file": ("test.csv", csv_content, "text/csv")},
            data={"portfolio_name": "CSV Import Test"},
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "CSV Import Test"
        assert data["property_count"] == 3

    @pytest.mark.asyncio
    async def test_csv_upload_invalid_file(self, client, auth_headers):
        """Test CSV upload with invalid file type."""
        response = await client.post(
            "/api/v1/portfolio/onboard/portfolio",
            files={"file": ("test.txt", "not csv content", "text/plain")},
            data={"portfolio_name": "Invalid File Test"},
            headers=auth_headers
        )

        assert response.status_code == 400
        assert "File must be a CSV file" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_csv_upload_invalid_data(self, client, auth_headers):
        """Test CSV upload with invalid data."""
        csv_content = """address,bedrooms,bathrooms,square_feet,property_type,current_rent
123 Main St,invalid,1.0,1000,apartment,2000"""

        response = await client.post(
            "/api/v1/portfolio/onboard/portfolio",
            files={"file": ("test.csv", csv_content, "text/csv")},
            data={"portfolio_name": "Invalid Data Test"},
            headers=auth_headers
        )

        assert response.status_code == 400
        assert "Invalid data in row" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_rate_limiting(self, client, auth_headers):
        """Test rate limiting on portfolio endpoints."""
        # Make multiple requests quickly
        responses = []
        for _ in range(15):
            response = await client.get(
                "/api/v1/portfolio/portfolios",
                headers=auth_headers
            )
            responses.append(response.status_code)

        # Should have some rate limited requests (429 status code)
        assert 429 in responses

    @pytest.mark.asyncio
    async def test_unauthorized_access(self, client):
        """Test unauthorized access to portfolio endpoints."""
        response = await client.get("/api/v1/portfolio/portfolios")
        assert response.status_code == 401