#!/usr/bin/env python3
"""Simple demo API for RentOptimizer frontend testing."""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import json
from datetime import datetime, timedelta

app = FastAPI(title="RentOptimizer Demo API", version="1.0.0")

# Enable CORS for all origins (demo purposes)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Demo data
demo_portfolio = {
    "id": 1,
    "name": "Demo Rental Portfolio",
    "description": "Sample portfolio for testing the dashboard",
    "target_uplift": 5.0,
    "current_occupancy": 95.0,
    "is_active": True,
    "property_count": 3,
    "created_at": "2025-01-15T10:00:00Z"
}

demo_properties = [
    {
        "id": 1,
        "address": "123 Main St, Seattle, WA 98101",
        "bedrooms": 2,
        "bathrooms": 1.5,
        "square_feet": 1000,
        "property_type": "apartment",
        "current_rent": 2500,
        "portfolio_id": 1,
        "created_at": "2025-01-15T10:00:00Z"
    },
    {
        "id": 2,
        "address": "456 Oak Ave, Portland, OR 97205",
        "bedrooms": 3,
        "bathrooms": 2.0,
        "square_feet": 1500,
        "property_type": "house",
        "current_rent": 3200,
        "portfolio_id": 1,
        "created_at": "2025-01-15T10:00:00Z"
    },
    {
        "id": 3,
        "address": "789 Pine St, Denver, CO 80202",
        "bedrooms": 1,
        "bathrooms": 1.0,
        "square_feet": 800,
        "property_type": "condo",
        "current_rent": 1800,
        "portfolio_id": 1,
        "created_at": "2025-01-15T10:00:00Z"
    }
]

@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "RentOptimizer Demo API",
        "version": "1.0.0",
        "status": "running",
        "message": "Demo API for frontend testing"
    }

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "message": "RentOptimizer API is running (Demo Mode)",
        "version": "1.0.0",
        "database": "demo_mode",
        "autonomous": True,
        "features": ["portfolio_management", "ai_optimization", "automated_reporting"]
    }

@app.get("/portfolios")
async def get_portfolios():
    """Get demo portfolios."""
    return [demo_portfolio]

@app.get("/portfolios/{portfolio_id}")
async def get_portfolio(portfolio_id: int):
    """Get specific portfolio."""
    if portfolio_id == 1:
        return demo_portfolio
    raise HTTPException(status_code=404, detail="Portfolio not found")

@app.get("/portfolios/{portfolio_id}/properties")
async def get_portfolio_properties(portfolio_id: int):
    """Get properties for a portfolio."""
    if portfolio_id == 1:
        return demo_properties
    raise HTTPException(status_code=404, detail="Portfolio not found")

@app.post("/portfolio/run-optimization")
async def run_optimization(request: dict):
    """Demo optimization endpoint with realistic results."""
    portfolio_id = request.get("portfolio_id", 1)

    if portfolio_id != 1:
        raise HTTPException(status_code=404, detail="Portfolio not found")

    # Generate realistic optimization recommendations
    recommendations = []
    for prop in demo_properties:
        # Simulate 5-15% uplift based on property type and current rent
        uplift_base = 0.05 if prop["current_rent"] < 2000 else 0.08
        if prop["property_type"] == "house":
            uplift_base += 0.02  # Houses get slightly higher uplift

        recommended_rent = int(prop["current_rent"] * (1 + uplift_base))
        uplift_percentage = round(((recommended_rent - prop["current_rent"]) / prop["current_rent"]) * 100, 1)

        recommendations.append({
            "property_id": prop["id"],
            "current_rent": prop["current_rent"],
            "recommended_rent": recommended_rent,
            "uplift_percentage": uplift_percentage,
            "risk_level": "low" if uplift_percentage <= 8 else "medium",
            "implementation_timeline": "1-2 months" if uplift_percentage <= 10 else "2-3 months"
        })

    return {
        "run_id": 1,
        "status": "completed",
        "message": f"Optimization completed for {len(demo_properties)} properties",
        "portfolio_id": portfolio_id,
        "recommendations": recommendations,
        "summary": {
            "total_current_annual": sum(p["current_rent"] for p in demo_properties) * 12,
            "total_recommended_annual": sum(r["recommended_rent"] for r in recommendations) * 12,
            "total_annual_increase": sum(r["recommended_rent"] - p["current_rent"] for r, p in zip(recommendations, demo_properties)) * 12,
            "average_uplift": round(sum(r["uplift_percentage"] for r in recommendations) / len(recommendations), 1)
        }
    }

@app.get("/scheduler/status")
async def get_scheduler_status():
    """Demo scheduler status with realistic data."""
    return {
        "status": "running",
        "scheduler": {
            "jobs": [
                {
                    "id": "weekly_optimization",
                    "name": "Weekly Portfolio Optimization",
                    "next_run": "2025-01-22T02:00:00Z",
                    "trigger": "cron[0 2 * * mon]"
                },
                {
                    "id": "daily_reports",
                    "name": "Daily Report Generation",
                    "next_run": "2025-01-16T06:00:00Z",
                    "trigger": "cron[0 6 * * *]"
                }
            ],
            "running_tasks": 0
        },
        "circuit_breakers": {
            "rentcast_api": {"state": "closed", "failure_count": 0},
            "grok_api": {"state": "closed", "failure_count": 0},
            "sendgrid_api": {"state": "closed", "failure_count": 0}
        }
    }

@app.get("/dashboard/metrics")
async def get_dashboard_metrics(portfolio_id: int = None):
    """Get dashboard metrics for demo."""
    return {
        "total_units": 3,
        "avg_uplift": 8.5,
        "projected_gain": 45600,
        "occupancy_rate": 95.0,
        "portfolio_id": portfolio_id
    }

@app.get("/reports/recent")
async def get_recent_reports(limit: int = 5):
    """Get recent reports."""
    return [
        {
            "report_id": f"report_{i}",
            "portfolio_id": 1,
            "title": f"Weekly Report #{i}",
            "generated_at": (datetime.now() - timedelta(days=i)).isoformat(),
            "uplift": 8.5 - i * 0.5,
            "format": "pdf"
        }
        for i in range(min(limit, 3))
    ]

if __name__ == "__main__":
    import uvicorn
    print("🚀 Starting RentOptimizer Demo API...")
    print("📊 API will be available at: http://localhost:8000")
    print("🔗 Interactive docs at: http://localhost:8000/docs")
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)