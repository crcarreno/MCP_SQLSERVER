import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

CONFIG_DIR_ENV_VAR = "MCP_SQLSERVER_CONFIG_DIR"

_SESSION_CONFIG_DIR = None
_PREVIOUS_ENV_VALUE = None
_ENV_WAS_SET = False


def pytest_configure(config):
    """
    Isolate MCP_SQLSERVER_CONFIG_DIR before any test module imports
    mcp_sqlserver (which creates the global ConfigManager at import time).
    """
    global _SESSION_CONFIG_DIR, _PREVIOUS_ENV_VALUE, _ENV_WAS_SET

    _ENV_WAS_SET = CONFIG_DIR_ENV_VAR in os.environ
    _PREVIOUS_ENV_VALUE = os.environ.get(CONFIG_DIR_ENV_VAR)
    _SESSION_CONFIG_DIR = tempfile.mkdtemp(prefix="mcp-sqlserver-pytest-")
    os.environ[CONFIG_DIR_ENV_VAR] = _SESSION_CONFIG_DIR


def pytest_unconfigure(config):
    global _SESSION_CONFIG_DIR

    if _ENV_WAS_SET:
        os.environ[CONFIG_DIR_ENV_VAR] = _PREVIOUS_ENV_VALUE
    else:
        os.environ.pop(CONFIG_DIR_ENV_VAR, None)

    if _SESSION_CONFIG_DIR:
        shutil.rmtree(_SESSION_CONFIG_DIR, ignore_errors=True)
        _SESSION_CONFIG_DIR = None


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    """
    Redirects the global config_manager to a clean per-test config.json so
    tests never read or write the real user configuration directory.
    """
    from mcp_sqlserver.services.ConfigManager import ConfigManager, config_manager

    config_path = tmp_path / "config.json"
    monkeypatch.setattr(config_manager, "path", config_path)

    # Start every test from a clean default configuration.
    if config_path.exists():
        config_path.unlink()
    ConfigManager(config_path)

    config_module = sys.modules.get("mcp_sqlserver.config")
    if config_module is not None:
        config_module.refresh()

    yield config_path
