"""Circuit breaker implementation for resilient API calls.

This module provides a circuit breaker pattern implementation to handle
external API failures gracefully and prevent cascade failures.
"""

import asyncio
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, Optional, TypeVar, Union
from functools import wraps

from app.core.logging import logger


class CircuitBreakerState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"         # Failing, requests rejected
    HALF_OPEN = "half_open"  # Testing if service recovered


@dataclass
class CircuitBreakerConfig:
    """Configuration for circuit breaker."""
    failure_threshold: int = 5  # Number of failures before opening
    recovery_timeout: float = 60.0  # Seconds before attempting recovery
    expected_exception: tuple = (Exception,)  # Exceptions that count as failures
    success_threshold: int = 3  # Successes needed in half-open state


T = TypeVar('T')


class CircuitBreaker:
    """Circuit breaker implementation for resilient API calls."""

    def __init__(self, name: str, config: CircuitBreakerConfig = None):
        """Initialize circuit breaker.

        Args:
            name: Circuit breaker name for logging
            config: Circuit breaker configuration
        """
        self.name = name
        self.config = config or CircuitBreakerConfig()
        self.state = CircuitBreakerState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time: Optional[float] = None
        self._lock = asyncio.Lock()

        logger.info(
            "circuit_breaker_initialized",
            name=name,
            failure_threshold=self.config.failure_threshold,
            recovery_timeout=self.config.recovery_timeout
        )

    async def __aenter__(self):
        """Async context manager entry."""
        await self._check_state()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if exc_type and issubclass(exc_type, self.config.expected_exception):
            await self._record_failure()
            return False  # Don't suppress the exception
        elif not exc_type:
            await self._record_success()

    async def _check_state(self):
        """Check and update circuit breaker state."""
        async with self._lock:
            current_time = time.time()

            if self.state == CircuitBreakerState.OPEN:
                # Check if we should transition to half-open
                if (self.last_failure_time and
                    current_time - self.last_failure_time >= self.config.recovery_timeout):
                    self.state = CircuitBreakerState.HALF_OPEN
                    self.success_count = 0
                    logger.info("circuit_breaker_half_open", name=self.name)
                else:
                    raise CircuitBreakerOpenException(
                        f"Circuit breaker '{self.name}' is OPEN. "
                        f"Next retry at {self.last_failure_time + self.config.recovery_timeout}"
                    )

            elif self.state == CircuitBreakerState.HALF_OPEN:
                # Allow request through for testing
                pass

    async def _record_failure(self):
        """Record a failure and update state."""
        async with self._lock:
            self.failure_count += 1
            self.last_failure_time = time.time()

            if (self.state == CircuitBreakerState.HALF_OPEN and
                self.failure_count >= self.config.failure_threshold):
                # Back to open state
                self.state = CircuitBreakerState.OPEN
                logger.warning(
                    "circuit_breaker_opened",
                    name=self.name,
                    failure_count=self.failure_count
                )
            elif (self.state == CircuitBreakerState.CLOSED and
                  self.failure_count >= self.config.failure_threshold):
                # Transition to open
                self.state = CircuitBreakerState.OPEN
                logger.warning(
                    "circuit_breaker_opened",
                    name=self.name,
                    failure_count=self.failure_count
                )

    async def _record_success(self):
        """Record a success and update state."""
        async with self._lock:
            if self.state == CircuitBreakerState.HALF_OPEN:
                self.success_count += 1
                if self.success_count >= self.config.success_threshold:
                    # Transition back to closed
                    self.state = CircuitBreakerState.CLOSED
                    self.failure_count = 0
                    self.success_count = 0
                    logger.info("circuit_breaker_closed", name=self.name)

    def get_state(self) -> Dict[str, Any]:
        """Get current circuit breaker state."""
        return {
            "name": self.name,
            "state": self.state.value,
            "failure_count": self.failure_count,
            "success_count": self.success_count,
            "last_failure_time": self.last_failure_time,
            "failure_threshold": self.config.failure_threshold,
            "recovery_timeout": self.config.recovery_timeout
        }


class CircuitBreakerOpenException(Exception):
    """Exception raised when circuit breaker is open."""
    pass


# Global circuit breakers for different services
rentcast_circuit_breaker = CircuitBreaker(
    "rentcast_api",
    CircuitBreakerConfig(
        failure_threshold=3,
        recovery_timeout=30.0,
        expected_exception=(ConnectionError, TimeoutError, Exception)
    )
)

grok_circuit_breaker = CircuitBreaker(
    "grok_api",
    CircuitBreakerConfig(
        failure_threshold=2,
        recovery_timeout=60.0,
        expected_exception=(Exception,)
    )
)

sendgrid_circuit_breaker = CircuitBreaker(
    "sendgrid_api",
    CircuitBreakerConfig(
        failure_threshold=3,
        recovery_timeout=120.0,
        expected_exception=(Exception,)
    )
)


def circuit_breaker_aware(breaker: CircuitBreaker):
    """Decorator to make functions circuit breaker aware.

    Args:
        breaker: Circuit breaker instance to use

    Returns:
        Decorated function
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> T:
            async with breaker:
                return await func(*args, **kwargs)
        return wrapper
    return decorator


class CircuitBreakerManager:
    """Manager for multiple circuit breakers."""

    def __init__(self):
        """Initialize circuit breaker manager."""
        self.breakers: Dict[str, CircuitBreaker] = {
            "rentcast": rentcast_circuit_breaker,
            "grok": grok_circuit_breaker,
            "sendgrid": sendgrid_circuit_breaker
        }

    def get_breaker(self, name: str) -> Optional[CircuitBreaker]:
        """Get circuit breaker by name."""
        return self.breakers.get(name)

    def get_all_states(self) -> Dict[str, Dict[str, Any]]:
        """Get states of all circuit breakers."""
        return {
            name: breaker.get_state()
            for name, breaker in self.breakers.items()
        }

    def reset_all(self):
        """Reset all circuit breakers to closed state."""
        for breaker in self.breakers.values():
            breaker.state = CircuitBreakerState.CLOSED
            breaker.failure_count = 0
            breaker.success_count = 0
            breaker.last_failure_time = None

        logger.info("all_circuit_breakers_reset")


# Global circuit breaker manager
circuit_breaker_manager = CircuitBreakerManager()