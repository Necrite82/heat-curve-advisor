"""Fixtures for Home Assistant tests (run with -p pytest_homeassistant_custom_component)."""

import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/ in every test."""
    yield
