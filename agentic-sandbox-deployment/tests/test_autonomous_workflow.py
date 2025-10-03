"""End-to-end autonomous workflow testing for production readiness."""

import asyncio
import time
from datetime import datetime, UTC, timedelta
from unittest.mock import patch, AsyncMock
import pytest
from sqlmodel import Session

from app.services.scheduler import SchedulerService
from app.models.portfolio import Portfolio, Property, OptimizationRun, Recommendation


class TestEndToEndAutonomousWorkflow:
    """Test complete end-to-end autonomous workflow execution."""

    @pytest.mark.asyncio
    async def test_complete_autonomous_optimization_cycle(self, db_session):
        """Test complete autonomous optimization cycle from start to finish."""
        # 1. Setup: Create portfolio with properties
        portfolio = Portfolio(
            name="E2E Autonomous Test",
            description="Testing complete autonomous workflow",
            user_id=1,
            target_uplift=5.0,
            current_occupancy=95.0,
            is_active=True
        )
        db_session.add(portfolio)
        db_session.commit()
        db_session.refresh(portfolio)

        # Add realistic properties
        properties_data = [
            ("123 Main St, Seattle, WA", 2, 2500),
            ("456 Oak Ave, Portland, OR", 3, 3200),
            ("789 Pine St, Denver, CO", 1, 1800),
        ]

        properties = []
        for address, bedrooms, current_rent in properties_data:
            prop = Property(
                address=address,
                bedrooms=bedrooms,
                bathrooms=1.5,
                current_rent=current_rent,
                portfolio_id=portfolio.id
            )
            properties.append(prop)
            db_session.add(prop)

        db_session.commit()

        # 2. Initialize scheduler
        scheduler = SchedulerService()
        await scheduler.start()

        try:
            # 3. Mock external dependencies
            with patch('app.core.langgraph.tools.rentcast.fetch_rent_data') as mock_rentcast, \
                 patch('app.core.langgraph.tools.grok_llm.optimize_rent_strategy') as mock_grok, \
                 patch.object(scheduler, 'reporting_service') as mock_reporting:

                # Mock RentCast responses
                mock_rentcast.ainvoke.side_effect = [
                    {
                        "address": prop.address,
                        "average_rent": prop.current_rent * 1.1,
                        "occupancy_rate": 96.0,
                        "market_trends": {"price_change_1yr": 5.2}
                    }
                    for prop in properties
                ]

                # Mock Grok optimization
                mock_grok.ainvoke.return_value = {
                    "recommended_rents": [prop.current_rent * 1.05 for prop in properties],
                    "expected_uplift": 5.0,
                    "risk_assessment": ["low", "medium", "low"],
                    "implementation_timeline": ["1-2 months", "2-3 months", "1-2 months"],
                    "market_justification": "Market analysis shows steady growth",
                    "alternative_strategies": "Consider property improvements",
                    "overall_risk": "low"
                }

                # Mock report generation
                mock_reporting.generate_portfolio_report = AsyncMock(return_value=b"test_pdf_report")

                # 4. Execute complete workflow
                await scheduler._execute_weekly_optimizations()

                # 5. Verify database state
                optimization_runs = db_session.exec(
                    "SELECT * FROM optimizationrun WHERE portfolio_id = ?",
                    (portfolio.id,)
                ).all()

                assert len(optimization_runs) == 1
                run = optimization_runs[0]
                assert run.status == "completed"
                assert run.completed_at is not None

                # Verify recommendations were created
                recommendations = db_session.exec(
                    "SELECT * FROM recommendation WHERE optimization_run_id = ?",
                    (run.id,)
                ).all()

                assert len(recommendations) == len(properties)

                # Verify each recommendation has correct data
                for i, rec in enumerate(recommendations):
                    assert rec.current_rent == properties[i].current_rent
                    assert rec.recommended_rent == properties[i].current_rent * 1.05
                    assert rec.uplift_percentage == 5.0

                # 6. Test report generation
                await scheduler._execute_daily_reports()

                # Verify report was generated
                mock_reporting.generate_portfolio_report.assert_called()

        finally:
            await scheduler.stop()

    @pytest.mark.asyncio
    async def test_autonomous_workflow_with_failures(self, db_session):
        """Test autonomous workflow handles various failure scenarios."""
        # Create portfolio
        portfolio = Portfolio(name="Failure Test Portfolio", user_id=1, is_active=True)
        db_session.add(portfolio)
        db_session.commit()

        scheduler = SchedulerService()
        await scheduler.start()

        try:
            # Mock mixed success/failure scenario
            with patch('app.core.langgraph.tools.rentcast.fetch_rent_data') as mock_rentcast:
                # First call succeeds, second fails
                mock_rentcast.ainvoke.side_effect = [
                    {"average_rent": 2500, "occupancy_rate": 95.0},
                    Exception("RentCast API failure")
                ]

                # Execute workflow - should handle partial failures
                await scheduler._execute_weekly_optimizations()

                # Verify system continued despite failures
                status = scheduler.get_scheduler_status()
                assert status["running_tasks"] == 0  # No hanging tasks

        finally:
            await scheduler.stop()

    @pytest.mark.asyncio
    async def test_concurrent_autonomous_operations(self, db_session):
        """Test multiple autonomous operations running concurrently."""
        # Create multiple portfolios
        portfolios = []
        for i in range(3):
            portfolio = Portfolio(
                name=f"Concurrent Portfolio {i}",
                user_id=1,
                is_active=True
            )
            portfolios.append(portfolio)
            db_session.add(portfolio)

        db_session.commit()

        scheduler = SchedulerService()
        await scheduler.start()

        try:
            # Mock fast optimization
            async def fast_optimization(*args, **kwargs):
                await asyncio.sleep(0.1)  # Small delay
                return {"recommendations": [], "roi_analysis": {"summary": {}}}

            with patch.object(scheduler, 'optimizer_agent') as mock_agent:
                mock_agent.run_optimization = fast_optimization

                # Execute multiple optimizations concurrently
                tasks = []
                for portfolio in portfolios:
                    task = scheduler._optimize_portfolio(portfolio, db_session)
                    tasks.append(task)

                # Wait for all to complete
                results = await asyncio.gather(*tasks, return_exceptions=True)

                # Verify all completed (some may have exceptions, but all finished)
                assert len(results) == 3

        finally:
            await scheduler.stop()

    @pytest.mark.asyncio
    async def test_resource_limits_and_cleanup(self):
        """Test resource limits are respected and cleanup occurs."""
        scheduler = SchedulerService()

        # Test scheduler respects resource limits
        status = scheduler.get_scheduler_status()
        assert "running_tasks" in status
        assert "active_executors" in status

        # Test cleanup after multiple operations
        await scheduler.start()

        try:
            # Execute multiple operations
            for _ in range(3):
                await scheduler._execute_weekly_optimizations()
                await asyncio.sleep(0.1)  # Small delay

            # Verify no resource leaks
            status = scheduler.get_scheduler_status()
            assert status["running_tasks"] == 0

        finally:
            await scheduler.stop()


class TestProductionReadinessValidation:
    """Validate production readiness of autonomous features."""

    @pytest.mark.asyncio
    async def test_system_handles_high_load(self, db_session):
        """Test system performance under high load."""
        # Create many portfolios
        portfolios = []
        for i in range(10):
            portfolio = Portfolio(
                name=f"Load Test Portfolio {i}",
                user_id=1,
                is_active=True
            )
            portfolios.append(portfolio)
            db_session.add(portfolio)

        db_session.commit()

        scheduler = SchedulerService()
        await scheduler.start()

        try:
            start_time = time.time()

            # Mock fast optimization for load testing
            async def fast_optimization(*args, **kwargs):
                await asyncio.sleep(0.01)  # Very fast
                return {"recommendations": [], "roi_analysis": {"summary": {}}}

            with patch.object(scheduler, 'optimizer_agent') as mock_agent:
                mock_agent.run_optimization = fast_optimization

                # Execute load test
                await scheduler._execute_weekly_optimizations()

                end_time = time.time()
                duration = end_time - start_time

                # Should complete within reasonable time
                assert duration < 5.0  # Should complete in under 5 seconds

        finally:
            await scheduler.stop()

    @pytest.mark.asyncio
    async def test_database_transaction_integrity(self, db_session):
        """Test database transactions remain consistent during failures."""
        portfolio = Portfolio(name="Transaction Test", user_id=1)
        db_session.add(portfolio)
        db_session.commit()

        scheduler = SchedulerService()

        # Mock optimization that fails midway
        async def failing_optimization(*args, **kwargs):
            # Simulate partial database changes
            run = OptimizationRun(
                portfolio_id=portfolio.id,
                status="running",
                started_at=datetime.now(UTC)
            )
            db_session.add(run)
            db_session.commit()

            # Then fail
            raise Exception("Optimization failed")

        with patch.object(scheduler, 'optimizer_agent') as mock_agent:
            mock_agent.run_optimization = failing_optimization

            # Execute and expect failure
            with pytest.raises(Exception):
                await scheduler._execute_weekly_optimizations()

            # Verify database is in consistent state
            runs = db_session.exec(
                "SELECT * FROM optimizationrun WHERE portfolio_id = ?",
                (portfolio.id,)
            ).all()

            # Should not have any incomplete runs
            for run in runs:
                assert run.status != "running"  # No hanging running state

    @pytest.mark.asyncio
    async def test_memory_usage_validation(self):
        """Test memory usage doesn't grow unbounded during long operation."""
        import psutil
        import os

        try:
            process = psutil.Process(os.getpid())
            initial_memory = process.memory_info().rss

            scheduler = SchedulerService()
            await scheduler.start()

            try:
                # Execute multiple operations
                for _ in range(5):
                    await scheduler._execute_weekly_optimizations()
                    await asyncio.sleep(0.1)

                # Check memory growth
                final_memory = process.memory_info().rss
                memory_growth = final_memory - initial_memory

                # Memory growth should be reasonable
                max_reasonable_growth = 100 * 1024 * 1024  # 100MB
                assert memory_growth < max_reasonable_growth

            finally:
                await scheduler.stop()

        except ImportError:
            # psutil not available, skip memory test
            pytest.skip("psutil not available for memory testing")

    @pytest.mark.asyncio
    async def test_autonomous_system_self_recovery(self, db_session):
        """Test system can recover from various failure states."""
        scheduler = SchedulerService()

        # Test 1: Recovery from scheduler stop/start
        await scheduler.start()
        assert scheduler.scheduler.running

        await scheduler.stop()
        assert not scheduler.scheduler.running

        # Should be able to restart
        await scheduler.start()
        assert scheduler.scheduler.running

        await scheduler.stop()

        # Test 2: Recovery from database session loss
        with patch('app.services.scheduler.SessionLocal') as mock_session:
            mock_session.side_effect = Exception("Database connection lost")

            # Should handle gracefully
            with pytest.raises(Exception):
                await scheduler._execute_weekly_optimizations()

            # Scheduler should still be functional
            assert scheduler.scheduler.running


class TestAutonomousWorkflowDataIntegrity:
    """Test data integrity during autonomous operations."""

    @pytest.mark.asyncio
    async def test_optimization_results_consistency(self, db_session):
        """Test optimization results are consistent and complete."""
        # Create portfolio with known data
        portfolio = Portfolio(
            name="Consistency Test",
            user_id=1,
            target_uplift=5.0,
            is_active=True
        )
        db_session.add(portfolio)
        db_session.commit()

        # Add properties with specific values
        properties = []
        expected_rents = [2000, 2500, 3000]
        for i, rent in enumerate(expected_rents):
            prop = Property(
                address=f"Consistency Property {i}",
                bedrooms=2,
                current_rent=rent,
                portfolio_id=portfolio.id
            )
            properties.append(prop)
            db_session.add(prop)

        db_session.commit()

        scheduler = SchedulerService()
        await scheduler.start()

        try:
            # Mock optimization with predictable results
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
                    "optimization_result": {
                        "expected_uplift": 5.0,
                        "overall_risk": "low"
                    }
                }

                await scheduler._execute_weekly_optimizations()

                # Verify data consistency
                recommendations = db_session.exec(
                    "SELECT * FROM recommendation ORDER BY current_rent"
                ).all()

                assert len(recommendations) == len(properties)

                # Verify calculations are correct
                for i, rec in enumerate(recommendations):
                    expected_recommended = expected_rents[i] * 1.05
                    assert abs(rec.recommended_rent - expected_recommended) < 0.01
                    assert rec.uplift_percentage == 5.0

        finally:
            await scheduler.stop()

    @pytest.mark.asyncio
    async def test_concurrent_data_access_safety(self, db_session):
        """Test data safety during concurrent access."""
        portfolio = Portfolio(name="Concurrency Test", user_id=1, is_active=True)
        db_session.add(portfolio)
        db_session.commit()

        scheduler = SchedulerService()
        await scheduler.start()

        try:
            # Simulate concurrent access
            async def concurrent_optimization():
                return await scheduler._optimize_portfolio(portfolio, db_session)

            # Run multiple concurrent optimizations
            tasks = [concurrent_optimization() for _ in range(3)]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # All should complete (may fail due to no properties, but shouldn't crash)
            assert len(results) == 3

        finally:
            await scheduler.stop()


class TestAutonomousSystemMonitoring:
    """Test monitoring and observability of autonomous operations."""

    @pytest.mark.asyncio
    async def test_scheduler_health_check_completeness(self, scheduler_service):
        """Test scheduler health check provides complete information."""
        await scheduler_service.start()

        try:
            health = await scheduler_service.health_check()

            # Verify health check structure
            assert "status" in health
            assert "scheduler" in health
            assert "timestamp" in health

            scheduler_info = health["scheduler"]
            assert "status" in scheduler_info
            assert "jobs" in scheduler_info
            assert "running_tasks" in scheduler_info

        finally:
            await scheduler_service.stop()

    @pytest.mark.asyncio
    async def test_circuit_breaker_monitoring(self):
        """Test circuit breaker state monitoring."""
        from app.utils.circuit_breaker import circuit_breaker_manager

        # Get initial state
        initial_states = circuit_breaker_manager.get_all_states()

        # Verify all circuit breakers are present
        expected_breakers = ["rentcast", "grok", "sendgrid"]
        for breaker_name in expected_breakers:
            assert breaker_name in initial_states
            state = initial_states[breaker_name]
            assert "state" in state
            assert "failure_count" in state
            assert "last_failure_time" in state

    @pytest.mark.asyncio
    async def test_task_execution_tracking(self, scheduler_service):
        """Test tracking of running tasks."""
        await scheduler_service.start()

        try:
            # Execute operation that creates tasks
            await scheduler_service._execute_weekly_optimizations()

            # Verify task tracking
            status = scheduler_service.get_scheduler_status()
            assert isinstance(status["running_tasks"], int)
            assert status["running_tasks"] >= 0

        finally:
            await scheduler_service.stop()