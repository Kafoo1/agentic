"""RentCast API tool for LangGraph.

This module provides a RentCast API integration tool that can be used with LangGraph
to fetch rental property market data including average rent prices and occupancy rates.
"""

import os
import requests
from typing import Dict, Optional

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from app.core.logging import logger


class RentCastConfig(BaseModel):
    """Configuration for RentCast API integration."""

    api_key: str = Field(default_factory=lambda: os.getenv("RENTCast_API_KEY", ""))
    base_url: str = "https://api.rentcast.io/v1"


@tool
def fetch_rent_data(address: str, beds: int) -> Dict:
    """Fetch rental market data for a specific property from RentCast API.

    This tool retrieves comprehensive rental market data including average rent prices,
    occupancy rates, and market trends for properties matching the given criteria.

    Args:
        address: The property address to search for (e.g., "123 Main St, Seattle, WA")
        beds: Number of bedrooms in the property

    Returns:
        Dict containing rental market data including:
        - average_rent: Average monthly rent for similar properties
        - occupancy_rate: Current occupancy rate in the area
        - market_trends: Price trends over time
        - comparable_properties: List of similar properties in the area

    Raises:
        ValueError: If API key is not configured or address is invalid
        requests.RequestException: If API request fails
    """
    config = RentCastConfig()

    if not config.api_key:
        error_msg = "RentCast API key not configured. Please set RENTCast_API_KEY environment variable."
        logger.error("rentcast_api_key_missing")
        raise ValueError(error_msg)

    if not address or not address.strip():
        error_msg = "Address parameter is required and cannot be empty."
        logger.error("rentcast_invalid_address", address=address)
        raise ValueError(error_msg)

    try:
        # Prepare API request
        headers = {
            "Authorization": f"Bearer {config.api_key}",
            "Content-Type": "application/json",
        }

        # RentCast API endpoint for property data
        url = f"{config.base_url}/properties"

        params = {
            "address": address.strip(),
            "bedrooms": beds,
        }

        logger.info(
            "rentcast_api_request",
            address=address,
            bedrooms=beds,
            url=url
        )

        # Make API request
        response = requests.get(url, headers=headers, params=params, timeout=30)
        response.raise_for_status()

        data = response.json()

        # Validate response structure
        if not data or not isinstance(data, list) or len(data) == 0:
            logger.warning(
                "rentcast_no_data_found",
                address=address,
                bedrooms=beds
            )
            return {
                "address": address,
                "bedrooms": beds,
                "error": "No rental data found for the specified property",
                "average_rent": None,
                "occupancy_rate": None,
                "market_trends": {},
                "comparable_properties": []
            }

        # Extract relevant data from first result (most relevant match)
        property_data = data[0]

        # Parse rental data
        rentcast_result = {
            "address": address,
            "bedrooms": beds,
            "average_rent": property_data.get("averageRent"),
            "occupancy_rate": property_data.get("occupancyRate"),
            "market_trends": {
                "price_change_1yr": property_data.get("priceChange1yr"),
                "price_change_6mo": property_data.get("priceChange6mo"),
                "price_change_3mo": property_data.get("priceChange3mo"),
            },
            "comparable_properties": [
                {
                    "address": prop.get("address"),
                    "rent": prop.get("averageRent"),
                    "bedrooms": prop.get("bedrooms"),
                    "distance": prop.get("distance", 0)
                }
                for prop in data[:5]  # Limit to top 5 comparable properties
                if prop.get("address") != property_data.get("address")
            ],
            "raw_data": property_data  # Include full response for debugging
        }

        logger.info(
            "rentcast_data_retrieved",
            address=address,
            bedrooms=beds,
            average_rent=rentcast_result["average_rent"],
            occupancy_rate=rentcast_result["occupancy_rate"]
        )

        return rentcast_result

    except requests.exceptions.Timeout:
        error_msg = f"RentCast API request timed out for address: {address}"
        logger.error("rentcast_api_timeout", address=address, bedrooms=beds)
        raise requests.RequestException(error_msg)

    except requests.exceptions.RequestException as e:
        error_msg = f"RentCast API request failed for address {address}: {str(e)}"
        logger.error(
            "rentcast_api_error",
            address=address,
            bedrooms=beds,
            error=str(e)
        )
        raise requests.RequestException(error_msg)

    except Exception as e:
        error_msg = f"Unexpected error fetching RentCast data for {address}: {str(e)}"
        logger.error(
            "rentcast_unexpected_error",
            address=address,
            bedrooms=beds,
            error=str(e)
        )
        raise ValueError(error_msg)