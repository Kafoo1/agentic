"""Grok LLM integration tool for LangGraph.

This module provides a Grok LLM integration tool that can be used with LangGraph
to generate rent optimization recommendations and analysis using xAI's Grok model.
"""

import os
from typing import Dict, List, Optional

from langchain_core.tools import tool
from langchain_xai import ChatXAI
from pydantic import BaseModel, Field

from app.core.logging import logger


class GrokConfig(BaseModel):
    """Configuration for Grok LLM integration."""

    api_key: str = Field(default_factory=lambda: os.getenv("GROK_API_KEY", ""))
    model: str = "grok-beta"
    temperature: float = 0.3
    max_tokens: int = 1000


@tool
def optimize_rent_strategy(
    portfolio_data: Dict,
    market_data: Dict,
    current_rents: List[float],
    target_uplift: float = 5.0
) -> Dict:
    """Generate rent optimization recommendations using Grok LLM.

    This tool analyzes portfolio and market data to provide intelligent rent optimization
    recommendations, considering market conditions, property types, and risk factors.

    Args:
        portfolio_data: Dictionary containing portfolio information including:
            - property_count: Number of properties in portfolio
            - property_types: List of property types (apartment, house, etc.)
            - locations: List of property locations
            - current_occupancy: Current occupancy rate
        market_data: Dictionary containing market analysis including:
            - average_rent: Average market rent for comparable properties
            - occupancy_trends: Historical occupancy trends
            - market_growth: Market growth indicators
            - competitive_analysis: Analysis of competing properties
        current_rents: List of current monthly rent amounts for each property
        target_uplift: Target percentage increase for rent optimization (default: 5.0%)

    Returns:
        Dict containing optimization recommendations:
        - recommended_rents: List of recommended monthly rents
        - expected_uplift: Expected percentage increase
        - risk_assessment: Risk level for each recommendation (low, medium, high)
        - implementation_timeline: Suggested timeline for rent increases
        - market_justification: Market-based reasoning for recommendations
        - alternative_strategies: Alternative approaches if primary strategy fails

    Raises:
        ValueError: If Grok API key is not configured or input data is invalid
        Exception: If LLM call fails or returns unexpected response
    """
    config = GrokConfig()

    if not config.api_key:
        error_msg = "Grok API key not configured. Please set GROK_API_KEY environment variable."
        logger.error("grok_api_key_missing")
        raise ValueError(error_msg)

    # Validate input data
    if not portfolio_data or not isinstance(portfolio_data, dict):
        error_msg = "Portfolio data is required and must be a valid dictionary."
        logger.error("grok_invalid_portfolio_data", data=portfolio_data)
        raise ValueError(error_msg)

    if not market_data or not isinstance(market_data, dict):
        error_msg = "Market data is required and must be a valid dictionary."
        logger.error("grok_invalid_market_data", data=market_data)
        raise ValueError(error_msg)

    if not current_rents or not isinstance(current_rents, list) or len(current_rents) == 0:
        error_msg = "Current rents list is required and cannot be empty."
        logger.error("grok_invalid_current_rents", rents=current_rents)
        raise ValueError(error_msg)

    try:
        # Initialize Grok LLM
        llm = ChatXAI(
            api_key=config.api_key,
            model=config.model,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
        )

        # Prepare the optimization prompt
        prompt = _build_optimization_prompt(
            portfolio_data, market_data, current_rents, target_uplift
        )

        logger.info(
            "grok_optimization_request",
            property_count=len(current_rents),
            target_uplift=target_uplift,
            portfolio_size=portfolio_data.get("property_count", 0)
        )

        # Call Grok LLM
        response = llm.invoke(prompt)

        # Parse and structure the response
        optimization_result = _parse_grok_response(
            response.content, current_rents, target_uplift
        )

        logger.info(
            "grok_optimization_completed",
            property_count=len(current_rents),
            expected_uplift=optimization_result.get("expected_uplift", 0),
            risk_level=optimization_result.get("overall_risk", "unknown")
        )

        return optimization_result

    except Exception as e:
        error_msg = f"Grok LLM optimization request failed: {str(e)}"
        logger.error(
            "grok_optimization_error",
            error=str(e),
            property_count=len(current_rents)
        )
        raise Exception(error_msg)


def _build_optimization_prompt(
    portfolio_data: Dict,
    market_data: Dict,
    current_rents: List[float],
    target_uplift: float
) -> str:
    """Build the optimization prompt for Grok LLM."""

    portfolio_context = f"""
    Portfolio Information:
    - Number of properties: {portfolio_data.get('property_count', 'Unknown')}
    - Property types: {', '.join(portfolio_data.get('property_types', ['Unknown']))}
    - Locations: {', '.join(portfolio_data.get('locations', ['Unknown']))}
    - Current occupancy rate: {portfolio_data.get('current_occupancy', 'Unknown')}%

    Current monthly rents: {current_rents}
    Average current rent: ${sum(current_rents) / len(current_rents):.2f}
    """

    market_context = f"""
    Market Data:
    - Average market rent: ${market_data.get('average_rent', 'Unknown')}
    - Market occupancy trends: {market_data.get('occupancy_trends', 'Unknown')}
    - Market growth indicators: {market_data.get('market_growth', 'Unknown')}
    - Competitive analysis: {market_data.get('competitive_analysis', 'Unknown')}
    """

    prompt = f"""
    You are a professional real estate investment analyst specializing in rent optimization.

    {portfolio_context}

    {market_context}

    Target uplift: {target_uplift}%

    Please provide detailed rent optimization recommendations for each property. Consider:

    1. **Market Analysis**: How do current rents compare to market averages?
    2. **Risk Assessment**: What are the risks of rent increases (tenant turnover, vacancy, etc.)?
    3. **Timing**: When should increases be implemented?
    4. **Property-Specific Factors**: Consider location, condition, amenities, and competition
    5. **Legal/Regulatory Considerations**: Local rent control laws and regulations

    Provide your response in the following JSON format:
    {{
        "recommended_rents": [list of recommended monthly rents],
        "expected_uplift": overall_percentage_increase,
        "risk_assessment": [list of risk levels: "low", "medium", "high"],
        "implementation_timeline": [list of suggested months for implementation],
        "market_justification": "brief explanation of market-based reasoning",
        "alternative_strategies": "alternative approaches if primary strategy fails",
        "overall_risk": "low|medium|high"
    }}

    Focus on realistic, data-driven recommendations that balance profitability with risk management.
    """

    return prompt


def _parse_grok_response(response_content: str, current_rents: List[float], target_uplift: float) -> Dict:
    """Parse and structure the Grok LLM response."""

    import json
    import re

    try:
        # Try to extract JSON from the response
        json_match = re.search(r'\{.*\}', response_content, re.DOTALL)
        if json_match:
            parsed_data = json.loads(json_match.group())
        else:
            # Fallback: create structured response from text analysis
            parsed_data = _create_fallback_recommendations(current_rents, target_uplift)

    except json.JSONDecodeError:
        logger.warning(
            "grok_json_parse_failed",
            response_content=response_content[:500]  # Log first 500 chars
        )
        # Fallback: create structured response from text analysis
        parsed_data = _create_fallback_recommendations(current_rents, target_uplift)

    # Ensure all required fields are present
    required_fields = [
        "recommended_rents", "expected_uplift", "risk_assessment",
        "implementation_timeline", "market_justification",
        "alternative_strategies", "overall_risk"
    ]

    for field in required_fields:
        if field not in parsed_data:
            if field == "recommended_rents":
                parsed_data[field] = _create_fallback_rents(current_rents, target_uplift)
            elif field == "expected_uplift":
                parsed_data[field] = target_uplift
            elif field == "risk_assessment":
                parsed_data[field] = ["medium"] * len(current_rents)
            elif field == "implementation_timeline":
                parsed_data[field] = ["3-6 months"] * len(current_rents)
            elif field == "overall_risk":
                parsed_data[field] = "medium"
            else:
                parsed_data[field] = "Not specified in response"

    return parsed_data


def _create_fallback_recommendations(current_rents: List[float], target_uplift: float) -> Dict:
    """Create fallback recommendations when Grok response parsing fails."""

    # Apply conservative uplift to current rents
    uplift_factor = 1 + (target_uplift / 100)
    recommended_rents = [round(rent * uplift_factor, 2) for rent in current_rents]

    return {
        "recommended_rents": recommended_rents,
        "expected_uplift": target_uplift,
        "risk_assessment": ["medium"] * len(current_rents),
        "implementation_timeline": ["3-6 months"] * len(current_rents),
        "market_justification": "Conservative uplift based on target percentage",
        "alternative_strategies": "Consider phased increases or property improvements",
        "overall_risk": "medium"
    }


def _create_fallback_rents(current_rents: List[float], target_uplift: float) -> List[float]:
    """Create fallback rent recommendations."""

    uplift_factor = 1 + (target_uplift / 100)
    return [round(rent * uplift_factor, 2) for rent in current_rents]