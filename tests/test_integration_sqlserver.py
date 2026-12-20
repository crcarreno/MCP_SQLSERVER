import json
import os
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_dotenv() -> None:
    """Loads repo .env (local, gitignored) for integration test settings."""
    env_file = REPO_ROOT / ".env"
    if not env_file.exists():
        return

    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


_load_dotenv()


def _env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _admin_connect(settings, database: str = "master"):
    import pyodbc

    port = settings["port"]
    server = f"{settings['server']},{port}" if port else settings["server"]
    connection_string = (
        f"DRIVER={{{settings['driver']}}};"
        f"SERVER={server};"
        f"DATABASE={database};"
        f"UID={settings['username']};"
        f"PWD={settings['password']};"
        "TrustServerCertificate=yes"
    )
    return pyodbc.connect(connection_string, autocommit=True, timeout=30)


@pytest.fixture(scope="session")
def integration_settings():
    if not _env_flag("MCP_SQLSERVER_RUN_INTEGRATION"):
        pytest.skip(
            "Integration tests disabled. Set MCP_SQLSERVER_RUN_INTEGRATION=1 "
            "and start the SQL Server container with 'docker compose up -d'."
        )

    import pyodbc

    password = (
        os.environ.get("MCP_SQLSERVER_TEST_SA_PASSWORD")
        or os.environ.get("MSSQL_SA_PASSWORD")
        or ""
    )
    if not password:
        pytest.fail(
            "MSSQL_SA_PASSWORD or MCP_SQLSERVER_TEST_SA_PASSWORD must be set "
            "for integration tests."
        )

    settings = {
        "server": os.environ.get("MCP_SQLSERVER_TEST_SERVER", "127.0.0.1"),
        "port": os.environ.get(
            "MCP_SQLSERVER_TEST_PORT",
            os.environ.get("MSSQL_PORT", "14333"),
        ),
        "driver": os.environ.get(
            "MCP_SQLSERVER_TEST_DRIVER",
            "ODBC Driver 18 for SQL Server",
        ),
        "username": "sa",
        "password": password,
    }

    installed_drivers = pyodbc.drivers()
    if settings["driver"] not in installed_drivers:
        pytest.fail(
            f"ODBC driver {settings['driver']!r} is not installed. "
            f"Installed drivers: {installed_drivers}"
        )

    return settings


@pytest.fixture
def test_database(integration_settings):
    database_name = f"McpSqlServerIT_{uuid.uuid4().hex[:12]}"

    admin = _admin_connect(integration_settings)
    try:
        admin.cursor().execute(f"CREATE DATABASE [{database_name}]")
    finally:
        admin.close()

    try:
        yield database_name
    finally:
        admin = _admin_connect(integration_settings)
        try:
            cursor = admin.cursor()
            cursor.execute(
                f"IF DB_ID(N'{database_name}') IS NOT NULL "
                "BEGIN "
                f"ALTER DATABASE [{database_name}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; "
                f"DROP DATABASE [{database_name}]; "
                "END"
            )
        finally:
            admin.close()


@pytest.fixture
def configured_mcp(integration_settings, test_database, isolated_config, tmp_path):
    from mcp_sqlserver import server as mcp_server

    repository = tmp_path / "sql_repository"
    repository.mkdir()

    result = mcp_server.configure_connection(
        server=integration_settings["server"],
        auth_type="sqlserver",
        database=test_database,
        port=integration_settings["port"],
        driver=integration_settings["driver"],
        username=integration_settings["username"],
        password=integration_settings["password"],
        trust_server_certificate=True,
        sql_repository=str(repository),
    )
    assert result["success"] is True
    assert result["config"]["password"] == "********"

    return SimpleNamespace(
        server=mcp_server,
        settings=integration_settings,
        database=test_database,
        repository=repository,
        config_path=isolated_config,
    )


def _seed_exploration_objects(settings, database):
    admin = _admin_connect(settings, database)
    try:
        cursor = admin.cursor()
        cursor.execute(
            "CREATE TABLE dbo.ParentTable ("
            "Id INT NOT NULL PRIMARY KEY, "
            "Name NVARCHAR(100) NOT NULL)"
        )
        cursor.execute(
            "CREATE TABLE dbo.ChildTable ("
            "Id INT NOT NULL PRIMARY KEY, "
            "ParentId INT NULL, "
            "CONSTRAINT FK_ChildTable_ParentTable FOREIGN KEY (ParentId) "
            "REFERENCES dbo.ParentTable(Id))"
        )
        cursor.execute(
            "INSERT INTO dbo.ParentTable (Id, Name) VALUES (1, N'Alpha')"
        )
        cursor.execute(
            "CREATE PROCEDURE dbo.McpITProc @Id INT AS "
            "BEGIN SET NOCOUNT ON; SELECT Id, Name FROM dbo.ParentTable WHERE Id = @Id; END"
        )
        cursor.execute(
            "CREATE FUNCTION dbo.McpITFn (@Id INT) RETURNS INT AS "
            "BEGIN RETURN @Id + 1; END"
        )
    finally:
        admin.close()


def test_connection_exploration_queries_and_relationships(configured_mcp):
    mcp = configured_mcp.server
    settings = configured_mcp.settings
    database = configured_mcp.database

    _seed_exploration_objects(settings, database)

    assert mcp.ping()["success"] is True
    connection_result = mcp.test_connection(database)
    assert connection_result["success"] is True
    assert connection_result["server"]

    config = mcp.get_config()
    assert config["password"] == "********"
    assert config["allow_ddl"] is False
    assert config["allow_dml"] is False

    database_names = {item["name"] for item in mcp.list_databases()}
    assert {"master", database} <= database_names

    table_names = {item["table"] for item in mcp.list_tables(database)}
    assert {"ParentTable", "ChildTable"} <= table_names

    child_columns = {
        column["name"]: column
        for column in mcp.describe_table(database, "ChildTable")
    }
    assert set(child_columns) == {"Id", "ParentId"}
    assert child_columns["ParentId"]["nullable"] is True
    assert child_columns["Id"]["nullable"] is False

    procedure_names = {item["procedure"] for item in mcp.list_procedures(database)}
    assert "McpITProc" in procedure_names
    procedure = mcp.describe_procedure(database, "McpITProc")
    assert procedure["procedure"] == "McpITProc"
    assert any(parameter["name"] == "@Id" for parameter in procedure["parameters"])
    assert "CREATE PROCEDURE" in procedure["definition"]

    function_names = {item["function"] for item in mcp.list_functions(database)}
    assert "McpITFn" in function_names
    function = mcp.describe_function(database, "McpITFn")
    assert function["function"] == "McpITFn"
    assert any(parameter["name"] == "@Id" for parameter in function["parameters"])
    assert "FUNCTION" in function["definition"]

    assert any(
        item["table"] == "ChildTable"
        for item in mcp.search_tables(database, "Child")
    )
    assert any(
        item["column"] == "ParentId"
        for item in mcp.search_columns(database, "Parent")
    )
    assert any(
        item["procedure"] == "McpITProc"
        for item in mcp.search_procedures(database, "ITProc")
    )
    assert any(
        item["name"] == "McpITProc"
        for item in mcp.search_text(database, "ParentTable")
    )

    foreign_keys = mcp.list_foreign_keys(database)
    matching_fk = [
        item for item in foreign_keys
        if item["constraint"] == "FK_ChildTable_ParentTable"
    ]
    assert len(matching_fk) == 1
    assert matching_fk[0]["parent_table"] == "ChildTable"
    assert matching_fk[0]["referenced_table"] == "ParentTable"

    outgoing = mcp.find_relationships(database, "ChildTable")
    assert any(
        item["direction"] == "outgoing"
        and item["from_table"] == "ChildTable"
        and item["to_table"] == "ParentTable"
        for item in outgoing
    )

    incoming = mcp.find_relationships(database, "ParentTable")
    assert any(
        item["direction"] == "incoming"
        and item["from_table"] == "ChildTable"
        and item["to_table"] == "ParentTable"
        for item in incoming
    )

    rows = mcp.execute_query(
        database,
        "SELECT Id, Name FROM dbo.ParentTable ORDER BY Id",
    )
    assert rows == [{"Id": 1, "Name": "Alpha"}]

    cte_rows = mcp.execute_query(
        database,
        "WITH cte AS (SELECT Id FROM dbo.ParentTable) "
        "SELECT COUNT(*) AS Total FROM cte",
    )
    assert cte_rows == [{"Total": 1}]

    with pytest.raises(Exception, match="Operation not allowed"):
        mcp.execute_query(
            database,
            "UPDATE dbo.ParentTable SET Name = N'Changed' WHERE Id = 1",
        )


def test_access_policy_ddl_dml_and_migrations(configured_mcp):
    mcp = configured_mcp.server
    database = configured_mcp.database
    repository = configured_mcp.repository
    config_path = configured_mcp.config_path

    assert mcp.get_config()["allow_ddl"] is False
    assert mcp.get_config()["allow_dml"] is False

    create_table_sql = (
        "CREATE TABLE dbo.McpItems ("
        "Id INT NOT NULL PRIMARY KEY, "
        "Name NVARCHAR(100) NOT NULL)"
    )

    blocked_ddl = mcp.execute_ddl(database, create_table_sql, "Blocked create table")
    assert blocked_ddl["success"] is False
    assert "disabled" in blocked_ddl["error"].lower()
    assert all(
        item["table"] != "McpItems"
        for item in mcp.list_tables(database)
    )

    blocked_dml = mcp.execute_dml(
        database,
        "INSERT INTO dbo.McpItems (Id, Name) VALUES (1, N'One')",
        confirmed=True,
    )
    assert blocked_dml["success"] is False
    assert "disabled" in blocked_dml["error"].lower()

    policy_result = mcp.set_access_policy(allow_ddl=True)
    assert policy_result == {
        "success": True,
        "message": "Access policy updated.",
        "access_policy": {"allow_ddl": True, "allow_dml": False},
    }
    saved_config = json.loads(config_path.read_text(encoding="utf-8"))
    assert saved_config["allow_ddl"] is True
    assert saved_config["allow_dml"] is False

    mcp.set_config(sql_repository="")
    no_repository_result = mcp.execute_ddl(
        database,
        create_table_sql,
        "Create without repository",
    )
    assert no_repository_result["success"] is False
    assert "sql_repository is not configured" in no_repository_result["error"]
    assert all(
        item["table"] != "McpItems"
        for item in mcp.list_tables(database)
    )

    mcp.set_config(sql_repository=str(repository))
    assert mcp.get_config()["allow_ddl"] is True

    table_result = mcp.execute_ddl(
        database,
        create_table_sql,
        "Create McpItems table",
    )
    assert table_result == {"success": True}

    table_current = repository / database / "Tables" / "McpItems" / "Current.sql"
    assert table_current.exists()
    table_current_content = table_current.read_text(encoding="utf-8")
    assert "CREATE TABLE [dbo].[McpItems]" in table_current_content
    assert "HISTORY" in table_current_content
    assert "Create McpItems table" in table_current_content

    table_migrations = sorted(
        (repository / database / "Migrations" / "Tables").glob("*_McpItems.sql")
    )
    assert len(table_migrations) == 1
    assert "CREATE TABLE [dbo].[McpItems]" in table_migrations[0].read_text(encoding="utf-8")

    procedure_result = mcp.execute_ddl(
        database,
        "CREATE PROCEDURE dbo.McpITItemsProc @Id INT AS "
        "BEGIN SET NOCOUNT ON; SELECT Id, Name FROM dbo.McpItems WHERE Id = @Id; END",
        "Create item procedure",
    )
    assert procedure_result == {"success": True}

    procedure_alter_result = mcp.execute_ddl(
        database,
        "ALTER PROCEDURE dbo.McpITItemsProc @Id INT AS "
        "BEGIN SET NOCOUNT ON; SELECT Name FROM dbo.McpItems WHERE Id = @Id; END",
        "Update item procedure",
    )
    assert procedure_alter_result == {"success": True}

    procedure_current = (
        repository / database / "Procedures" / "McpITItemsProc" / "Current.sql"
    )
    assert procedure_current.exists()
    procedure_current_content = procedure_current.read_text(encoding="utf-8")
    assert "SELECT Name FROM dbo.McpItems" in procedure_current_content
    assert "SELECT Id, Name FROM dbo.McpItems" not in procedure_current_content
    assert "HISTORY" in procedure_current_content
    assert "Version : 2" in procedure_current_content
    assert "Version : 1" in procedure_current_content
    assert len(
        list((repository / database / "Migrations" / "Procedures").glob("*_McpITItemsProc.sql"))
    ) == 2

    function_result = mcp.execute_ddl(
        database,
        "CREATE FUNCTION dbo.McpITItemsFn (@Id INT) RETURNS INT AS "
        "BEGIN RETURN @Id * 2; END",
        "Create item function",
    )
    assert function_result == {"success": True}
    assert (
        repository / database / "Functions" / "McpITItemsFn" / "Current.sql"
    ).exists()

    log_file = repository / database / "Logs" / "Changes.jsonl"
    assert log_file.exists()
    log_records = [
        json.loads(line)
        for line in log_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert any(
        record["object"] == "McpItems"
        and record["objectType"] == "TABLE"
        and record["operation"] == "CREATE"
        for record in log_records
    )
    assert any(
        record["object"] == "McpITItemsProc"
        and record["operation"] == "ALTER"
        for record in log_records
    )

    drop_result = mcp.execute_ddl(
        database,
        "DROP TABLE dbo.McpItems",
        "Drop should be blocked",
    )
    assert drop_result["success"] is False
    assert "DROP is not allowed" in drop_result["error"]
    assert any(
        item["table"] == "McpItems"
        for item in mcp.list_tables(database)
    )

    invalid_ddl_result = mcp.execute_ddl(database, "SELECT 1", "Not DDL")
    assert invalid_ddl_result["success"] is False
    assert "Only CREATE and ALTER" in invalid_ddl_result["error"]

    still_blocked_dml = mcp.execute_dml(
        database,
        "INSERT INTO dbo.McpItems (Id, Name) VALUES (1, N'One')",
        confirmed=True,
    )
    assert still_blocked_dml["success"] is False
    assert "disabled" in still_blocked_dml["error"].lower()

    assert mcp.set_access_policy(allow_dml=True)["access_policy"] == {
        "allow_ddl": True,
        "allow_dml": True,
    }

    unconfirmed_dml = mcp.execute_dml(
        database,
        "INSERT INTO dbo.McpItems (Id, Name) VALUES (1, N'One')",
        confirmed=False,
    )
    assert unconfirmed_dml["success"] is False
    assert "Unconfirmed" in unconfirmed_dml["error"]

    inserted = mcp.execute_dml(
        database,
        "INSERT INTO dbo.McpItems (Id, Name) VALUES (1, N'One')",
        confirmed=True,
    )
    assert inserted == {"success": True, "affected_rows": 1}

    updated = mcp.execute_dml(
        database,
        "UPDATE dbo.McpItems SET Name = N'Updated' WHERE Id = 1",
        confirmed=True,
    )
    assert updated == {"success": True, "affected_rows": 1}

    assert mcp.execute_query(
        database,
        "SELECT Id, Name FROM dbo.McpItems",
    ) == [{"Id": 1, "Name": "Updated"}]

    invalid_dml = mcp.execute_dml(
        database,
        "SELECT Id FROM dbo.McpItems",
        confirmed=True,
    )
    assert invalid_dml["success"] is False
    assert "Only INSERT, UPDATE and DELETE" in invalid_dml["error"]

    with pytest.raises(Exception, match="Operation not allowed"):
        mcp.execute_query(
            database,
            "INSERT INTO dbo.McpItems (Id, Name) VALUES (2, N'Two')",
        )

    deleted = mcp.execute_dml(
        database,
        "DELETE FROM dbo.McpItems WHERE Id = 1",
        confirmed=True,
    )
    assert deleted == {"success": True, "affected_rows": 1}
    assert mcp.execute_query(
        database,
        "SELECT COUNT(*) AS Total FROM dbo.McpItems",
    ) == [{"Total": 0}]

    locked_again = mcp.set_access_policy(allow_ddl=False, allow_dml=False)
    assert locked_again["access_policy"] == {
        "allow_ddl": False,
        "allow_dml": False,
    }
    final_config = mcp.get_config()
    assert final_config["allow_ddl"] is False
    assert final_config["allow_dml"] is False
    assert final_config["password"] == "********"
