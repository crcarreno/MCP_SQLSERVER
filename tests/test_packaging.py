import re
import tomllib
from pathlib import Path

import mcp_sqlserver


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _load_pyproject():
    with (PROJECT_ROOT / "pyproject.toml").open("rb") as handle:
        return tomllib.load(handle)


def _dependency_name(requirement: str) -> str:
    return re.split(r"[<>=!~;\[\s]", requirement, maxsplit=1)[0]


def test_pyproject_name_version_script_and_python_requirement():
    data = _load_pyproject()
    project = data["project"]

    assert project["name"] == "mcp-sqlserver"
    assert "version" not in project
    assert project["dynamic"] == ["version"]
    assert project["requires-python"] == ">=3.10"

    assert data["project"]["scripts"]["mcp-sqlserver"] == "mcp_sqlserver.server:main"


def test_pyproject_direct_dependencies_are_exactly_the_expected_three():
    data = _load_pyproject()
    dependencies = data["project"]["dependencies"]

    names = [_dependency_name(dep) for dep in dependencies]

    assert len(dependencies) == 3
    assert set(names) == {"mcp", "pyodbc", "platformdirs"}


def test_package_version_is_dynamic_source_of_truth():
    assert mcp_sqlserver.__version__ == "1.2.0"
