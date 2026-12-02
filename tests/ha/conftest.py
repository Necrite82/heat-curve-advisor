"""Fixtures for Home Assistant tests (run with -p pytest_homeassistant_custom_component)."""

import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """Recorder first (it must exist before hass), then load custom_components/."""
    yield
