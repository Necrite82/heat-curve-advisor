"""Fixtures for Home Assistant tests (package pytest-homeassistant)."""

import pytest


@pytest.fixture(autouse=True)
def auto_recorder(recorder_mock):
    """Every test runs with a recorder; it must exist before hass."""
    yield
