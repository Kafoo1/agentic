"""Rent optimization agent using LangGraph workflow.

This module implements a specialized LangGraph workflow for rent optimization,
including market data fetching, optimization analysis, ROI calculations,
and automated report generation.
"""

import json
from typing import Dict, List, Optional, TypedDict

import numpy as np
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from app.core.config import settings
from app.core.logging import logger
from app.core.metrics import llm_inference_duration_seconds
from app.core.prompts import SYSTEM_PROMPT


class AgentState(TypedDict):
    """State definition for the rent optimization workflow.

    This TypedDict defines the structure of data passed between workflow nodes,
    ensuring type safety and clear data flow throughout the optimization process.
    """
    portfolio: Dict  # Portfolio information and property details
    market_data: Dict  # Market data for each property
    recommendations: List[Dict]  # Optimization recommendations
    roi_analysis: Dict  # ROI calculations and projections
    approved_optimizations: List[Dict]  # Approved optimization strategies
    report_data: Dict  # Data for final report generation
    errors: List[str]  # Any errors encountered during workflow
    session_id: str  # Session identifier for tracking


class RentOptimizerAgent:
    """Rent optimization agent that orchestrates the complete optimization workflow.

    This agent manages a multi-step workflow that:
    1. Fetches market data for portfolio properties
    2. Generates optimization recommendations using Grok LLM
    3. Calculates ROI and risk metrics
    4. Applies approval logic based on uplift thresholds
    5. Generates comprehensive reports
    """

    def __init__(self):
        """Initialize the rent optimization agent."""
        self.checkpointer = MemorySaver()
        self.graph = None
        logger.info("rent_optimizer_initialized")

    async def fetch_market_data(self, state: AgentState) -> Dict:
        """Fetch market data for all properties in the portfolio.

        Args:
            state: Current workflow state containing portfolio information

        Returns:
            Dict with updated state including market data
        """
        try:
            portfolio = state.get("portfolio", {})
            properties = portfolio.get("properties", [])

            if not properties:
                error_msg = "No properties found in portfolio"
                logger.error("no_properties_in_portfolio", portfolio_id=portfolio.get("id"))
                return {"errors": state.get("errors", []) + [error_msg]}

            market_data = {}
            errors = []

            # Import here to avoid circular imports
            from app.core.langgraph.tools import fetch_rent_data

            for property_info in properties:
                try:
                    address = property_info.get("address")
                    bedrooms = property_info.get("bedrooms", 2)

                    if not address:
                        logger.warning("property_missing_address", property=property_info)
                        continue

                    # Fetch market data using RentCast tool
                    rent_data = await fetch_rent_data.ainvoke({
                        "address": address,
                        "beds": bedrooms
                    })

                    market_data[property_info.get("id")] = {
                        "address": address,
                        "bedrooms": bedrooms,
                        "current_rent": property_info.get("current_rent"),
                        "market_data": rent_data,
                        "fetched_at": np.datetime64("now")
                    }

                    logger.info(
                        "market_data_fetched",
                        property_id=property_info.get("id"),
                        address=address,
                        average_rent=rent_data.get("average_rent")
                    )

                except Exception as e:
                    error_msg = f"Failed to fetch market data for {property_info.get('address', 'unknown')}: {str(e)}"
                    errors.append(error_msg)
                    logger.error(
                        "market_data_fetch_failed",
                        property_id=property_info.get("id"),
                        error=str(e)
                    )

            return {
                "market_data": market_data,
                "errors": state.get("errors", []) + errors
            }

        except Exception as e:
            error_msg = f"Market data fetch failed: {str(e)}"
            logger.error("market_data_fetch_error", error=str(e))
            return {"errors": state.get("errors", []) + [error_msg]}

    async def optimize_rent(self, state: AgentState) -> Dict:
        """Generate rent optimization recommendations using Grok LLM.

        Args:
            state: Current workflow state with portfolio and market data

        Returns:
            Dict with updated state including optimization recommendations
        """
        try:
            portfolio = state.get("portfolio", {})
            market_data = state.get("market_data", {})

            if not market_data:
                error_msg = "No market data available for optimization"
                logger.error("no_market_data_for_optimization")
                return {"errors": state.get("errors", []) + [error_msg]}

            # Import here to avoid circular imports
            from app.core.langgraph.tools import optimize_rent_strategy

            # Prepare data for Grok optimization
            portfolio_data = {
                "property_count": len(market_data),
                "property_types": list(set(
                    portfolio.get("property_types", ["apartment"])
                )),
                "locations": list(set(
                    data.get("address", "").split(",")[-1].strip()
                    for data in market_data.values()
                )),
                "current_occupancy": portfolio.get("current_occupancy", 95.0)
            }

            market_summary = {
                "average_rent": np.mean([
                    data.get("market_data", {}).get("average_rent", 0)
                    for data in market_data.values()
                    if data.get("market_data", {}).get("average_rent")
                ]),
                "occupancy_trends": "stable",  # Could be enhanced with historical data
                "market_growth": "moderate",  # Could be enhanced with trend analysis
                "competitive_analysis": f"{len(market_data)} properties analyzed"
            }

            current_rents = [
                data.get("current_rent", 0)
                for data in market_data.values()
                if data.get("current_rent", 0) > 0
            ]

            if not current_rents:
                error_msg = "No valid current rent data found"
                logger.error("no_current_rent_data")
                return {"errors": state.get("errors", []) + [error_msg]}

            target_uplift = portfolio.get("target_uplift", 5.0)

            # Get optimization recommendations from Grok
            optimization_result = await optimize_rent_strategy.ainvoke({
                "portfolio_data": portfolio_data,
                "market_data": market_summary,
                "current_rents": current_rents,
                "target_uplift": target_uplift
            })

            # Structure recommendations by property
            recommendations = []
            property_ids = list(market_data.keys())

            for i, property_id in enumerate(property_ids):
                if i < len(optimization_result.get("recommended_rents", [])):
                    recommendations.append({
                        "property_id": property_id,
                        "current_rent": current_rents[i] if i < len(current_rents) else 0,
                        "recommended_rent": optimization_result["recommended_rents"][i],
                        "uplift_percentage": (
                            (optimization_result["recommended_rents"][i] - current_rents[i])
                            / current_rents[i] * 100
                            if current_rents[i] > 0 else 0
                        ),
                        "risk_level": optimization_result.get("risk_assessment", ["medium"])[i] if i < len(optimization_result.get("risk_assessment", [])) else "medium",
                        "implementation_timeline": optimization_result.get("implementation_timeline", ["3-6 months"])[i] if i < len(optimization_result.get("implementation_timeline", [])) else "3-6 months"
                    })

            logger.info(
                "rent_optimization_completed",
                property_count=len(recommendations),
                avg_uplift=optimization_result.get("expected_uplift", 0),
                overall_risk=optimization_result.get("overall_risk", "unknown")
            )

            return {
                "recommendations": recommendations,
                "optimization_result": optimization_result,
                "errors": state.get("errors", [])
            }

        except Exception as e:
            error_msg = f"Rent optimization failed: {str(e)}"
            logger.error("rent_optimization_error", error=str(e))
            return {"errors": state.get("errors", []) + [error_msg]}

    async def calculate_roi(self, state: AgentState) -> Dict:
        """Calculate ROI and financial projections for optimization recommendations.

        Args:
            state: Current workflow state with recommendations

        Returns:
            Dict with updated state including ROI analysis
        """
        try:
            recommendations = state.get("recommendations", [])

            if not recommendations:
                error_msg = "No recommendations available for ROI calculation"
                logger.error("no_recommendations_for_roi")
                return {"errors": state.get("errors", []) + [error_msg]}

            roi_analysis = {
                "properties": [],
                "summary": {
                    "total_current_annual": 0,
                    "total_recommended_annual": 0,
                    "total_annual_increase": 0,
                    "average_roi": 0,
                    "risk_adjusted_roi": 0
                }
            }

            total_current_annual = 0
            total_recommended_annual = 0
            risk_weights = {"low": 1.0, "medium": 0.8, "high": 0.6}

            for rec in recommendations:
                current_monthly = rec.get("current_rent", 0)
                recommended_monthly = rec.get("recommended_rent", 0)
                risk_level = rec.get("risk_level", "medium")

                current_annual = current_monthly * 12
                recommended_annual = recommended_monthly * 12
                annual_increase = recommended_annual - current_annual

                # Calculate base ROI (assuming implementation cost of 1 month rent)
                implementation_cost = current_monthly
                roi = (annual_increase - implementation_cost) / implementation_cost if implementation_cost > 0 else 0

                # Apply risk adjustment
                risk_adjustment = risk_weights.get(risk_level, 0.8)
                risk_adjusted_roi = roi * risk_adjustment

                property_roi = {
                    "property_id": rec.get("property_id"),
                    "current_monthly": current_monthly,
                    "recommended_monthly": recommended_monthly,
                    "current_annual": current_annual,
                    "recommended_annual": recommended_annual,
                    "annual_increase": annual_increase,
                    "roi": roi,
                    "risk_adjusted_roi": risk_adjusted_roi,
                    "risk_level": risk_level,
                    "payback_period_months": implementation_cost / (annual_increase / 12) if annual_increase > 0 else float('inf')
                }

                roi_analysis["properties"].append(property_roi)

                total_current_annual += current_annual
                total_recommended_annual += recommended_annual

            total_annual_increase = total_recommended_annual - total_current_annual
            avg_roi = np.mean([p["roi"] for p in roi_analysis["properties"]])
            risk_adjusted_roi = np.mean([p["risk_adjusted_roi"] for p in roi_analysis["properties"]])

            roi_analysis["summary"].update({
                "total_current_annual": total_current_annual,
                "total_recommended_annual": total_recommended_annual,
                "total_annual_increase": total_annual_increase,
                "average_roi": avg_roi,
                "risk_adjusted_roi": risk_adjusted_roi,
                "implementation_cost_total": sum(p["current_monthly"] for p in roi_analysis["properties"]),
                "payback_period_weighted": sum(
                    p["current_monthly"] * p["payback_period_months"]
                    for p in roi_analysis["properties"]
                ) / sum(p["current_monthly"] for p in roi_analysis["properties"]) if roi_analysis["properties"] else 0
            })

            logger.info(
                "roi_analysis_completed",
                property_count=len(recommendations),
                total_annual_increase=total_annual_increase,
                average_roi=avg_roi,
                risk_adjusted_roi=risk_adjusted_roi
            )

            return {
                "roi_analysis": roi_analysis,
                "errors": state.get("errors", [])
            }

        except Exception as e:
            error_msg = f"ROI calculation failed: {str(e)}"
            logger.error("roi_calculation_error", error=str(e))
            return {"errors": state.get("errors", []) + [error_msg]}

    def should_approve_optimization(self, state: AgentState) -> str:
        """Determine if optimizations should be approved based on uplift threshold.

        Args:
            state: Current workflow state with ROI analysis

        Returns:
            str: "approve" if uplift > 5%, "reject" otherwise
        """
        try:
            roi_analysis = state.get("roi_analysis", {})
            summary = roi_analysis.get("summary", {})

            avg_uplift = summary.get("average_roi", 0) * 100  # Convert to percentage
            threshold = 5.0  # 5% minimum threshold

            decision = "approve" if avg_uplift >= threshold else "reject"

            logger.info(
                "optimization_approval_decision",
                avg_uplift=avg_uplift,
                threshold=threshold,
                decision=decision
            )

            return decision

        except Exception as e:
            logger.error("approval_decision_error", error=str(e))
            return "reject"  # Conservative fallback

    async def generate_report(self, state: AgentState) -> Dict:
        """Generate comprehensive optimization report.

        Args:
            state: Current workflow state with all analysis data

        Returns:
            Dict with updated state including report data
        """
        try:
            portfolio = state.get("portfolio", {})
            recommendations = state.get("recommendations", [])
            roi_analysis = state.get("roi_analysis", {})
            market_data = state.get("market_data", {})

            # Structure report data
            report_data = {
                "portfolio_summary": {
                    "id": portfolio.get("id"),
                    "name": portfolio.get("name", "Unnamed Portfolio"),
                    "property_count": len(recommendations),
                    "created_at": np.datetime64("now")
                },
                "market_analysis": {
                    "avg_market_rent": np.mean([
                        data.get("market_data", {}).get("average_rent", 0)
                        for data in market_data.values()
                        if data.get("market_data", {}).get("average_rent", 0) > 0
                    ]),
                    "avg_current_rent": np.mean([
                        rec.get("current_rent", 0) for rec in recommendations
                    ]),
                    "market_gap": 0,  # Will be calculated below
                    "occupancy_rate": portfolio.get("current_occupancy", 95.0)
                },
                "optimization_summary": {
                    "total_current_annual": roi_analysis.get("summary", {}).get("total_current_annual", 0),
                    "total_recommended_annual": roi_analysis.get("summary", {}).get("total_recommended_annual", 0),
                    "total_annual_increase": roi_analysis.get("summary", {}).get("total_annual_increase", 0),
                    "average_roi": roi_analysis.get("summary", {}).get("average_roi", 0),
                    "risk_adjusted_roi": roi_analysis.get("summary", {}).get("risk_adjusted_roi", 0)
                },
                "property_details": [],
                "risk_distribution": {"low": 0, "medium": 0, "high": 0},
                "implementation_timeline": {}
            }

            # Calculate market gap
            if report_data["market_analysis"]["avg_market_rent"] > 0 and report_data["market_analysis"]["avg_current_rent"] > 0:
                report_data["market_analysis"]["market_gap"] = (
                    (report_data["market_analysis"]["avg_market_rent"] - report_data["market_analysis"]["avg_current_rent"])
                    / report_data["market_analysis"]["avg_current_rent"] * 100
                )

            # Process property details
            for rec in recommendations:
                property_detail = {
                    "property_id": rec.get("property_id"),
                    "current_rent": rec.get("current_rent", 0),
                    "recommended_rent": rec.get("recommended_rent", 0),
                    "uplift_percentage": rec.get("uplift_percentage", 0),
                    "risk_level": rec.get("risk_level", "medium"),
                    "implementation_timeline": rec.get("implementation_timeline", "3-6 months"),
                    "annual_increase": (rec.get("recommended_rent", 0) - rec.get("current_rent", 0)) * 12,
                    "roi": next(
                        (p["roi"] for p in roi_analysis.get("properties", [])
                         if p["property_id"] == rec.get("property_id")),
                        0
                    )
                }

                report_data["property_details"].append(property_detail)

                # Update risk distribution
                risk_level = rec.get("risk_level", "medium")
                report_data["risk_distribution"][risk_level] = report_data["risk_distribution"].get(risk_level, 0) + 1

            # Generate implementation timeline summary
            timeline_counts = {}
            for rec in recommendations:
                timeline = rec.get("implementation_timeline", "3-6 months")
                timeline_counts[timeline] = timeline_counts.get(timeline, 0) + 1

            report_data["implementation_timeline"] = timeline_counts

            logger.info(
                "optimization_report_generated",
                portfolio_id=portfolio.get("id"),
                property_count=len(recommendations),
                total_annual_increase=report_data["optimization_summary"]["total_annual_increase"]
            )

            return {
                "report_data": report_data,
                "errors": state.get("errors", [])
            }

        except Exception as e:
            error_msg = f"Report generation failed: {str(e)}"
            logger.error("report_generation_error", error=str(e))
            return {"errors": state.get("errors", []) + [error_msg]}

    async def create_workflow(self):
        """Create and configure the rent optimization workflow graph."""
        try:
            # Create workflow graph
            workflow = StateGraph(AgentState)

            # Add nodes
            workflow.add_node("fetch_market_data", self.fetch_market_data)
            workflow.add_node("optimize_rent", self.optimize_rent)
            workflow.add_node("calculate_roi", self.calculate_roi)
            workflow.add_node("generate_report", self.generate_report)

            # Add conditional edges
            workflow.add_conditional_edges(
                "calculate_roi",
                self.should_approve_optimization,
                {
                    "approve": "generate_report",
                    "reject": END  # End workflow if optimization not approved
                }
            )

            # Add static edges
            workflow.add_edge("fetch_market_data", "optimize_rent")
            workflow.add_edge("optimize_rent", "calculate_roi")
            workflow.add_edge("generate_report", END)

            # Set entry point
            workflow.set_entry_point("fetch_market_data")

            # Compile with memory checkpointer
            self.graph = workflow.compile(
                checkpointer=self.checkpointer,
                name=f"Rent Optimization Agent ({settings.ENVIRONMENT.value})"
            )

            logger.info("rent_optimization_workflow_created")
            return self.graph

        except Exception as e:
            logger.error("workflow_creation_failed", error=str(e))
            raise

    async def run_optimization(self, portfolio: Dict, session_id: str) -> Dict:
        """Run the complete rent optimization workflow.

        Args:
            portfolio: Portfolio data including properties and settings
            session_id: Session identifier for workflow tracking

        Returns:
            Dict containing complete optimization results and report data
        """
        try:
            if self.graph is None:
                await self.create_workflow()

            # Initialize workflow state
            initial_state = {
                "portfolio": portfolio,
                "market_data": {},
                "recommendations": [],
                "roi_analysis": {},
                "approved_optimizations": [],
                "report_data": {},
                "errors": [],
                "session_id": session_id
            }

            # Run workflow
            result = await self.graph.ainvoke(initial_state)

            logger.info(
                "optimization_workflow_completed",
                session_id=session_id,
                portfolio_id=portfolio.get("id"),
                property_count=len(result.get("recommendations", [])),
                has_report=bool(result.get("report_data"))
            )

            return result

        except Exception as e:
            error_msg = f"Optimization workflow failed: {str(e)}"
            logger.error("optimization_workflow_error", error=str(e), session_id=session_id)
            raise