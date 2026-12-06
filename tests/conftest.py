"""Test configuration: make `custom_components` importable."""

import importlib.util
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if importlib.util.find_spec("pytest_homeassistant_custom_component"):
    pytest_plugins = "pytest_homeassistant_custom_component"

    @pytest.fixture(autouse=True)
    def auto_enable_custom_integrations(enable_custom_integrations):
        """Allow loading custom integrations in every test."""
        yield
