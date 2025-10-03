"""Integration tests for reporting API endpoints."""

import json
from unittest.mock import patch
import pytest
from sqlmodel import Session

from app.models.portfolio import Portfolio, Property, OptimizationRun, Recommendation


class TestReportingAPI:
    """Test cases for reporting API endpoints."""

    @pytest.fixture
    def auth_headers(self):
        """Create authentication headers for testing."""
        return {"Authorization": "Bearer test-token"}

    @pytest.fixture
    def sample_portfolio_in_db(self, db_session):
        """Create a sample portfolio in the test database."""
        portfolio = Portfolio(
            id=1,
            name="Test Portfolio",
            description="Test portfolio for API testing",
            user_id=1,
            target_uplift=5.0,
            current_occupancy=95.0
        )
        db_session.add(portfolio)
        db_session.commit()
        db_session.refresh(portfolio)
        return portfolio

    @pytest.fixture
    def sample_properties_in_db(self, db_session, sample_portfolio_in_db):
        """Create sample properties in the test database."""
        properties = [
            Property(
                id=1,
                address="123 Main St, Anytown, ST 12345",
                bedrooms=2,
                bathrooms=1.0,
                square_feet=1000,
                property_type="apartment",
                current_rent=2000,
                portfolio_id=sample_portfolio_in_db.id
            ),
            Property(
                id=2,
                address="456 Oak Ave, Somewhere, ST 67890",
                bedrooms=3,
                bathrooms=2.0,
                square_feet=1500,
                property_type="house",
                current_rent=3000,
                portfolio_id=sample_portfolio_in_db.id
            )
        ]

        for prop in properties:
            db_session.add(prop)
        db_session.commit()

        # Refresh and return
        for prop in properties:
            db_session.refresh(prop)
        return properties

    @pytest.fixture
    def sample_optimization_run_in_db(self, db_session, sample_portfolio_in_db):
        """Create a sample optimization run in the test database."""
        from datetime import datetime, UTC
        opt_run = OptimizationRun(
            id=1,
            portfolio_id=sample_portfolio_in_db.id,
            status="completed",
            started_at=datetime.now(UTC),
            completed_at=datetime.now(UTC),
            results={"status": "success"}
        )
        db_session.add(opt_run)
        db_session.commit()
        db_session.refresh(opt_run)
        return opt_run

    @pytest.fixture
    def sample_recommendations_in_db(self, db_session, sample_properties_in_db, sample_optimization_run_in_db):
        """Create sample recommendations in the test database."""
        recommendations = [
            Recommendation(
                id=1,
                optimization_run_id=sample_optimization_run_in_db.id,
                property_id=sample_properties_in_db[0].id,
                current_rent=2000,
                recommended_rent=2200,
                uplift_percentage=10.0,
                risk_level="low",
                implementation_timeline="1-2 months",
                market_data={"average_rent": 2100},
                roi_projection={"roi": 15.5}
            ),
            Recommendation(
                id=2,
                optimization_run_id=sample_optimization_run_in_db.id,
                property_id=sample_properties_in_db[1].id,
                current_rent=3000,
                recommended_rent=3200,
                uplift_percentage=6.7,
                risk_level="medium",
                implementation_timeline="2-3 months",
                market_data={"average_rent": 3100},
                roi_projection={"roi": 8.2}
            )
        ]

        for rec in recommendations:
            db_session.add(rec)
        db_session.commit()

        return recommendations

    @pytest.mark.asyncio
    async def test_generate_report_success(
        self,
        client,
        auth_headers,
        sample_portfolio_in_db,
        sample_properties_in_db,
        sample_recommendations_in_db,
        sample_optimization_run_in_db
    ):
        """Test successful report generation."""
        request_data = {
            "portfolio_id": sample_portfolio_in_db.id,
            "format": "pdf",
            "include_charts": True
        }

        with patch('app.services.reporting.ReportingService.generate_portfolio_report') as mock_generate:
            mock_generate.return_value = b"%PDF-test-content"

            response = await client.post(
                "/api/v1/reports/generate-report",
                json=request_data,
                headers=auth_headers
            )

            assert response.status_code == 200
            data = response.json()
            assert "report_id" in data
            assert data["portfolio_id"] == sample_portfolio_in_db.id
            assert data["format"] == "pdf"
            assert data["size_bytes"] > 0

    @pytest.mark.asyncio
    async def test_generate_report_portfolio_not_found(self, client, auth_headers):
        """Test report generation with non-existent portfolio."""
        request_data = {
            "portfolio_id": 999,
            "format": "pdf"
        }

        response = await client.post(
            "/api/v1/reports/generate-report",
            json=request_data,
            headers=auth_headers
        )

        assert response.status_code == 404
        assert "Portfolio not found" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_generate_report_no_properties(self, client, auth_headers, sample_portfolio_in_db):
        """Test report generation with portfolio having no properties."""
        request_data = {
            "portfolio_id": sample_portfolio_in_db.id,
            "format": "pdf"
        }

        response = await client.post(
            "/api/v1/reports/generate-report",
            json=request_data,
            headers=auth_headers
        )

        assert response.status_code == 400
        assert "Portfolio must contain at least one property" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_generate_report_no_optimization_run(
        self,
        client,
        auth_headers,
        sample_portfolio_in_db,
        sample_properties_in_db
    ):
        """Test report generation with no completed optimization runs."""
        request_data = {
            "portfolio_id": sample_portfolio_in_db.id,
            "format": "pdf"
        }

        response = await client.post(
            "/api/v1/reports/generate-report",
            json=request_data,
            headers=auth_headers
        )

        assert response.status_code == 404
        assert "No completed optimization runs found" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_email_report_success(
        self,
        client,
        auth_headers,
        sample_portfolio_in_db,
        sample_properties_in_db,
        sample_recommendations_in_db,
        sample_optimization_run_in_db
    ):
        """Test successful report email."""
        request_data = {
            "portfolio_id": sample_portfolio_in_db.id,
            "recipient_email": "test@example.com",
            "format": "pdf",
            "custom_message": "Please review the attached report."
        }

        with patch('app.services.reporting.ReportingService.generate_portfolio_report') as mock_generate, \
             patch('app.services.reporting.ReportingService.send_report_email') as mock_email:

            mock_generate.return_value = b"%PDF-test-content"
            mock_email.return_value = True

            response = await client.post(
                "/api/v1/reports/email-report",
                json=request_data,
                headers=auth_headers
            )

            assert response.status_code == 200
            data = response.json()
            assert "email_id" in data
            assert data["recipient_email"] == "test@example.com"
            assert data["portfolio_id"] == sample_portfolio_in_db.id
            assert data["status"] == "queued"

    @pytest.mark.asyncio
    async def test_email_report_invalid_email(self, client, auth_headers):
        """Test report email with invalid email format."""
        request_data = {
            "portfolio_id": 1,
            "recipient_email": "invalid-email",
            "format": "pdf"
        }

        response = await client.post(
            "/api/v1/reports/email-report",
            json=request_data,
            headers=auth_headers
        )

        assert response.status_code == 422  # Validation error

    @pytest.mark.asyncio
    async def test_get_report_preview_pdf(
        self,
        client,
        auth_headers,
        sample_portfolio_in_db,
        sample_properties_in_db,
        sample_recommendations_in_db,
        sample_optimization_run_in_db
    ):
        """Test report preview in PDF format."""
        with patch('app.services.reporting.ReportingService.generate_portfolio_report') as mock_generate:
            mock_generate.return_value = b"%PDF-test-content"

            response = await client.get(
                f"/api/v1/reports/portfolios/{sample_portfolio_in_db.id}/report-preview?format=pdf",
                headers=auth_headers
            )

            assert response.status_code == 200
            assert response.headers["content-type"] == "application/pdf"
            assert response.headers["content-disposition"].startswith("inline")

    @pytest.mark.asyncio
    async def test_get_report_preview_html(
        self,
        client,
        auth_headers,
        sample_portfolio_in_db,
        sample_properties_in_db,
        sample_recommendations_in_db,
        sample_optimization_run_in_db
    ):
        """Test report preview in HTML format."""
        with patch('app.services.reporting.ReportingService.generate_portfolio_report') as mock_generate:
            html_content = "<html><body><h1>Test Report</h1></body></html>"
            mock_generate.return_value = html_content.encode('utf-8')

            response = await client.get(
                f"/api/v1/reports/portfolios/{sample_portfolio_in_db.id}/report-preview?format=html",
                headers=auth_headers
            )

            assert response.status_code == 200
            assert response.headers["content-type"] == "text/html"
            assert "Test Report" in response.text

    @pytest.mark.asyncio
    async def test_list_report_templates(self, client, auth_headers):
        """Test listing available report templates."""
        response = await client.get(
            "/api/v1/reports/report-templates",
            headers=auth_headers
        )

        assert response.status_code == 200
        templates = response.json()
        assert isinstance(templates, list)
        assert len(templates) > 0

        # Check template structure
        template = templates[0]
        assert "id" in template
        assert "name" in template
        assert "description" in template
        assert "formats" in template

    @pytest.mark.asyncio
    async def test_rate_limiting(self, client, auth_headers):
        """Test rate limiting on report endpoints."""
        request_data = {
            "portfolio_id": 1,
            "format": "pdf"
        }

        # Make multiple requests quickly
        responses = []
        for _ in range(10):
            response = await client.post(
                "/api/v1/reports/generate-report",
                json=request_data,
                headers=auth_headers
            )
            responses.append(response.status_code)

        # Should have some rate limited requests (429 status code)
        assert 429 in responses

    @pytest.mark.asyncio
    async def test_unauthorized_access(self, client):
        """Test unauthorized access to report endpoints."""
        response = await client.get("/api/v1/reports/report-templates")
        assert response.status_code == 401