"""Reporting service for generating rent optimization reports.

This module provides comprehensive reporting capabilities including:
- PDF report generation with charts and visualizations
- Email delivery via SendGrid
- Custom report templates with branding
- Portfolio performance analytics
"""

import io
import json
from datetime import datetime, UTC
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Any
from jinja2 import Environment, FileSystemLoader, Template
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import seaborn as sns
import pandas as pd
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.colors import colors, HexColor
from reportlab.graphics.shapes import Drawing
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.linecharts import HorizontalLineChart
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

from app.core.config import settings
from app.core.logging import logger
from app.models.portfolio import Portfolio, Property, OptimizationRun, Recommendation


class ReportingService:
    """Service for generating and delivering rent optimization reports."""

    def __init__(self):
        """Initialize the reporting service."""
        self.template_dir = Path(__file__).parent.parent / "templates" / "reports"
        self.template_dir.mkdir(parents=True, exist_ok=True)
        self._setup_styles()
        logger.info("reporting_service_initialized")

    def _setup_styles(self):
        """Set up report styles and color scheme."""
        # Custom color palette for reports
        self.colors = {
            'primary': HexColor('#2563eb'),      # Blue
            'secondary': HexColor('#64748b'),    # Slate
            'success': HexColor('#059669'),      # Green
            'warning': HexColor('#d97706'),      # Orange
            'danger': HexColor('#dc2626'),       # Red
            'background': HexColor('#f8fafc'),   # Light gray
            'text': HexColor('#1e293b'),         # Dark slate
            'text_light': HexColor('#64748b'),   # Light slate
        }

        # Set up matplotlib style
        plt.style.use('default')
        sns.set_palette("husl")

    async def generate_portfolio_report(
        self,
        portfolio: Portfolio,
        properties: List[Property],
        recommendations: List[Recommendation],
        optimization_run: OptimizationRun,
        format: str = "pdf"
    ) -> bytes:
        """Generate a comprehensive portfolio optimization report.

        Args:
            portfolio: Portfolio information
            properties: List of properties in portfolio
            recommendations: Optimization recommendations
            optimization_run: The optimization run data
            format: Report format ('pdf' or 'html')

        Returns:
            bytes: Generated report as bytes
        """
        try:
            logger.info(
                "generating_portfolio_report",
                portfolio_id=portfolio.id,
                property_count=len(properties),
                recommendation_count=len(recommendations),
                format=format
            )

            # Prepare report data
            report_data = await self._prepare_report_data(
                portfolio, properties, recommendations, optimization_run
            )

            if format.lower() == "pdf":
                return await self._generate_pdf_report(report_data)
            elif format.lower() == "html":
                return await self._generate_html_report(report_data)
            else:
                raise ValueError(f"Unsupported format: {format}")

        except Exception as e:
            logger.error("report_generation_failed", error=str(e))
            raise

    async def _prepare_report_data(
        self,
        portfolio: Portfolio,
        properties: List[Property],
        recommendations: List[Recommendation],
        optimization_run: OptimizationRun
    ) -> Dict[str, Any]:
        """Prepare data for report generation.

        Args:
            portfolio: Portfolio information
            properties: List of properties
            recommendations: Optimization recommendations
            optimization_run: Optimization run data

        Returns:
            Dict containing prepared report data
        """
        # Calculate summary statistics
        current_rents = [r.current_rent for r in recommendations]
        recommended_rents = [r.recommended_rent for r in recommendations]
        uplift_percentages = [r.uplift_percentage for r in recommendations]

        total_current_annual = sum(r * 12 for r in current_rents)
        total_recommended_annual = sum(r * 12 for r in recommended_rents)
        total_annual_increase = total_recommended_annual - total_current_annual

        # Risk distribution
        risk_counts = {"low": 0, "medium": 0, "high": 0}
        for rec in recommendations:
            risk_counts[rec.risk_level] += 1

        # Property type distribution
        property_types = {}
        for prop in properties:
            prop_type = prop.property_type or "apartment"
            property_types[prop_type] = property_types.get(prop_type, 0) + 1

        return {
            "portfolio": {
                "id": portfolio.id,
                "name": portfolio.name,
                "description": portfolio.description,
                "target_uplift": portfolio.target_uplift,
                "current_occupancy": portfolio.current_occupancy,
                "created_at": portfolio.created_at.isoformat(),
            },
            "summary": {
                "property_count": len(properties),
                "total_current_monthly": sum(current_rents),
                "total_recommended_monthly": sum(recommended_rents),
                "total_current_annual": total_current_annual,
                "total_recommended_annual": total_recommended_annual,
                "total_annual_increase": total_annual_increase,
                "average_uplift": sum(uplift_percentages) / len(uplift_percentages) if uplift_percentages else 0,
                "optimization_date": optimization_run.completed_at.isoformat() if optimization_run.completed_at else datetime.now(UTC).isoformat(),
            },
            "properties": [
                {
                    "id": prop.id,
                    "address": prop.address,
                    "bedrooms": prop.bedrooms,
                    "bathrooms": prop.bathrooms,
                    "square_feet": prop.square_feet,
                    "property_type": prop.property_type,
                    "current_rent": next((r.current_rent for r in recommendations if r.property_id == prop.id), 0),
                    "recommended_rent": next((r.recommended_rent for r in recommendations if r.property_id == prop.id), 0),
                    "uplift_percentage": next((r.uplift_percentage for r in recommendations if r.property_id == prop.id), 0),
                    "risk_level": next((r.risk_level for r in recommendations if r.property_id == prop.id), "medium"),
                }
                for prop in properties
            ],
            "analytics": {
                "risk_distribution": risk_counts,
                "property_type_distribution": property_types,
                "bedroom_distribution": self._calculate_bedroom_distribution(properties),
                "monthly_rent_ranges": self._calculate_rent_ranges(recommended_rents),
            },
            "charts": await self._generate_charts_data(properties, recommendations),
        }

    def _calculate_bedroom_distribution(self, properties: List[Property]) -> Dict[str, int]:
        """Calculate bedroom distribution for properties."""
        distribution = {}
        for prop in properties:
            bedrooms = str(prop.bedrooms) + "BR"
            distribution[bedrooms] = distribution.get(bedrooms, 0) + 1
        return distribution

    def _calculate_rent_ranges(self, rents: List[float]) -> Dict[str, int]:
        """Calculate rent range distribution."""
        if not rents:
            return {}

        ranges = {
            "$0-$1000": 0,
            "$1000-$1500": 0,
            "$1500-$2000": 0,
            "$2000-$2500": 0,
            "$2500-$3000": 0,
            "$3000+": 0,
        }

        for rent in rents:
            if rent < 1000:
                ranges["$0-$1000"] += 1
            elif rent < 1500:
                ranges["$1000-$1500"] += 1
            elif rent < 2000:
                ranges["$1500-$2000"] += 1
            elif rent < 2500:
                ranges["$2000-$2500"] += 1
            elif rent < 3000:
                ranges["$2500-$3000"] += 1
            else:
                ranges["$3000+"] += 1

        return ranges

    async def _generate_charts_data(
        self,
        properties: List[Property],
        recommendations: List[Recommendation]
    ) -> Dict[str, Any]:
        """Generate chart data for visualizations."""
        try:
            # Create rent comparison chart
            current_rents = []
            recommended_rents = []
            addresses = []

            for prop in properties:
                rec = next((r for r in recommendations if r.property_id == prop.id), None)
                if rec:
                    current_rents.append(rec.current_rent)
                    recommended_rents.append(rec.recommended_rent)
                    addresses.append(prop.address.split(',')[0][:15] + '...' if len(prop.address) > 15 else prop.address.split(',')[0])

            # Create DataFrame for easier plotting
            df = pd.DataFrame({
                'Property': addresses,
                'Current Rent': current_rents,
                'Recommended Rent': recommended_rents
            })

            # Generate rent uplift chart
            plt.figure(figsize=(10, 6))
            x_pos = range(len(addresses))
            plt.bar([x - 0.2 for x in x_pos], current_rents, width=0.4, label='Current Rent', alpha=0.8)
            plt.bar([x + 0.2 for x in x_pos], recommended_rents, width=0.4, label='Recommended Rent', alpha=0.8)
            plt.xlabel('Properties')
            plt.ylabel('Monthly Rent ($)')
            plt.title('Rent Comparison by Property')
            plt.xticks(x_pos, addresses, rotation=45, ha='right')
            plt.legend()
            plt.tight_layout()

            # Save chart to bytes
            rent_chart_buffer = io.BytesIO()
            plt.savefig(rent_chart_buffer, format='PNG', dpi=300, bbox_inches='tight')
            rent_chart_buffer.seek(0)
            rent_chart_bytes = rent_chart_buffer.getvalue()
            plt.close()

            # Generate risk distribution chart
            risk_data = [r.risk_level for r in recommendations]
            risk_counts = pd.Series(risk_data).value_counts()

            plt.figure(figsize=(8, 6))
            colors = ['#059669', '#d97706', '#dc2626']  # Green, Orange, Red
            plt.pie(risk_counts.values, labels=risk_counts.index, autopct='%1.1f%%', colors=colors)
            plt.title('Risk Distribution')

            risk_chart_buffer = io.BytesIO()
            plt.savefig(risk_chart_buffer, format='PNG', dpi=300, bbox_inches='tight')
            risk_chart_buffer.seek(0)
            risk_chart_bytes = risk_chart_buffer.getvalue()
            plt.close()

            return {
                "rent_comparison": rent_chart_bytes,
                "risk_distribution": risk_chart_bytes,
            }

        except Exception as e:
            logger.error("chart_generation_failed", error=str(e))
            return {}

    async def _generate_pdf_report(self, report_data: Dict[str, Any]) -> bytes:
        """Generate PDF report with charts and data."""
        buffer = io.BytesIO()
        try:
            doc = SimpleDocTemplate(buffer, pagesize=A4)
            styles = getSampleStyleSheet()
            story = []

        # Custom styles
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Title'],
            fontSize=24,
            spaceAfter=30,
            textColor=self.colors['primary']
        )

        heading_style = ParagraphStyle(
            'CustomHeading',
            parent=styles['Heading1'],
            fontSize=16,
            spaceAfter=12,
            textColor=self.colors['text']
        )

        # Title
        story.append(Paragraph("Rent Optimization Report", title_style))
        story.append(Spacer(1, 12))

        # Portfolio Information
        story.append(Paragraph("Portfolio Information", heading_style))

        portfolio_info = report_data["portfolio"]
        portfolio_data = [
            ["Portfolio Name:", portfolio_info["name"]],
            ["Description:", portfolio_info["description"] or "N/A"],
            ["Properties:", str(report_data["summary"]["property_count"])],
            ["Target Uplift:", f"{portfolio_info['target_uplift']}%"],
            ["Current Occupancy:", f"{portfolio_info['current_occupancy']}%"],
            ["Report Date:", report_data["summary"]["optimization_date"][:10]],
        ]

        portfolio_table = Table(portfolio_data, colWidths=[2*inch, 3*inch])
        portfolio_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), self.colors['background']),
            ('TEXTCOLOR', (0, 0), (-1, -1), self.colors['text']),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('GRID', (0, 0), (-1, -1), 1, self.colors['secondary']),
        ]))
        story.append(portfolio_table)
        story.append(Spacer(1, 20))

        # Summary Section
        story.append(Paragraph("Optimization Summary", heading_style))

        summary = report_data["summary"]
        summary_data = [
            ["Total Current Annual Rent:", f"${summary['total_current_annual']:,.2f}"],
            ["Total Recommended Annual Rent:", f"${summary['total_recommended_annual']:,.2f}"],
            ["Total Annual Increase:", f"${summary['total_annual_increase']:,.2f}"],
            ["Average Uplift:", f"{summary['average_uplift']:.1f}%".1f"            ["Properties Analyzed:", str(len(report_data["properties"]))],
        ]

        summary_table = Table(summary_data, colWidths=[2.5*inch, 2.5*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), self.colors['success']),
            ('TEXTCOLOR', (0, 0), (-1, -1), 'white'),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('GRID', (0, 0), (-1, -1), 1, 'white'),
        ]))
        story.append(summary_table)
        story.append(Spacer(1, 20))

        # Add charts if available
        charts = report_data.get("charts", {})
        if charts.get("rent_comparison"):
            story.append(Paragraph("Rent Comparison Chart", heading_style))
            rent_img = Image(io.BytesIO(charts["rent_comparison"]))
            rent_img.drawHeight = 3*inch
            rent_img.drawWidth = 5*inch
            story.append(rent_img)
            story.append(Spacer(1, 20))

        if charts.get("risk_distribution"):
            story.append(Paragraph("Risk Distribution", heading_style))
            risk_img = Image(io.BytesIO(charts["risk_distribution"]))
            risk_img.drawHeight = 3*inch
            risk_img.drawWidth = 4*inch
            story.append(risk_img)
            story.append(Spacer(1, 20))

        # Property Details Table
        story.append(Paragraph("Property Details", heading_style))

        property_data = [["Address", "Type", "Current Rent", "Recommended", "Uplift %", "Risk"]]
        for prop in report_data["properties"]:
            property_data.append([
                prop["address"][:25] + "..." if len(prop["address"]) > 25 else prop["address"],
                prop["property_type"],
                f"${prop['current_rent']:.0f}",
                f"${prop['recommended_rent']:.0f}",
                f"{prop['uplift_percentage']:.1f}%",
                prop["risk_level"].upper()
            ])

        property_table = Table(property_data, colWidths=[1.5*inch, 0.8*inch, 1*inch, 1*inch, 0.8*inch, 0.8*inch])
        property_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), self.colors['primary']),
            ('TEXTCOLOR', (0, 0), (-1, 0), 'white'),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 1, self.colors['secondary']),
        ]))
        story.append(property_table)

            # Build PDF
            doc.build(story)

            # Get PDF bytes
            pdf_bytes = buffer.getvalue()

            logger.info("pdf_report_generated", size=len(pdf_bytes))
            return pdf_bytes
        finally:
            # CRITICAL FIX: Ensure buffer is always closed to prevent memory leaks
            buffer.close()

    async def _generate_html_report(self, report_data: Dict[str, Any]) -> bytes:
        """Generate HTML report."""
        # Create Jinja2 template
        template_str = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>Rent Optimization Report - {{ portfolio.name }}</title>
            <style>
                body { font-family: Arial, sans-serif; margin: 40px; }
                .header { color: #2563eb; border-bottom: 2px solid #2563eb; }
                .summary { background: #f0f9ff; padding: 20px; margin: 20px 0; border-radius: 8px; }
                .property-table { width: 100%; border-collapse: collapse; margin: 20px 0; }
                .property-table th, .property-table td { border: 1px solid #ddd; padding: 12px; text-align: left; }
                .property-table th { background-color: #2563eb; color: white; }
                .risk-low { color: #059669; }
                .risk-medium { color: #d97706; }
                .risk-high { color: #dc2626; }
            </style>
        </head>
        <body>
            <h1 class="header">Rent Optimization Report</h1>

            <div class="summary">
                <h2>Portfolio Information</h2>
                <p><strong>Portfolio:</strong> {{ portfolio.name }}</p>
                <p><strong>Description:</strong> {{ portfolio.description or "N/A" }}</p>
                <p><strong>Properties:</strong> {{ summary.property_count }}</p>
                <p><strong>Target Uplift:</strong> {{ portfolio.target_uplift }}%</p>
                <p><strong>Current Occupancy:</strong> {{ portfolio.current_occupancy }}%</p>
            </div>

            <div class="summary">
                <h2>Optimization Summary</h2>
                <p><strong>Total Current Annual Rent:</strong> ${{ "{:,.2f}".format(summary.total_current_annual) }}</p>
                <p><strong>Total Recommended Annual Rent:</strong> ${{ "{:,.2f}".format(summary.total_recommended_annual) }}</p>
                <p><strong>Total Annual Increase:</strong> ${{ "{:,.2f}".format(summary.total_annual_increase) }}</p>
                <p><strong>Average Uplift:</strong> {{ "{:.1f}".format(summary.average_uplift) }}%</p>
            </div>

            <h2>Property Details</h2>
            <table class="property-table">
                <thead>
                    <tr>
                        <th>Address</th>
                        <th>Type</th>
                        <th>Current Rent</th>
                        <th>Recommended</th>
                        <th>Uplift %</th>
                        <th>Risk</th>
                    </tr>
                </thead>
                <tbody>
                    {% for prop in properties %}
                    <tr>
                        <td>{{ prop.address }}</td>
                        <td>{{ prop.property_type }}</td>
                        <td>${{ "{:.0f}".format(prop.current_rent) }}</td>
                        <td>${{ "{:.0f}".format(prop.recommended_rent) }}</td>
                        <td>{{ "{:.1f}".format(prop.uplift_percentage) }}%</td>
                        <td class="risk-{{ prop.risk_level }}">{{ prop.risk_level.upper() }}</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </body>
        </html>
        """

        template = Template(template_str)
        html_content = template.render(**report_data)

        return html_content.encode('utf-8')

    async def send_report_email(
        self,
        report_bytes: bytes,
        report_format: str,
        recipient_email: str,
        portfolio_name: str,
        custom_message: Optional[str] = None
    ) -> bool:
        """Send report via email using SendGrid.

        Args:
            report_bytes: Report content as bytes
            report_format: Format of the report ('pdf' or 'html')
            recipient_email: Email recipient
            portfolio_name: Name of the portfolio
            custom_message: Optional custom message

        Returns:
            bool: True if email sent successfully
        """
        try:
            import sendgrid
            from sendgrid.helpers.mail import Email, Content, Mail, Attachment

            sg = sendgrid.SendGridAPIClient(api_key=settings.SENDGRID_API_KEY)

            from_email = Email(settings.SENDGRID_FROM_EMAIL)
            to_email = Email(recipient_email)
            subject = f"Rent Optimization Report - {portfolio_name}"

            # Create email content
            content = Content(
                "text/html",
                f"""
                <h2>Rent Optimization Report</h2>
                <p>Please find attached the rent optimization report for portfolio: <strong>{portfolio_name}</strong></p>
                {f"<p><strong>Message:</strong> {custom_message}</p>" if custom_message else ""}
                <p>Report generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
                <p>Best regards,<br>Rent Optimization System</p>
                """
            )

            mail = Mail(from_email, to_email, subject, content)

            # Attach report
            attachment = Attachment()
            attachment.file_content = str(report_bytes)
            attachment.file_type = "application/pdf" if report_format == "pdf" else "text/html"
            attachment.file_name = f"rent_optimization_report_{portfolio_name.replace(' ', '_')}.{report_format}"
            attachment.disposition = "attachment"

            mail.add_attachment(attachment)

            # Send email
            response = sg.client.mail.send.post(request_body=mail.get())

            if response.status_code in [200, 202]:
                logger.info(
                    "report_email_sent",
                    recipient=recipient_email,
                    portfolio=portfolio_name,
                    format=report_format
                )
                return True
            else:
                logger.error(
                    "report_email_failed",
                    status_code=response.status_code,
                    response_body=response.body
                )
                return False

        except Exception as e:
            logger.error("report_email_error", error=str(e))
            return False