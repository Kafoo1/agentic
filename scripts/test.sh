#!/bin/bash

# Test runner script for the rent optimization platform

set -e

echo "🚀 Starting test suite..."

# Run unit tests
echo "📝 Running unit tests..."
python -m pytest tests/test_services/ -v --tb=short

# Run API integration tests
echo "🔗 Running API integration tests..."
python -m pytest tests/test_api/ -v --tb=short

# Run tests with coverage
echo "📊 Running tests with coverage..."
python -m pytest --cov=app --cov-report=html --cov-report=term-missing tests/

# Run specific test categories
echo "🏷️ Running tests by category..."
python -m pytest -m "unit" -v
python -m pytest -m "integration" -v
python -m pytest -m "api" -v

echo "✅ All tests completed successfully!"
echo "📊 Coverage report generated in htmlcov/index.html"