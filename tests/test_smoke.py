import importlib

import pytest

SUBPACKAGES = ["backends", "models", "collector", "host", "api", "web"]


@pytest.mark.unit
def test_package_imports():
    importlib.import_module("ntp_status_page")


@pytest.mark.unit
@pytest.mark.parametrize("name", SUBPACKAGES)
def test_subpackage_imports(name):
    importlib.import_module(f"ntp_status_page.{name}")
