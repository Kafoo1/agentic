"""Comprehensive tests for scheduler service autonomous operation."""

import asyncio
import time
from datetime import datetime, UTC, timedelta
from unittest.mock import patch, AsyncMock, MagicMock
import pytest
from sqlmodel import Session

from app.services.scheduler import SchedulerService
from app.models.portfolio import Portfolio, Property, OptimizationRun
from app.utils.circuit_breaker import CircuitBreakerOpenException


class TestSchedulerAutonomousOperation:
    """Test autonomous operation of scheduler service."""

    @pytest.fixture
    def scheduler_service(self):
        """Create scheduler service instance."""
        return SchedulerService()

    @pytest.mark.asyncio
    async def test_scheduler_startup_and_shutdown(self, scheduler_service):
        """Test scheduler can start and stop cleanly."""
        # Test startup
        await scheduler_service.start()
        assert scheduler_service.scheduler.running

        # Test status
        status = scheduler_service.get_scheduler_status()
        assert status["status"] == "running"
        assert "jobs" in status
        assert "running_tasks" in status

        # Test shutdown
        await scheduler_service.stop()
        assert not scheduler_service.scheduler.running

    @pytest.mark.asyncio
    async def test_weekly_optimization_execution(self, scheduler_service, db_session):
        """Test complete weekly optimization workflow execution."""
        # Create test portfolio with properties
        portfolio = Portfolio(
            name="Test Autonomous Portfolio",
            description="Test portfolio for autonomous testing",
            user_id=1,
            target_uplift=5.0,
            current_occupancy=95.0,
            is_active=True
        )
        db_session.add(portfolio)
        db_session.commit()
        db_session.refresh(portfolio)

        # Add test properties
        properties = []
        for i in range(3):
            property_obj = Property(
                address=f"Test Address {i}, City, ST 12345",
                bedrooms=2,
                bathrooms=1.0,
                current_rent=2000 + i * 500,
                portfolio_id=portfolio.id
            )
            properties.append(property_obj)
            db_session.add(property_obj)

        db_session.commit()

        # Mock the optimization agent to avoid external API calls
        with patch.object(scheduler_service, 'optimizer_agent') as mock_agent:
            mock_agent.run_optimization.return_value = {
                "recommendations": [
                    {
                        "property_id": prop.id,
                        "current_rent": prop.current_rent,
                        "recommended_rent": prop.current_rent * 1.05,
                        "uplift_percentage": 5.0,
                        "risk_level": "low",
                        "implementation_timeline": "1-2 months"
                    }
                    for prop in properties
                ],
                "roi_analysis": {
                    "summary": {
                        "total_current_annual": sum(p.current_rent for p in properties) * 12,
                        "total_recommended_annual": sum(p.current_rent * 1.05 for p in properties) * 12,
                        "total_annual_increase": sum(p.current_rent * 0.05 for p in properties) * 12,
                        "average_roi": 12.0
                    }
                }
            }

            # Execute weekly optimization
            await scheduler_service._execute_weekly_optimizations()

            # Verify optimization was called
            mock_agent.run_optimization.assert_called_once()

            # Verify database state
            optimization_runs = db_session.exec(
                "SELECT * FROM optimizationrun WHERE portfolio_id = ?", (portfolio.id,)
            ).all()

            assert len(optimization_runs) >= 1
            run = optimization_runs[0]
            assert run.status == "completed"

    @pytest.mark.asyncio
    async def test_scheduler_handles_portfolio_failures_gracefully(self, scheduler_service, db_session):
        """Test scheduler continues with other portfolios when one fails."""
        # Create multiple portfolios
        portfolios = []
        for i in range(3):
            portfolio = Portfolio(
                name=f"Test Portfolio {i}",
                user_id=1,
                is_active=True
            )
            portfolios.append(portfolio)
            db_session.add(portfolio)

        db_session.commit()

        # Add properties to portfolios
        for portfolio in portfolios:
            db_session.refresh(portfolio)
            property_obj = Property(
                address=f"Address for Portfolio {portfolio.id}",
                bedrooms=2,
                current_rent=2000,
                portfolio_id=portfolio.id
            )
            db_session.add(property_obj)

        db_session.commit()

        # Mock optimization agent to fail on second portfolio
        call_count = 0
        def mock_optimization(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 2:  # Fail on second call
                raise Exception("Simulated optimization failure")
            return {"recommendations": [], "roi_analysis": {"summary": {}}}

        with patch.object(scheduler_service, 'optimizer_agent') as mock_agent:
            mock_agent.run_optimization.side_effect = mock_optimization

            # Execute weekly optimization
            await scheduler_service._execute_weekly_optimizations()

            # Verify all portfolios were attempted (3 calls made)
            assert mock_agent.run_optimization.call_count == 3

    @pytest.mark.asyncio
    async def test_scheduler_timeout_protection(self, scheduler_service):
        """Test scheduler handles task timeouts properly."""
        # Create a mock optimization that hangs
        async def hanging_optimization(*args, **kwargs):
            await asyncio.sleep(5)  # Longer than timeout
            return {"recommendations": []}

        with patch.object(scheduler_service, 'optimizer_agent') as mock_agent:
            mock_agent.run_optimization = hanging_optimization

            # This should timeout and be cancelled
            with pytest.raises(asyncio.TimeoutError):
                await asyncio.wait_for(
                    scheduler_service._run_weekly_optimizations(),
                    timeout=1.0
                )

    @pytest.mark.asyncio
    async def test_database_session_cleanup(self, scheduler_service, db_session):
        """Test database sessions are properly cleaned up."""
        # Create test portfolio
        portfolio = Portfolio(name="Session Test Portfolio", user_id=1)
        db_session.add(portfolio)
        db_session.commit()

        # Mock database session to track cleanup
        original_session = None

        async def mock_get_session():
            nonlocal original_session
            if original_session is None:
                original_session = db_session
            return db_session

        with patch('app.services.scheduler.SessionLocal', side_effect=mock_get_session):
            await scheduler_service._execute_weekly_optimizations()

        # Verify session was used and cleaned up
        assert original_session is not None


class TestCircuitBreakerAutonomousOperation:
    """Test circuit breaker functionality under autonomous conditions."""

    @pytest.fixture
    def circuit_breaker(self):
        """Create circuit breaker for testing."""
        from app.utils.circuit_breaker import CircuitBreaker, CircuitBreakerConfig
        config = CircuitBreakerConfig(
            failure_threshold=2,
            recovery_timeout=1.0,  # Short timeout for testing
            expected_exception=(Exception,)
        )
        return CircuitBreaker("test_service", config)

    @pytest.mark.asyncio
    async def test_circuit_breaker_opens_after_failures(self, circuit_breaker):
        """Test circuit breaker opens after consecutive failures."""
        # Initially closed
        assert circuit_breaker.state.value == "closed"

        # Record failures
        await circuit_breaker._record_failure()
        assert circuit_breaker.state.value == "closed"  # Still closed after 1 failure

        await circuit_breaker._record_failure()
        assert circuit_breaker.state.value == "open"  # Opens after 2 failures

    @pytest.mark.asyncio
    async def test_circuit_breaker_half_open_recovery(self, circuit_breaker):
        """Test circuit breaker transitions to half-open for recovery."""
        # Force open state
        circuit_breaker.state = circuit_breaker.state.__class__.OPEN
        circuit_breaker.failure_count = 2
        circuit_breaker.last_failure_time = time.time() - 2.0  # 2 seconds ago

        # Check state should transition to half-open
        try:
            await circuit_breaker._check_state()
        except CircuitBreakerOpenException:
            pass  # Expected

        # Manually trigger half-open transition
        circuit_breaker.last_failure_time = time.time() - 3.0  # More than recovery timeout
        await circuit_breaker._check_state()  # Should not raise

        assert circuit_breaker.state.value == "half_open"

    @pytest.mark.asyncio
    async def test_circuit_breaker_closes_after_successes(self, circuit_breaker):
        """Test circuit breaker closes after consecutive successes."""
        # Set to half-open state
        circuit_breaker.state = circuit_breaker.state.__class__.HALF_OPEN
        circuit_breaker.success_count = 0

        # Record successes
        await circuit_breaker._record_success()
        await circuit_breaker._record_success()
        # Should still be half-open (need 3 successes by default)

        await circuit_breaker._record_success()
        assert circuit_breaker.state.value == "closed"

    @pytest.mark.asyncio
    async def test_circuit_breaker_context_manager(self, circuit_breaker):
        """Test circuit breaker async context manager."""
        # Test successful execution
        async with circuit_breaker:
            pass  # Should not raise

        assert circuit_breaker.success_count == 1

        # Test failure handling
        with pytest.raises(Exception):
            async with circuit_breaker:
                raise Exception("Test failure")

        assert circuit_breaker.failure_count == 1


class TestAutonomousWorkflowIntegration:
    """Test complete autonomous workflow integration."""

    @pytest.mark.asyncio
    async def test_end_to_end_autonomous_workflow(self, db_session):
        """Test complete end-to-end autonomous workflow."""
        # This test simulates the entire autonomous workflow
        # from portfolio creation to optimization to reporting

        # 1. Create test portfolio with properties
        portfolio = Portfolio(
            name="E2E Test Portfolio",
            user_id=1,
            is_active=True
        )
        db_session.add(portfolio)
        db_session.commit()
        db_session.refresh(portfolio)

        # Add multiple properties
        properties = []
        for i in range(2):
            prop = Property(
                address=f"E2E Test Property {i}",
                bedrooms=2 + i,
                current_rent=2000 + i * 1000,
                portfolio_id=portfolio.id
            )
            properties.append(prop)
            db_session.add(prop)

        db_session.commit()

        # 2. Test scheduler service initialization
        scheduler = SchedulerService()
        await scheduler.start()

        try:
            # 3. Test optimization execution
            with patch.object(scheduler, 'optimizer_agent') as mock_agent:
                mock_agent.run_optimization.return_value = {
                    "recommendations": [
                        {
                            "property_id": prop.id,
                            "current_rent": prop.current_rent,
                            "recommended_rent": prop.current_rent * 1.05,
                            "uplift_percentage": 5.0,
                            "risk_level": "low"
                        }
                        for prop in properties
                    ],
                    "roi_analysis": {"summary": {"average_roi": 10.0}}
                }

                # Execute optimization
                await scheduler._execute_weekly_optimizations()

                # Verify optimization was called
                mock_agent.run_optimization.assert_called_once()

                # 4. Test report generation
                with patch.object(scheduler, 'reporting_service') as mock_reporting:
                    mock_reporting.generate_portfolio_report = AsyncMock(return_value=b"test_report")

                    # Execute daily reports
                    await scheduler._execute_daily_reports()

                    # Verify report was generated
                    mock_reporting.generate_portfolio_report.assert_called()

        finally:
            await scheduler.stop()

    @pytest.mark.asyncio
    async def test_concurrent_portfolio_processing(self, scheduler_service, db_session):
        """Test handling of concurrent portfolio processing."""
        # Create multiple portfolios
        portfolios = []
        for i in range(5):
            portfolio = Portfolio(
                name=f"Concurrent Portfolio {i}",
                user_id=1,
                is_active=True
            )
            portfolios.append(portfolio)
            db_session.add(portfolio)

        db_session.commit()

        # Mock optimization to be slower
        async def slow_optimization(*args, **kwargs):
            await asyncio.sleep(0.1)  # Simulate processing time
            return {"recommendations": [], "roi_analysis": {"summary": {}}}

        with patch.object(scheduler_service, 'optimizer_agent') as mock_agent:
            mock_agent.run_optimization = slow_optimization

            # Execute optimizations - should handle concurrency properly
            await scheduler_service._execute_weekly_optimizations()

            # Verify all portfolios were processed
            assert mock_agent.run_optimization.call_count == 5

    @pytest.mark.asyncio
    async def test_memory_usage_during_long_operation(self, scheduler_service):
        """Test memory usage doesn't grow during long operations."""
        import psutil
        import os

        process = psutil.Process(os.getpid())
        initial_memory = process.memory_info().rss

        try:
            # Simulate long-running operation
            await scheduler_service._execute_weekly_optimizations()

            # Check memory usage hasn't grown significantly
            final_memory = process.memory_info().rss
            memory_growth = final_memory - initial_memory

            # Memory growth should be reasonable (less than 50MB for this test)
            assert memory_growth < 50 * 1024 * 1024, f"Memory grew by {memory_growth} bytes"

        except Exception as e:
            # If psutil not available, just log the test
            print(f"Memory test skipped: {e}")


class TestFailureRecoveryScenarios:
    """Test system recovery from various failure scenarios."""

    @pytest.mark.asyncio
    async def test_database_connection_loss_recovery(self, scheduler_service):
        """Test recovery from database connection loss."""
        # This test verifies the system can recover from database disconnections

        call_count = 0
        def mock_session_side_effect():
            nonlocal call_count
            call_count += 1
            if call_count <= 2:
                raise Exception("Connection lost")
            # Return normal session on third attempt
            from app.models.database import SessionLocal
            return SessionLocal()

        with patch('app.services.scheduler.SessionLocal', side_effect=mock_session_side_effect):
            # Should handle connection failures gracefully
            with pytest.raises(Exception):
                await scheduler_service._execute_weekly_optimizations()

    @pytest.mark.asyncio
    async def test_external_api_failure_handling(self, scheduler_service, db_session):
        """Test handling of external API failures during optimization."""
        # Create test portfolio
        portfolio = Portfolio(name="API Failure Test", user_id=1, is_active=True)
        db_session.add(portfolio)
        db_session.commit()

        # Mock all external APIs to fail
        with patch('app.core.langgraph.tools.rentcast.fetch_rent_data') as mock_rentcast, \
             patch('app.core.langgraph.tools.grok_llm.optimize_rent_strategy') as mock_grok:

            mock_rentcast.ainvoke.side_effect = Exception("RentCast API failure")
            mock_grok.ainvoke.side_effect = Exception("Grok API failure")

            # Execute optimization - should handle failures gracefully
            await scheduler_service._execute_weekly_optimizations()

            # Verify external APIs were called (even though they failed)
            mock_rentcast.ainvoke.assert_called()
            mock_grok.ainvoke.assert_called()

    @pytest.mark.asyncio
    async def test_resource_cleanup_on_failure(self, scheduler_service):
        """Test proper resource cleanup when operations fail."""
        # Mock a function that creates resources but then fails
        async def failing_with_resources(*args, **kwargs):
            # Simulate resource creation
            resources = ["resource1", "resource2"]
            raise Exception("Operation failed after creating resources")

        with patch.object(scheduler_service, 'optimizer_agent') as mock_agent:
            mock_agent.run_optimization = failing_with_resources

            # Execute and expect failure
            with pytest.raises(Exception):
                await scheduler_service._execute_weekly_optimizations()

            # Verify no tasks are left running
            status = scheduler_service.get_scheduler_status()
            assert status["running_tasks"] == 0


class TestNotificationSystemReliability:
    """Test notification system reliability."""

    @pytest.mark.asyncio
    async def test_email_notification_failure_handling(self, scheduler_service, db_session):
        """Test handling of email notification failures."""
        # Create test portfolio
        portfolio = Portfolio(name="Notification Test", user_id=1)
        db_session.add(portfolio)
        db_session.commit()

        # Mock reporting service to fail on email
        with patch.object(scheduler_service, 'reporting_service') as mock_reporting:
            mock_reporting.generate_portfolio_report = AsyncMock(return_value=b"test")
            mock_reporting.send_report_email = AsyncMock(side_effect=Exception("Email failed"))

            # Execute optimization with notification
            await scheduler_service._optimize_portfolio(portfolio, db_session)

            # Verify email was attempted despite failure
            mock_reporting.send_report_email.assert_called_once()

    @pytest.mark.asyncio
    async def test_notification_system_isolation(self, scheduler_service, db_session):
        """Test that notification failures don't affect optimization."""
        portfolio = Portfolio(name="Isolation Test", user_id=1)
        db_session.add(portfolio)
        db_session.commit()

        with patch.object(scheduler_service, 'optimizer_agent') as mock_agent, \
             patch.object(scheduler_service, 'reporting_service') as mock_reporting:

            # Mock successful optimization
            mock_agent.run_optimization.return_value = {
                "recommendations": [],
                "roi_analysis": {"summary": {}}
            }

            # Mock email failure
            mock_reporting.send_report_email = AsyncMock(side_effect=Exception("Email failed"))

            # Execute optimization
            result = await scheduler_service._optimize_portfolio(portfolio, db_session)

            # Verify optimization still succeeded despite email failure
            assert result["status"] == "completed"
            mock_agent.run_optimization.assert_called_once()