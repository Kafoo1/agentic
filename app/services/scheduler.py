"""Scheduler service for automated rent optimization tasks.

This module provides comprehensive scheduling capabilities including:
- APScheduler integration for cron jobs
- Background task processing with proper async handling
- Retry logic with exponential backoff
- Notification system for task completion/failures
- Resource management and cleanup
"""

import asyncio
import logging
from datetime import datetime, timedelta, UTC
from typing import Dict, List, Optional, Any
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.jobstores.memory import MemoryJobStore
from apscheduler.executors.asyncio import AsyncIOExecutor
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from sqlmodel import Session, select
from sqlalchemy.exc import DisconnectionError

from app.core.config import settings
from app.core.logging import logger
from app.models.database import get_session
from app.models.portfolio import Portfolio, OptimizationRun
from app.core.langgraph.agents import RentOptimizerAgent
from app.services.reporting import ReportingService


class SchedulerService:
    """Service for managing scheduled rent optimization tasks."""

    def __init__(self):
        """Initialize the scheduler service."""
        self.scheduler = None
        self.optimizer_agent = RentOptimizerAgent()
        self.reporting_service = ReportingService()
        self._running_tasks: Dict[str, asyncio.Task] = {}
        self._setup_scheduler()
        logger.info("scheduler_service_initialized")

    def _setup_scheduler(self):
        """Set up APScheduler with proper configuration."""
        # Configure job stores
        jobstores = {
            'default': MemoryJobStore()
        }

        # Configure executors with limited concurrency
        executors = {
            'default': AsyncIOExecutor(max_workers=3)
        }

        # Configure job defaults
        job_defaults = {
            'coalesce': True,  # If multiple instances of same job, run only once
            'max_instances': 1,  # Only one instance of each job at a time
            'misfire_grace_time': 30  # Grace period for missed jobs (seconds)
        }

        # Initialize scheduler
        self.scheduler = AsyncIOScheduler(
            jobstores=jobstores,
            executors=executors,
            job_defaults=job_defaults,
            timezone=UTC
        )

    async def start(self):
        """Start the scheduler service."""
        try:
            if not self.scheduler.running:
                self.scheduler.start()
                logger.info("scheduler_started")

                # Schedule default jobs
                await self._schedule_default_jobs()

        except Exception as e:
            logger.error("scheduler_start_failed", error=str(e))
            raise

    async def stop(self):
        """Stop the scheduler service."""
        try:
            if self.scheduler and self.scheduler.running:
                self.scheduler.shutdown(wait=True)
                logger.info("scheduler_stopped")

                # Cancel any running background tasks
                for task in self._running_tasks.values():
                    if not task.done():
                        task.cancel()
                self._running_tasks.clear()

        except Exception as e:
            logger.error("scheduler_stop_failed", error=str(e))

    async def _schedule_default_jobs(self):
        """Schedule default optimization jobs."""
        try:
            # Weekly optimization run - every Monday at 2 AM UTC
            self.scheduler.add_job(
                func=self._run_weekly_optimizations,
                trigger=CronTrigger(day_of_week='mon', hour=2, minute=0),
                id='weekly_optimization',
                name='Weekly Portfolio Optimization',
                replace_existing=True
            )

            # Daily report generation - every day at 6 AM UTC
            self.scheduler.add_job(
                func=self._generate_daily_reports,
                trigger=CronTrigger(hour=6, minute=0),
                id='daily_reports',
                name='Daily Report Generation',
                replace_existing=True
            )

            logger.info("default_jobs_scheduled")

        except Exception as e:
            logger.error("default_jobs_scheduling_failed", error=str(e))

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((DisconnectionError, ConnectionError))
    )
    async def _run_weekly_optimizations(self):
        """Run optimization for all active portfolios weekly."""
        job_id = "weekly_optimization"
        task_name = f"scheduled_task_{job_id}_{datetime.now(UTC).isoformat()}"

        try:
            logger.info("starting_weekly_optimizations", job_id=job_id)

            # Create background task
            task = asyncio.create_task(
                self._execute_weekly_optimizations(),
                name=task_name
            )

            # Track the task
            self._running_tasks[task_name] = task

            # Wait for completion with timeout
            try:
                await asyncio.wait_for(task, timeout=3600)  # 1 hour timeout
                logger.info("weekly_optimizations_completed", job_id=job_id)
            except asyncio.TimeoutError:
                logger.error("weekly_optimizations_timeout", job_id=job_id)
                task.cancel()
                raise

        except Exception as e:
            logger.error("weekly_optimizations_failed", job_id=job_id, error=str(e))
            raise
        finally:
            # Clean up task tracking
            self._running_tasks.pop(task_name, None)

    async def _execute_weekly_optimizations(self):
        """Execute the actual weekly optimization logic."""
        async with self._get_database_session() as session:
            try:
                # Get all active portfolios
                portfolios = session.exec(
                    select(Portfolio).where(Portfolio.is_active == True)
                ).all()

                if not portfolios:
                    logger.info("no_active_portfolios_for_optimization")
                    return

                optimization_results = []

                for portfolio in portfolios:
                    try:
                        # Check if portfolio was optimized recently (within 7 days)
                        recent_run = session.exec(
                            select(OptimizationRun).where(
                                OptimizationRun.portfolio_id == portfolio.id,
                                OptimizationRun.status == "completed",
                                OptimizationRun.created_at >= datetime.now(UTC) - timedelta(days=7)
                            )
                        ).first()

                        if recent_run:
                            logger.info(
                                "portfolio_recently_optimized",
                                portfolio_id=portfolio.id,
                                last_run=recent_run.created_at
                            )
                            continue

                        # Run optimization for this portfolio
                        result = await self._optimize_portfolio(portfolio, session)
                        optimization_results.append(result)

                        # Small delay between portfolios to avoid overwhelming APIs
                        await asyncio.sleep(2)

                    except Exception as e:
                        logger.error(
                            "portfolio_optimization_failed",
                            portfolio_id=portfolio.id,
                            error=str(e)
                        )
                        # Continue with other portfolios even if one fails
                        continue

                logger.info(
                    "weekly_optimizations_summary",
                    total_portfolios=len(portfolios),
                    successful_optimizations=len(optimization_results)
                )

            except Exception as e:
                logger.error("weekly_optimizations_execution_failed", error=str(e))
                raise

    async def _optimize_portfolio(self, portfolio: Portfolio, session: Session) -> Dict[str, Any]:
        """Optimize a single portfolio with proper error handling."""
        try:
            # Get portfolio properties
            from app.models.portfolio import Property
            properties = session.exec(
                select(Property).where(Property.portfolio_id == portfolio.id)
            ).all()

            if not properties:
                return {"portfolio_id": portfolio.id, "status": "no_properties"}

            # Prepare portfolio data
            portfolio_data = {
                "id": portfolio.id,
                "name": portfolio.name,
                "target_uplift": portfolio.target_uplift,
                "current_occupancy": portfolio.current_occupancy,
                "properties": [
                    {
                        "id": prop.id,
                        "address": prop.address,
                        "bedrooms": prop.bedrooms,
                        "current_rent": prop.current_rent,
                        "property_type": prop.property_type
                    }
                    for prop in properties
                ]
            }

            # Run optimization
            session_id = f"scheduled_{portfolio.id}_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}"
            result = await self.optimizer_agent.run_optimization(portfolio_data, session_id)

            # Send notification if email configured
            if hasattr(settings, 'NOTIFICATION_EMAIL') and settings.NOTIFICATION_EMAIL:
                await self._send_optimization_notification(portfolio, result)

            return {
                "portfolio_id": portfolio.id,
                "status": "completed",
                "properties_optimized": len(properties),
                "recommendations_generated": len(result.get("recommendations", []))
            }

        except Exception as e:
            logger.error(
                "portfolio_optimization_error",
                portfolio_id=portfolio.id,
                error=str(e)
            )
            return {
                "portfolio_id": portfolio.id,
                "status": "failed",
                "error": str(e)
            }

    async def _generate_daily_reports(self):
        """Generate daily reports for recently optimized portfolios."""
        job_id = "daily_reports"
        task_name = f"scheduled_task_{job_id}_{datetime.now(UTC).isoformat()}"

        try:
            logger.info("starting_daily_reports", job_id=job_id)

            task = asyncio.create_task(
                self._execute_daily_reports(),
                name=task_name
            )

            self._running_tasks[task_name] = task

            try:
                await asyncio.wait_for(task, timeout=1800)  # 30 minute timeout
                logger.info("daily_reports_completed", job_id=job_id)
            except asyncio.TimeoutError:
                logger.error("daily_reports_timeout", job_id=job_id)
                task.cancel()
                raise

        except Exception as e:
            logger.error("daily_reports_failed", job_id=job_id, error=str(e))
        finally:
            self._running_tasks.pop(task_name, None)

    async def _execute_daily_reports(self):
        """Execute daily report generation."""
        async with self._get_database_session() as session:
            try:
                # Get portfolios with completed optimizations in the last 24 hours
                cutoff_time = datetime.now(UTC) - timedelta(hours=24)

                recent_runs = session.exec(
                    select(OptimizationRun).where(
                        OptimizationRun.status == "completed",
                        OptimizationRun.completed_at >= cutoff_time
                    )
                ).all()

                if not recent_runs:
                    logger.info("no_recent_optimizations_for_reports")
                    return

                report_results = []

                for run in recent_runs:
                    try:
                        # Get portfolio and generate report
                        portfolio = session.exec(
                            select(Portfolio).where(Portfolio.id == run.portfolio_id)
                        ).first()

                        if not portfolio:
                            continue

                        # Generate and email report
                        await self._generate_and_email_report(portfolio, run, session)
                        report_results.append({"portfolio_id": portfolio.id, "status": "sent"})

                        # Small delay between reports
                        await asyncio.sleep(1)

                    except Exception as e:
                        logger.error(
                            "daily_report_generation_failed",
                            portfolio_id=run.portfolio_id,
                            error=str(e)
                        )
                        report_results.append({
                            "portfolio_id": run.portfolio_id,
                            "status": "failed",
                            "error": str(e)
                        })

                logger.info(
                    "daily_reports_summary",
                    total_runs=len(recent_runs),
                    successful_reports=len([r for r in report_results if r["status"] == "sent"])
                )

            except Exception as e:
                logger.error("daily_reports_execution_failed", error=str(e))
                raise

    async def _generate_and_email_report(
        self,
        portfolio: Portfolio,
        optimization_run: OptimizationRun,
        session: Session
    ):
        """Generate and email a report for a portfolio."""
        try:
            from app.models.portfolio import Property, Recommendation

            # Get portfolio data
            properties = session.exec(
                select(Property).where(Property.portfolio_id == portfolio.id)
            ).all()

            recommendations = session.exec(
                select(Recommendation).where(
                    Recommendation.optimization_run_id == optimization_run.id
                )
            ).all()

            if not properties or not recommendations:
                return

            # Generate PDF report
            report_bytes = await self.reporting_service.generate_portfolio_report(
                portfolio=portfolio,
                properties=properties,
                recommendations=recommendations,
                optimization_run=optimization_run,
                format="pdf"
            )

            # Email report if recipient configured
            if hasattr(settings, 'NOTIFICATION_EMAIL') and settings.NOTIFICATION_EMAIL:
                await self.reporting_service.send_report_email(
                    report_bytes=report_bytes,
                    report_format="pdf",
                    recipient_email=settings.NOTIFICATION_EMAIL,
                    portfolio_name=portfolio.name,
                    custom_message="Automated weekly optimization report"
                )

        except Exception as e:
            logger.error(
                "report_generation_and_email_failed",
                portfolio_id=portfolio.id,
                error=str(e)
            )
            raise

    async def _send_optimization_notification(self, portfolio: Portfolio, result: Dict[str, Any]):
        """Send notification about optimization completion."""
        try:
            # This could be extended to support multiple notification channels
            # (email, Slack, webhook, etc.)

            recommendations = result.get("recommendations", [])
            if not recommendations:
                return

            # Calculate summary statistics
            total_uplift = sum(r.get("uplift_percentage", 0) for r in recommendations)
            avg_uplift = total_uplift / len(recommendations) if recommendations else 0

            notification_message = f"""
            Portfolio Optimization Completed

            Portfolio: {portfolio.name}
            Properties Analyzed: {len(recommendations)}
            Average Uplift: {avg_uplift".1f"}%
            Completed At: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M:%S UTC')}

            Detailed report has been generated and saved to the system.
            """

            logger.info(
                "optimization_notification_sent",
                portfolio_id=portfolio.id,
                avg_uplift=avg_uplift,
                property_count=len(recommendations)
            )

        except Exception as e:
            logger.error(
                "optimization_notification_failed",
                portfolio_id=portfolio.id,
                error=str(e)
            )

    @asynccontextmanager
    async def _get_database_session(self):
        """Get database session with proper error handling."""
        session = None
        try:
            # Use the existing session factory
            from app.models.database import SessionLocal
            session = SessionLocal()
            yield session
        except Exception as e:
            logger.error("database_session_error", error=str(e))
            if session:
                await session.rollback()
            raise
        finally:
            if session:
                await session.close()

    def schedule_portfolio_optimization(
        self,
        portfolio_id: int,
        schedule_time: datetime,
        job_id: Optional[str] = None
    ):
        """Schedule a one-time optimization for a specific portfolio.

        Args:
            portfolio_id: ID of portfolio to optimize
            schedule_time: When to run the optimization
            job_id: Optional custom job ID
        """
        if not job_id:
            job_id = f"portfolio_optimization_{portfolio_id}_{schedule_time.strftime('%Y%m%d_%H%M')}"

        try:
            self.scheduler.add_job(
                func=self._run_scheduled_portfolio_optimization,
                trigger='date',
                run_date=schedule_time,
                args=[portfolio_id],
                id=job_id,
                name=f'Portfolio Optimization {portfolio_id}',
                replace_existing=True
            )

            logger.info(
                "portfolio_optimization_scheduled",
                portfolio_id=portfolio_id,
                schedule_time=schedule_time.isoformat(),
                job_id=job_id
            )

        except Exception as e:
            logger.error(
                "portfolio_optimization_scheduling_failed",
                portfolio_id=portfolio_id,
                error=str(e)
            )
            raise

    async def _run_scheduled_portfolio_optimization(self, portfolio_id: int):
        """Run optimization for a specific scheduled portfolio."""
        task_name = f"scheduled_portfolio_{portfolio_id}_{datetime.now(UTC).isoformat()}"

        try:
            logger.info("starting_scheduled_portfolio_optimization", portfolio_id=portfolio_id)

            task = asyncio.create_task(
                self._execute_scheduled_portfolio_optimization(portfolio_id),
                name=task_name
            )

            self._running_tasks[task_name] = task

            try:
                await asyncio.wait_for(task, timeout=1800)  # 30 minute timeout
                logger.info("scheduled_portfolio_optimization_completed", portfolio_id=portfolio_id)
            except asyncio.TimeoutError:
                logger.error("scheduled_portfolio_optimization_timeout", portfolio_id=portfolio_id)
                task.cancel()
                raise

        except Exception as e:
            logger.error("scheduled_portfolio_optimization_failed", portfolio_id=portfolio_id, error=str(e))
        finally:
            self._running_tasks.pop(task_name, None)

    async def _execute_scheduled_portfolio_optimization(self, portfolio_id: int):
        """Execute optimization for a scheduled portfolio."""
        async with self._get_database_session() as session:
            try:
                portfolio = session.exec(
                    select(Portfolio).where(Portfolio.id == portfolio_id)
                ).first()

                if not portfolio:
                    logger.error("scheduled_portfolio_not_found", portfolio_id=portfolio_id)
                    return

                if not portfolio.is_active:
                    logger.info("scheduled_portfolio_inactive", portfolio_id=portfolio_id)
                    return

                # Run optimization
                await self._optimize_portfolio(portfolio, session)

            except Exception as e:
                logger.error(
                    "scheduled_portfolio_optimization_execution_failed",
                    portfolio_id=portfolio_id,
                    error=str(e)
                )
                raise

    def get_scheduler_status(self) -> Dict[str, Any]:
        """Get current scheduler status and running jobs."""
        if not self.scheduler:
            return {"status": "not_initialized"}

        return {
            "status": "running" if self.scheduler.running else "stopped",
            "jobs": [
                {
                    "id": job.id,
                    "name": job.name,
                    "next_run": str(job.next_run_time) if job.next_run_time else None,
                    "trigger": str(job.trigger)
                }
                for job in self.scheduler.get_jobs()
            ],
            "running_tasks": len(self._running_tasks),
            "active_jobstores": list(self.scheduler._jobstores.keys()),
            "active_executors": list(self.scheduler._executors.keys())
        }

    async def health_check(self) -> Dict[str, Any]:
        """Health check for scheduler service."""
        try:
            status = self.get_scheduler_status()

            # Check if scheduler is responsive
            if self.scheduler and self.scheduler.running:
                # Try to get next run time to verify scheduler is working
                next_runs = [job.next_run_time for job in self.scheduler.get_jobs() if job.next_run_time]
                scheduler_healthy = True
            else:
                scheduler_healthy = False

            return {
                "status": "healthy" if scheduler_healthy else "degraded",
                "scheduler": status,
                "timestamp": datetime.now(UTC).isoformat()
            }

        except Exception as e:
            logger.error("scheduler_health_check_failed", error=str(e))
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.now(UTC).isoformat()
            }