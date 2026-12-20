import asyncio
import json

import pytest

from mcp_sqlserver import server
from mcp_sqlserver.services.ConfigManager import config_manager


EXPECTED_TOOL_NAMES = {
    "get_config",
    "set_config",
    "configure_connection",
    "test_connection",
    "ping",
    "list_databases",
    "list_tables",
    "describe_table",
    "list_procedures",
    "describe_procedure",
    "list_functions",
    "describe_function",
    "search_tables",
    "search_columns",
    "search_procedures",
    "search_text",
    "list_foreign_keys",
    "find_relationships",
    "execute_query",
    "execute_dml",
    "execute_ddl",
    "set_access_policy",
}


def call_mcp_tool(name, arguments):
    result = asyncio.run(server.mcp.call_tool(name, arguments))
    assert isinstance(result, list)
    assert len(result) == 1
    return json.loads(result[0].text)


# ---------------------------------------------------------------------------
# Tool registration
# ---------------------------------------------------------------------------

def test_fastmcp_registers_exactly_the_expected_tools():
    assert server.mcp.name == "mcp-sqlserver"

    tools = asyncio.run(server.mcp.list_tools())
    names = [tool.name for tool in tools]

    assert len(names) == 22
    assert len(set(names)) == 22
    assert set(names) == EXPECTED_TOOL_NAMES


# ---------------------------------------------------------------------------
# set_access_policy
# ---------------------------------------------------------------------------

def test_set_access_policy_via_mcp_call_tool_persists_partial_updates():
    payload = call_mcp_tool("set_access_policy", {"allow_ddl": True})
    assert payload == {
        "success": True,
        "message": "Access policy updated.",
        "access_policy": {"allow_ddl": True, "allow_dml": False},
    }
    assert config_manager.get_access_policy() == {"allow_ddl": True, "allow_dml": False}

    payload = call_mcp_tool("set_access_policy", {"allow_dml": True})
    assert payload["access_policy"] == {"allow_ddl": True, "allow_dml": True}

    payload = call_mcp_tool("set_access_policy", {"allow_ddl": False})
    assert payload["access_policy"] == {"allow_ddl": False, "allow_dml": True}
    assert config_manager.get_access_policy() == {"allow_ddl": False, "allow_dml": True}


def test_set_access_policy_direct_partial_updates():
    assert server.set_access_policy(allow_ddl=True)["access_policy"] == {
        "allow_ddl": True,
        "allow_dml": False,
    }
    assert server.set_access_policy(allow_dml=True)["access_policy"] == {
        "allow_ddl": True,
        "allow_dml": True,
    }
    assert server.set_access_policy(allow_dml=False)["access_policy"] == {
        "allow_ddl": True,
        "allow_dml": False,
    }


def test_set_access_policy_requires_at_least_one_flag():
    result = server.set_access_policy()

    assert result["success"] is False
    assert "allow_ddl" in result["error"]
    assert "allow_dml" in result["error"]
    assert config_manager.get_access_policy() == {"allow_ddl": False, "allow_dml": False}


@pytest.mark.parametrize(
    "kwargs",
    [
        {"allow_ddl": "yes"},
        {"allow_ddl": 1},
        {"allow_dml": "false"},
        {"allow_dml": 0},
        {"allow_ddl": True, "allow_dml": "nope"},
        {"allow_ddl": [], "allow_dml": True},
    ],
)
def test_set_access_policy_rejects_non_boolean_values(kwargs):
    result = server.set_access_policy(**kwargs)

    assert result["success"] is False
    assert "error" in result
    assert config_manager.get_access_policy() == {"allow_ddl": False, "allow_dml": False}


# ---------------------------------------------------------------------------
# Configuration tools
# ---------------------------------------------------------------------------

def test_get_config_masks_password():
    config_manager.update(server="SRV", password="s3cr3t")

    safe = server.get_config()

    assert safe["server"] == "SRV"
    assert safe["password"] == "********"
    assert config_manager.load()["password"] == "s3cr3t"


def test_get_config_keeps_empty_password_empty():
    safe = server.get_config()
    assert safe["password"] == ""


def test_set_config_masks_password_and_preserves_policy():
    server.set_access_policy(allow_ddl=True, allow_dml=True)

    result = server.set_config(
        server="HOST",
        port="1433",
        database="DB1",
        auth_type="sqlserver",
        username="sa",
        password="pw",
    )

    assert result["success"] is True
    assert result["config"]["password"] == "********"

    raw = config_manager.load()
    assert raw["server"] == "HOST"
    assert raw["port"] == "1433"
    assert raw["database"] == "DB1"
    assert raw["auth_type"] == "sqlserver"
    assert raw["username"] == "sa"
    assert raw["password"] == "pw"
    assert raw["allow_ddl"] is True
    assert raw["allow_dml"] is True

    # Partial update preserves previously set connection fields and policy.
    server.set_config(database="DB2")
    raw = config_manager.load()
    assert raw["server"] == "HOST"
    assert raw["password"] == "pw"
    assert raw["database"] == "DB2"
    assert raw["allow_ddl"] is True
    assert raw["allow_dml"] is True


def test_configure_connection_masks_password_and_preserves_policy():
    server.set_access_policy(allow_ddl=True, allow_dml=True)

    result = server.configure_connection(
        server="HOST",
        auth_type="sqlserver",
        database="DB",
        port="1433",
        driver="ODBC Driver 18 for SQL Server",
        username="sa",
        password="secret",
        trust_server_certificate=False,
        sql_repository="C:/repo",
    )

    assert result["success"] is True
    assert result["message"] == "Connection configured."
    assert result["config"]["password"] == "********"

    raw = config_manager.load()
    assert raw["server"] == "HOST"
    assert raw["auth_type"] == "sqlserver"
    assert raw["database"] == "DB"
    assert raw["port"] == "1433"
    assert raw["username"] == "sa"
    assert raw["password"] == "secret"
    assert raw["trust_server_certificate"] is False
    assert raw["sql_repository"] == "C:/repo"
    assert raw["allow_ddl"] is True
    assert raw["allow_dml"] is True


# ---------------------------------------------------------------------------
# execute_dml confirmation gate
# ---------------------------------------------------------------------------

def test_execute_dml_requires_confirmed_even_when_dml_allowed(monkeypatch):
    server.set_access_policy(allow_dml=True)
    calls = []

    def fake_execute_dml(database, query):
        calls.append((database, query))
        return {"success": True, "affected_rows": 1}

    monkeypatch.setattr(server.sql, "execute_dml", fake_execute_dml)

    result = server.execute_dml("DB", "DELETE FROM dbo.T", confirmed=False)
    assert result["success"] is False
    assert "confirmed" in result["error"]
    assert calls == []

    result = server.execute_dml("DB", "DELETE FROM dbo.T")
    assert result["success"] is False
    assert calls == []

    result = server.execute_dml("DB", "DELETE FROM dbo.T", confirmed=True)
    assert result == {"success": True, "affected_rows": 1}
    assert calls == [("DB", "DELETE FROM dbo.T")]


def test_execute_dml_via_mcp_defaults_confirmed_to_false(monkeypatch):
    server.set_access_policy(allow_dml=True)
    calls = []

    def fake_execute_dml(database, query):
        calls.append((database, query))
        return {"success": True}

    monkeypatch.setattr(server.sql, "execute_dml", fake_execute_dml)

    payload = call_mcp_tool(
        "execute_dml",
        {"database": "DB", "query": "DELETE FROM dbo.T"},
    )

    assert payload["success"] is False
    assert "confirmed" in payload["error"]
    assert calls == []


# ---------------------------------------------------------------------------
# main()
# ---------------------------------------------------------------------------

def test_main_runs_stdio_transport_and_writes_nothing_to_stdout(monkeypatch, capsys):
    calls = []

    def fake_run(*args, **kwargs):
        calls.append((args, kwargs))

    monkeypatch.setattr(server.mcp, "run", fake_run)

    server.main()

    captured = capsys.readouterr()
    assert calls == [((), {"transport": "stdio"})]
    assert captured.out == ""
