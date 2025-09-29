"""Unit tests for the reporting service."""

import io
from unittest.mock import Mock, patch, AsyncMock
import pytest
from sqlmodel import Session

from app.services.reporting import ReportingService
from app.models.portfolio import Portfolio, Property, OptimizationRun, Recommendation


class TestReportingService:
    """Test cases for ReportingService."""

    @pytest.fixture
    def reporting_service(self):
        """Create a ReportingService instance for testing."""
        return ReportingService()

    @pytest.fixture
    def sample_portfolio(self):
        """Create a sample portfolio for testing."""
        return Portfolio(
            id=1,
            name="Test Portfolio",
            description="Test portfolio for reporting",
            user_id=1,
            target_uplift=5.0,
            current_occupancy=95.0
        )

    @pytest.fixture
    def sample_properties(self):
        """Create sample properties for testing."""
        return [
            Property(
                id=1,
                address="123 Main St, Anytown, ST 12345",
                bedrooms=2,
                bathrooms=1.0,
                square_feet=1000,
                property_type="apartment",
                current_rent=2000,
                portfolio_id=1
            ),
            Property(
                id=2,
                address="456 Oak Ave, Somewhere, ST 67890",
                bedrooms=3,
                bathrooms=2.0,
                square_feet=1500,
                property_type="house",
                current_rent=3000,
                portfolio_id=1
            )
        ]

    @pytest.fixture
    def sample_recommendations(self):
        """Create sample recommendations for testing."""
        return [
            Recommendation(
                id=1,
                optimization_run_id=1,
                property_id=1,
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
                optimization_run_id=1,
                property_id=2,
                current_rent=3000,
                recommended_rent=3200,
                uplift_percentage=6.7,
                risk_level="medium",
                implementation_timeline="2-3 months",
                market_data={"average_rent": 3100},
                roi_projection={"roi": 8.2}
            )
        ]

    @pytest.fixture
    def sample_optimization_run(self):
        """Create a sample optimization run for testing."""
        from datetime import datetime, UTC
        return OptimizationRun(
            id=1,
            portfolio_id=1,
            status="completed",
            started_at=datetime.now(UTC),
            completed_at=datetime.now(UTC),
            results={"status": "success"}
        )

    @pytest.mark.asyncio
    async def test_generate_portfolio_report_pdf(
        self,
        reporting_service,
        sample_portfolio,
        sample_properties,
        sample_recommendations,
        sample_optimization_run
    ):
        """Test PDF report generation."""
        report_bytes = await reporting_service.generate_portfolio_report(
            portfolio=sample_portfolio,
            properties=sample_properties,
            recommendations=sample_recommendations,
            optimization_run=sample_optimization_run,
            format="pdf"
        )

        assert isinstance(report_bytes, bytes)
        assert len(report_bytes) > 0
        # PDF files start with %PDF
        assert report_bytes[:4] == b"%PDF"

    @pytest.mark.asyncio
    async def test_generate_portfolio_report_html(
        self,
        reporting_service,
        sample_portfolio,
        sample_properties,
        sample_recommendations,
        sample_optimization_run
    ):
        """Test HTML report generation."""
        report_bytes = await reporting_service.generate_portfolio_report(
            portfolio=sample_portfolio,
            properties=sample_properties,
            recommendations=sample_recommendations,
            optimization_run=sample_optimization_run,
            format="html"
        )

        assert isinstance(report_bytes, bytes)
        html_content = report_bytes.decode('utf-8')
        assert "Rent Optimization Report" in html_content
        assert "Test Portfolio" in html_content
        assert "123 Main St" in html_content

    @pytest.mark.asyncio
    async def test_generate_portfolio_report_invalid_format(
        self,
        reporting_service,
        sample_portfolio,
        sample_properties,
        sample_recommendations,
        sample_optimization_run
    ):
        """Test report generation with invalid format."""
        with pytest.raises(ValueError, match="Unsupported format"):
            await reporting_service.generate_portfolio_report(
                portfolio=sample_portfolio,
                properties=sample_properties,
                recommendations=sample_recommendations,
                optimization_run=sample_optimization_run,
                format="invalid"
            )

    @pytest.mark.asyncio
    async def test_prepare_report_data(
        self,
        reporting_service,
        sample_portfolio,
        sample_properties,
        sample_recommendations,
        sample_optimization_run
    ):
        """Test report data preparation."""
        report_data = await reporting_service._prepare_report_data(
            sample_portfolio,
            sample_properties,
            sample_recommendations,
            sample_optimization_run
        )

        assert "portfolio" in report_data
        assert "summary" in report_data
        assert "properties" in report_data
        assert "analytics" in report_data

        # Check portfolio data
        assert report_data["portfolio"]["name"] == "Test Portfolio"
        assert report_data["portfolio"]["id"] == 1

        # Check summary calculations
        summary = report_data["summary"]
        assert summary["property_count"] == 2
        assert summary["total_current_monthly"] == 5000  # 2000 + 3000
        assert summary["total_recommended_monthly"] == 5400  # 2200 + 3200
        assert summary["total_annual_increase"] == 4800  # (5400 - 5000) * 12

        # Check properties data
        assert len(report_data["properties"]) == 2
        assert report_data["properties"][0]["address"] == "123 Main St, Anytown, ST 12345"
        assert report_data["properties"][0]["current_rent"] == 2000
        assert report_data["properties"][0]["recommended_rent"] == 2200

    @pytest.mark.asyncio
    async def test_generate_charts_data(
        self,
        reporting_service,
        sample_properties,
        sample_recommendations
    ):
        """Test chart data generation."""
        charts_data = await reporting_service._generate_charts_data(
            sample_properties,
            sample_recommendations
        )

        assert "rent_comparison" in charts_data
        assert "risk_distribution" in charts_data

        # Check that chart data is bytes (PNG images)
        assert isinstance(charts_data["rent_comparison"], bytes)
        assert isinstance(charts_data["risk_distribution"], bytes)
        assert len(charts_data["rent_comparison"]) > 0
        assert len(charts_data["risk_distribution"]) > 0

    @pytest.mark.asyncio
    async def test_send_report_email_success(
        self,
        reporting_service,
        sample_portfolio
    ):
        """Test successful email sending."""
        report_bytes = b"test report content"
        recipient_email = "test@example.com"

        with patch('sendgrid.SendGridAPIClient') as mock_sg:
            mock_response = Mock()
            mock_response.status_code = 202
            mock_sg.return_value.client.mail.send.post.return_value = mock_response

            result = await reporting_service.send_report_email(
                report_bytes=report_bytes,
                report_format="pdf",
                recipient_email=recipient_email,
                portfolio_name=sample_portfolio.name
            )

            assert result is True
            mock_sg.return_value.client.mail.send.post.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_report_email_failure(
        self,
        reporting_service,
        sample_portfolio
    ):
        """Test email sending failure."""
        report_bytes = b"test report content"
        recipient_email = "test@example.com"

        with patch('sendgrid.SendGridAPIClient') as mock_sg:
            mock_response = Mock()
            mock_response.status_code = 500
            mock_response.body = b"Internal Server Error"
            mock_sg.return_value.client.mail.send.post.return_value = mock_response

            result = await reporting_service.send_report_email(
                report_bytes=report_bytes,
                report_format="pdf",
                recipient_email=recipient_email,
                portfolio_name=sample_portfolio.name
            )

            assert result is False

    @pytest.mark.asyncio
    async def test_send_report_email_exception(
        self,
        reporting_service,
        sample_portfolio
    ):
        """Test email sending with exception."""
        report_bytes = b"test report content"
        recipient_email = "test@example.com"

        with patch('sendgrid.SendGridAPIClient') as mock_sg:
            mock_sg.return_value.client.mail.send.post.side_effect = Exception("API Error")

            result = await reporting_service.send_report_email(
                report_bytes=report_bytes,
                report_format="pdf",
                recipient_email=recipient_email,
                portfolio_name=sample_portfolio.name
            )

            assert result is False

    def test_calculate_bedroom_distribution(self, reporting_service, sample_properties):
        """Test bedroom distribution calculation."""
        distribution = reporting_service._calculate_bedroom_distribution(sample_properties)

        assert distribution["2BR"] == 1
        assert distribution["3BR"] == 1

    def test_calculate_rent_ranges(self, reporting_service):
        """Test rent range calculation."""
        rents = [800, 1200, 1800, 2200, 2800, 3500]
        ranges = reporting_service._calculate_rent_ranges(rents)

        assert ranges["$0-$1000"] == 1
        assert ranges["$1000-$1500"] == 1
        assert ranges["$1500-$2000"] == 1
        assert ranges["$2000-$2500"] == 1
        assert ranges["$2500-$3000"] == 1
        assert ranges["$3000+"] == 1

    def test_calculate_rent_ranges_empty(self, reporting_service):
        """Test rent range calculation with empty list."""
        ranges = reporting_service._calculate_rent_ranges([])
        assert ranges == {}