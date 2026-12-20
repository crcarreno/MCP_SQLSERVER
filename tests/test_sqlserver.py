from pathlib import Path

import pytest

from mcp_sqlserver.services.ConfigManager import config_manager
from mcp_sqlserver.services.SqlServer import SqlServer


class FakeRow:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class FakeCursor:
    def __init__(
        self,
        fetchall_rows=None,
        fetchone_row=None,
        description=None,
        rowcount=-1,
        execute_error=None,
    ):
        self._fetchall_rows = list(fetchall_rows or [])
        self._fetchone_row = fetchone_row
        self.description = description or []
        self.rowcount = rowcount
        self.execute_error = execute_error
        self.executed = []
        self.closed = False

    def execute(self, sql, *params):
        self.executed.append((sql, params))
        if self.execute_error is not None:
            raise self.execute_error

    def fetchall(self):
        return list(self._fetchall_rows)

    def fetchone(self):
        return self._fetchone_row

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, cursor):
        self._cursor = cursor
        self.commits = 0
        self.rollbacks = 0
        self.closed = False

    def cursor(self):
        return self._cursor

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True


class DummyMigration:
    def __init__(self):
        self.calls = []

    def ensure_structure(self, database):
        self.calls.append(("ensure_structure", database))

    def save_current_object(self, database, object_type, object_name, definition, description):
        self.calls.append(
            ("save_current_object", database, object_type, object_name, definition, description)
        )

    def create_migration(self, database, object_type, object_name, definition):
        self.calls.append(("create_migration", database, object_type, object_name, definition))
        return Path("20261220_001_object.sql")

    def log_change(self, database, object_type, object_name, operation, description, migration):
        self.calls.append(
            ("log_change", database, object_type, object_name, operation, description, migration.name)
        )


@pytest.fixture
def db():
    return SqlServer()


def forbid_connect(monkeypatch, db):
    calls = []

    def fake_connect(database=None):
        calls.append(database)
        raise AssertionError("connect() must not be called when validation fails")

    monkeypatch.setattr(db, "connect", fake_connect)
    return calls


# ---------------------------------------------------------------------------
# execute_ddl
# ---------------------------------------------------------------------------

def test_execute_ddl_blocked_when_ddl_disabled(monkeypatch, db):
    config_manager.update(allow_ddl=False, sql_repository="C:/repo")
    calls = forbid_connect(monkeypatch, db)

    result = db.execute_ddl("DB", "CREATE PROCEDURE dbo.p AS SELECT 1", "desc")

    assert result["success"] is False
    assert "disabled" in result["error"].lower()
    assert calls == []


def test_execute_ddl_blocked_when_repository_empty(monkeypatch, db):
    config_manager.update(allow_ddl=True, sql_repository="")
    calls = forbid_connect(monkeypatch, db)

    result = db.execute_ddl("DB", "CREATE PROCEDURE dbo.p AS SELECT 1", "desc")

    assert result["success"] is False
    assert "sql_repository" in result["error"]
    assert calls == []


@pytest.mark.parametrize(
    "statement",
    [
        "DROP TABLE dbo.X",
        "drop procedure dbo.p",
        "CREATE TABLE dbo.X (id int); DROP TABLE dbo.Y",
        "ALTER TABLE dbo.X ADD c int; drop view dbo.V",
    ],
)
def test_execute_ddl_blocks_drop_always(monkeypatch, db, statement):
    config_manager.update(allow_ddl=True, sql_repository="C:/repo")
    calls = forbid_connect(monkeypatch, db)

    result = db.execute_ddl("DB", statement, "desc")

    assert result["success"] is False
    assert "DROP" in result["error"]
    assert calls == []


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT * FROM dbo.X",
        "INSERT INTO dbo.X VALUES (1)",
        "UPDATE dbo.X SET a = 1",
        "DELETE FROM dbo.X",
        "TRUNCATE TABLE dbo.X",
        "CREATE INDEX ix ON dbo.X(a)",
        "CREATE TRIGGER tr ON dbo.X AFTER INSERT AS SELECT 1",
        "EXEC sp_help",
        "CREATE OR ALTER PROCEDURE dbo.p AS SELECT 1",
        "ALTER DATABASE DB SET RECOVERY SIMPLE",
    ],
)
def test_execute_ddl_allows_only_create_alter_supported_objects(monkeypatch, db, statement):
    config_manager.update(allow_ddl=True, sql_repository="C:/repo")
    calls = forbid_connect(monkeypatch, db)

    result = db.execute_ddl("DB", statement, "desc")

    assert result["success"] is False
    assert "only create and alter" in result["error"].lower()
    assert calls == []


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE PROCEDURE dbo.p AS SELECT 1",
        "ALTER PROCEDURE p AS SELECT 1",
        "CREATE FUNCTION dbo.f() RETURNS int AS BEGIN RETURN 1 END",
        "ALTER FUNCTION f() RETURNS int AS BEGIN RETURN 1 END",
        "CREATE VIEW dbo.v AS SELECT 1 AS x",
        "ALTER VIEW v AS SELECT 1 AS x",
        "CREATE TABLE dbo.t (id int)",
        "ALTER TABLE dbo.t ADD c int",
    ],
)
def test_execute_ddl_accepts_supported_statements(monkeypatch, db, statement):
    """Supported statements pass validation and reach connect()."""
    config_manager.update(allow_ddl=True, sql_repository="C:/repo")
    calls = []
    cursor = FakeCursor(execute_error=RuntimeError("stop after connect"))
    connection = FakeConnection(cursor)

    def fake_connect(database=None):
        calls.append(database)
        return connection

    monkeypatch.setattr(db, "connect", fake_connect)

    result = db.execute_ddl("DB", statement, "desc")

    # The fake cursor fails to execute, but only after validation allowed it.
    assert calls == ["DB"]
    assert result["success"] is False
    assert result["error"] == "stop after connect"
    assert connection.rollbacks == 1
    assert cursor.closed is True
    assert connection.closed is True


def test_execute_ddl_success_executes_migration_flow(monkeypatch, db):
    config_manager.update(allow_ddl=True, sql_repository="C:/repo")
    cursor = FakeCursor()
    connection = FakeConnection(cursor)
    migration = DummyMigration()
    described = []

    monkeypatch.setattr(db, "connect", lambda database=None: connection)
    monkeypatch.setattr(db, "migration", migration)

    def fake_describe_procedure(database, procedure):
        described.append((database, procedure))
        return {"definition": "CREATE PROCEDURE dbo.p AS SELECT 1"}

    monkeypatch.setattr(db, "describe_procedure", fake_describe_procedure)
    statement = "CREATE PROCEDURE dbo.p AS SELECT 1"

    result = db.execute_ddl("DB", statement, "add p")

    assert result == {"success": True}
    assert cursor.executed == [(statement, ())]
    assert connection.commits == 1
    assert described == [("DB", "p")]
    assert migration.calls == [
        ("ensure_structure", "DB"),
        (
            "save_current_object",
            "DB",
            "PROCEDURE",
            "p",
            "CREATE PROCEDURE dbo.p AS SELECT 1",
            "add p",
        ),
        (
            "create_migration",
            "DB",
            "PROCEDURE",
            "p",
            "CREATE PROCEDURE dbo.p AS SELECT 1",
        ),
        (
            "log_change",
            "DB",
            "PROCEDURE",
            "p",
            "CREATE",
            "add p",
            "20261220_001_object.sql",
        ),
    ]
    assert cursor.closed is True
    assert connection.closed is True


# ---------------------------------------------------------------------------
# execute_dml
# ---------------------------------------------------------------------------

def test_execute_dml_blocked_when_dml_disabled(monkeypatch, db):
    config_manager.update(allow_dml=False)
    calls = forbid_connect(monkeypatch, db)

    result = db.execute_dml("DB", "INSERT INTO dbo.T VALUES (1)")

    assert result["success"] is False
    assert "disabled" in result["error"].lower()
    assert calls == []


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT * FROM dbo.T",
        "DROP TABLE dbo.T",
        "ALTER TABLE dbo.T ADD c int",
        "CREATE TABLE dbo.T (id int)",
        "TRUNCATE TABLE dbo.T",
        "EXEC sp_help",
        "WITH cte AS (SELECT 1 AS id) SELECT * FROM cte",
        "",
    ],
)
def test_execute_dml_allows_only_insert_update_delete(monkeypatch, db, statement):
    config_manager.update(allow_dml=True)
    calls = forbid_connect(monkeypatch, db)

    result = db.execute_dml("DB", statement)

    assert result["success"] is False
    assert "only insert, update and delete" in result["error"].lower()
    assert calls == []


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO dbo.T VALUES (1)",
        "  insert into dbo.T values (1)",
        "UPDATE dbo.T SET a = 1",
        "delete from dbo.T where id = 1",
    ],
)
def test_execute_dml_accepts_insert_update_delete(monkeypatch, db, statement):
    config_manager.update(allow_dml=True)
    cursor = FakeCursor(rowcount=2)
    connection = FakeConnection(cursor)
    monkeypatch.setattr(db, "connect", lambda database=None: connection)

    result = db.execute_dml("DB", statement)

    assert result == {"success": True, "affected_rows": 2}
    assert cursor.executed == [(statement, ())]
    assert connection.commits == 1
    assert cursor.closed is True
    assert connection.closed is True


def test_execute_dml_rolls_back_on_error(monkeypatch, db):
    config_manager.update(allow_dml=True)
    cursor = FakeCursor(execute_error=RuntimeError("constraint violation"))
    connection = FakeConnection(cursor)
    monkeypatch.setattr(db, "connect", lambda database=None: connection)

    result = db.execute_dml("DB", "DELETE FROM dbo.T")

    assert result == {"success": False, "error": "constraint violation"}
    assert connection.commits == 0
    assert connection.rollbacks == 1
    assert cursor.closed is True
    assert connection.closed is True


# ---------------------------------------------------------------------------
# execute_query
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("allow_ddl", [False, True])
@pytest.mark.parametrize("allow_dml", [False, True])
@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO dbo.T VALUES (1)",
        "insert into dbo.T values (1)",
        "UPDATE dbo.T SET a = 1",
        "DELETE FROM dbo.T",
        "DROP TABLE dbo.T",
        "ALTER TABLE dbo.T ADD c int",
        "CREATE TABLE dbo.T (id int)",
        "TRUNCATE TABLE dbo.T",
        "MERGE dbo.T AS t USING dbo.S AS s ON t.id = s.id WHEN MATCHED THEN DELETE;",
        "EXEC sp_help",
    ],
)
def test_execute_query_blocks_writes_even_when_policy_allows(
    monkeypatch, db, allow_ddl, allow_dml, statement
):
    config_manager.update(allow_ddl=allow_ddl, allow_dml=allow_dml)
    calls = forbid_connect(monkeypatch, db)

    with pytest.raises(Exception):
        db.execute_query("DB", statement)

    assert calls == []


@pytest.mark.parametrize("allow_ddl", [False, True])
@pytest.mark.parametrize("allow_dml", [False, True])
@pytest.mark.parametrize(
    "query",
    [
        "SELECT id, name FROM dbo.T",
        "  select 1 as x",
        "WITH cte AS (SELECT 1 AS id) SELECT id FROM cte",
    ],
)
def test_execute_query_allows_select_and_with(
    monkeypatch, db, allow_ddl, allow_dml, query
):
    config_manager.update(allow_ddl=allow_ddl, allow_dml=allow_dml)
    cursor = FakeCursor(
        fetchall_rows=[(1, "a"), (2, "b")],
        description=[("id",), ("name",)],
    )
    connection = FakeConnection(cursor)
    connected = []

    def fake_connect(database=None):
        connected.append(database)
        return connection

    monkeypatch.setattr(db, "connect", fake_connect)

    rows = db.execute_query("DB", query)

    assert connected == ["DB"]
    assert cursor.executed == [(query, ())]
    assert rows == [{"id": 1, "name": "a"}, {"id": 2, "name": "b"}]
    assert connection.closed is True


# ---------------------------------------------------------------------------
# find_relationships
# ---------------------------------------------------------------------------

def test_find_relationships_query_parameters_and_mapping(monkeypatch, db):
    cursor = FakeCursor(
        fetchall_rows=[
            FakeRow(
                ConstraintName="FK_Outgoing",
                ParentSchema="dbo",
                ParentTable="MyTable",
                ParentColumn="OtherId",
                ParentType="int",
                ReferencedSchema="dbo",
                ReferencedTable="Other",
                ReferencedColumn="Id",
                ReferencedType="int",
                DeleteAction="NO_ACTION",
                UpdateAction="CASCADE",
            ),
            FakeRow(
                ConstraintName="FK_Incoming",
                ParentSchema="sales",
                ParentTable="Orders",
                ParentColumn="MyId",
                ParentType="int",
                ReferencedSchema="dbo",
                ReferencedTable="mytable",
                ReferencedColumn="Id",
                ReferencedType="int",
                DeleteAction="CASCADE",
                UpdateAction="NO_ACTION",
            ),
        ]
    )
    connection = FakeConnection(cursor)
    connected = []

    def fake_connect(database=None):
        connected.append(database)
        return connection

    monkeypatch.setattr(db, "connect", fake_connect)

    result = db.find_relationships("MyDB", "MyTable")

    assert connected == ["MyDB"]
    assert len(cursor.executed) == 1
    sql_text, params = cursor.executed[0]
    assert sql_text.count("?") == 2
    assert params == ("MyTable", "MyTable")

    assert result == [
        {
            "constraint": "FK_Outgoing",
            "direction": "outgoing",
            "from_schema": "dbo",
            "from_table": "MyTable",
            "from_column": "OtherId",
            "to_schema": "dbo",
            "to_table": "Other",
            "to_column": "Id",
            "delete_action": "NO_ACTION",
            "update_action": "CASCADE",
        },
        {
            "constraint": "FK_Incoming",
            "direction": "incoming",
            "from_schema": "sales",
            "from_table": "Orders",
            "from_column": "MyId",
            "to_schema": "dbo",
            "to_table": "mytable",
            "to_column": "Id",
            "delete_action": "CASCADE",
            "update_action": "NO_ACTION",
        },
    ]
    assert connection.closed is True


def test_find_relationships_self_reference_is_outgoing(monkeypatch, db):
    cursor = FakeCursor(
        fetchall_rows=[
            FakeRow(
                ConstraintName="FK_Self",
                ParentSchema="dbo",
                ParentTable="MyTable",
                ParentColumn="ParentId",
                ParentType="int",
                ReferencedSchema="dbo",
                ReferencedTable="MyTable",
                ReferencedColumn="Id",
                ReferencedType="int",
                DeleteAction="NO_ACTION",
                UpdateAction="NO_ACTION",
            )
        ]
    )
    connection = FakeConnection(cursor)
    monkeypatch.setattr(db, "connect", lambda database=None: connection)

    result = db.find_relationships("MyDB", "mytable")

    assert result[0]["direction"] == "outgoing"
    assert cursor.executed[0][0].count("?") == 2
    assert cursor.executed[0][1] == ("mytable", "mytable")
    assert connection.closed is True
