# backend/app/__init__.py

"""
App package initializer.

This makes the `app` folder a Python package so that
you can import modules like:

    from app.schema_fetcher import get_or_load_schema
    from app.groq_service import groq_service
    from app.interactive_executor import fetch_dax_from_api

"""

# Optionally, expose common utilities here
from .groq_service import groq_service
from .schema_fetcher import get_or_load_schema
from .fuzzy_matcher import find_closest_columns
from .groq_service import groq_service
