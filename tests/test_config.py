import json
from pathlib import Path

import pytest
from platformdirs import user_config_dir

from mcp_sqlserver.services.ConfigManager import (
    ConfigManager,
    CONFIG_DIR_ENV_VAR,
    config_manager,
    get_default_config_path,
)
from mcp_sqlserver.services.MigrationServices import MigrationService


# ---------------------------------------------------------------------------
# Config path resolution
# ---------------------------------------------------------------------------

def test_default_config_path_uses_platformdirs(monkeypatch):
    monkeypatch.delenv(CONFIG_DIR_ENV_VAR, raising=False)

    expected = Path(user_config_dir("mcp-sqlserver", appauthor=False, roaming=True)) / "config.json"

    assert get_default_config_path() == expected


def test_default_config_path_env_override(monkeypatch, tmp_path):
    override = tmp_path / "custom-config"
    monkeypatch.setenv(CONFIG_DIR_ENV_VAR, str(override))

    assert get_default_config_path() == override / "config.json"


def test_default_config_path_ignores_blank_env_override(monkeypatch):
    monkeypatch.setenv(CONFIG_DIR_ENV_VAR, "   ")

    expected = Path(user_config_dir("mcp-sqlserver", appauthor=False, roaming=True)) / "config.json"
    assert get_default_config_path() == expected


def test_constructor_without_path_uses_env_override(monkeypatch, tmp_path):
    override = tmp_path / "override-dir"
    monkeypatch.setenv(CONFIG_DIR_ENV_VAR, str(override))

    manager = ConfigManager()

    assert manager.path == override / "config.json"
    assert manager.path.exists()


# ---------------------------------------------------------------------------
# Defaults, creation and persistence
# ---------------------------------------------------------------------------

def test_default_config_contract():
    assert ConfigManager.DEFAULT_CONFIG == {
        "server": "",
        "port": "",
        "database": "",
        "driver": "ODBC Driver 18 for SQL Server",
        "auth_type": "windows",
        "username": "",
        "password": "",
        "trust_server_certificate": True,
        "sql_repository": "",
        "allow_ddl": False,
        "allow_dml": False,
    }


def test_creates_directory_and_default_file(tmp_path):
    config_path = tmp_path / "nested" / "dir" / "config.json"
    assert not config_path.parent.exists()

    manager = ConfigManager(str(config_path))

    assert config_path.exists()
    data = json.loads(config_path.read_text(encoding="utf-8"))
    assert data == ConfigManager.DEFAULT_CONFIG
    assert manager.load() == ConfigManager.DEFAULT_CONFIG
    # No temporary files left behind by the atomic write.
    assert [p.name for p in config_path.parent.iterdir()] == ["config.json"]


def test_save_merges_partial_config_with_defaults(tmp_path):
    config_path = tmp_path / "config.json"
    manager = ConfigManager(str(config_path))

    manager.save({"server": "SRV"})

    data = json.loads(config_path.read_text(encoding="utf-8"))
    assert data["server"] == "SRV"
    assert data["auth_type"] == "windows"
    assert data["allow_ddl"] is False
    assert data["allow_dml"] is False
    assert set(data) == set(ConfigManager.DEFAULT_CONFIG)


def test_load_legacy_json_without_access_flags(tmp_path):
    config_path = tmp_path / "config.json"
    legacy = {
        "server": "LEGACY\\SQL",
        "port": "1433",
        "database": "OldDB",
        "driver": "ODBC Driver 17 for SQL Server",
        "auth_type": "sqlserver",
        "username": "sa",
        "password": "secret",
        "trust_server_certificate": False,
        "sql_repository": "C:/repo",
    }
    config_path.write_text(json.dumps(legacy), encoding="utf-8")

    manager = ConfigManager(str(config_path))
    loaded = manager.load()

    assert loaded["server"] == "LEGACY\\SQL"
    assert loaded["database"] == "OldDB"
    assert loaded["password"] == "secret"
    assert loaded["allow_ddl"] is False
    assert loaded["allow_dml"] is False
    assert manager.get_access_policy() == {"allow_ddl": False, "allow_dml": False}


@pytest.mark.parametrize("content", ["", "{not json", "[]", "null", '"text"'])
def test_load_corrupt_or_non_object_json_falls_back_to_defaults(tmp_path, content):
    config_path = tmp_path / "config.json"
    config_path.write_text(content, encoding="utf-8")

    manager = ConfigManager(str(config_path))

    assert manager.load() == ConfigManager.DEFAULT_CONFIG


def test_update_persists_and_preserves_unrelated_fields(tmp_path):
    config_path = tmp_path / "config.json"
    manager = ConfigManager(str(config_path))

    returned = manager.update(server="SRV", port="1433", password="secret")
    manager.update(database="DB1")

    reloaded = ConfigManager(str(config_path)).load()
    assert returned["server"] == "SRV"
    assert reloaded == {
        **ConfigManager.DEFAULT_CONFIG,
        "server": "SRV",
        "port": "1433",
        "password": "secret",
        "database": "DB1",
    }


def test_save_is_atomic_on_replace_failure(tmp_path, monkeypatch):
    config_path = tmp_path / "config.json"
    manager = ConfigManager(str(config_path))
    manager.update(server="OLD")

    def failing_replace(src, dst):
        raise OSError("simulated replace failure")

    monkeypatch.setattr(
        "mcp_sqlserver.services.ConfigManager.os.replace",
        failing_replace,
    )

    with pytest.raises(OSError, match="simulated replace failure"):
        manager.save({"server": "NEW"})

    # Original file remains intact and the temporary file is cleaned up.
    assert json.loads(config_path.read_text(encoding="utf-8"))["server"] == "OLD"
    assert [p.name for p in config_path.parent.iterdir()] == ["config.json"]


@pytest.mark.skipif(
    __import__("os").name != "posix",
    reason="POSIX file modes are not enforced on Windows",
)
def test_posix_permissions_are_best_effort(tmp_path):
    config_path = tmp_path / "private" / "config.json"
    ConfigManager(str(config_path))

    assert (config_path.stat().st_mode & 0o777) == 0o600
    assert (config_path.parent.stat().st_mode & 0o777) == 0o700


def test_auth_type_validation_on_save(tmp_path):
    config_path = tmp_path / "config.json"
    manager = ConfigManager(str(config_path))

    manager.update(auth_type="sqlserver")
    assert manager.load()["auth_type"] == "sqlserver"

    manager.update(auth_type="invalid")
    assert manager.load()["auth_type"] == "windows"


def test_getters_reflect_persisted_values(tmp_path):
    config_path = tmp_path / "config.json"
    manager = ConfigManager(str(config_path))

    assert manager.get_server() == ""
    assert manager.get_driver() == "ODBC Driver 18 for SQL Server"
    assert manager.get_sql_repository() == ""

    manager.update(server="SRV", driver="Driver X", sql_repository="C:/repo")

    assert manager.get_server() == "SRV"
    assert manager.get_driver() == "Driver X"
    assert manager.get_sql_repository() == "C:/repo"


# ---------------------------------------------------------------------------
# Safe config and connection string
# ---------------------------------------------------------------------------

def test_safe_config_masks_only_non_empty_password():
    config_manager.update(password="s3cr3t")

    safe = config_manager.get_safe_config()
    assert safe["password"] == "********"
    assert config_manager.load()["password"] == "s3cr3t"


def test_safe_config_keeps_empty_password_empty():
    safe = config_manager.get_safe_config()
    assert safe["password"] == ""


def test_build_connection_string_windows_auth():
    config_manager.update(
        server="SRV",
        port="1433",
        database="MyDB",
        driver="ODBC Driver 18 for SQL Server",
        auth_type="windows",
        username="ignored",
        password="ignored",
        trust_server_certificate=True,
    )

    conn_str = config_manager.build_connection_string()

    assert conn_str == (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        "SERVER=SRV,1433;"
        "DATABASE=MyDB;"
        "Trusted_Connection=yes;"
        "TrustServerCertificate=yes"
    )
    assert "UID=" not in conn_str
    assert "PWD=" not in conn_str


def test_build_connection_string_database_override_and_master_fallback():
    config_manager.update(server="SRV", database="DefaultDB", auth_type="windows")

    assert ";DATABASE=OverrideDB;" in config_manager.build_connection_string("OverrideDB")
    assert ";DATABASE=DefaultDB;" in config_manager.build_connection_string()

    config_manager.update(database="")
    assert ";DATABASE=master;" in config_manager.build_connection_string()


def test_build_connection_string_sqlserver_auth_without_port_or_trust_cert():
    config_manager.update(
        server="SRV",
        port="",
        database="DB",
        driver="ODBC Driver 18 for SQL Server",
        auth_type="sqlserver",
        username="sa",
        password="pw",
        trust_server_certificate=False,
    )

    conn_str = config_manager.build_connection_string()

    assert conn_str == (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        "SERVER=SRV;"
        "DATABASE=DB;"
        "UID=sa;"
        "PWD=pw"
    )
    assert "Trusted_Connection" not in conn_str
    assert "TrustServerCertificate" not in conn_str


@pytest.mark.parametrize(
    "config",
    [
        {"server": ""},
        {"server": "SRV", "auth_type": "sqlserver", "username": ""},
    ],
)
def test_build_connection_string_raises_when_not_configured(config):
    config_manager.update(**config)

    with pytest.raises(Exception, match="not configured"):
        config_manager.build_connection_string()


# ---------------------------------------------------------------------------
# Access policy
# ---------------------------------------------------------------------------

def test_access_policy_defaults_to_false():
    assert config_manager.get_access_policy() == {"allow_ddl": False, "allow_dml": False}
    assert config_manager.is_ddl_allowed() is False
    assert config_manager.is_dml_allowed() is False


@pytest.mark.parametrize("raw_value", [1, 0, "true", "yes", [True], {"a": True}, None])
def test_access_policy_requires_strict_boolean_true(tmp_path, raw_value):
    config_path = tmp_path / "config.json"
    manager = ConfigManager(str(config_path))
    config_path.write_text(
        json.dumps({"allow_ddl": raw_value, "allow_dml": raw_value}),
        encoding="utf-8",
    )

    policy = manager.get_access_policy()

    assert policy == {"allow_ddl": False, "allow_dml": False}
    assert manager.is_ddl_allowed() is False
    assert manager.is_dml_allowed() is False


def test_access_policy_strict_true_enables_flags(tmp_path):
    config_path = tmp_path / "config.json"
    manager = ConfigManager(str(config_path))
    manager.update_access_policy(allow_ddl=True, allow_dml=True)

    assert manager.get_access_policy() == {"allow_ddl": True, "allow_dml": True}
    assert manager.is_ddl_allowed() is True
    assert manager.is_dml_allowed() is True


def test_update_access_policy_requires_at_least_one_flag():
    before = config_manager.load()

    with pytest.raises(ValueError):
        config_manager.update_access_policy()

    assert config_manager.load() == before


@pytest.mark.parametrize("value", [1, 0, "True", "false", [], {}, 1.0])
@pytest.mark.parametrize("flag", ["allow_ddl", "allow_dml"])
def test_update_access_policy_rejects_non_bool(flag, value):
    before = config_manager.load()

    with pytest.raises(TypeError):
        config_manager.update_access_policy(**{flag: value})

    assert config_manager.load() == before


def test_update_access_policy_rejects_non_bool_without_partial_write():
    before = config_manager.load()

    with pytest.raises(TypeError):
        config_manager.update_access_policy(allow_ddl=True, allow_dml="yes")

    assert config_manager.load() == before
    assert config_manager.get_access_policy() == {"allow_ddl": False, "allow_dml": False}


def test_update_access_policy_partial_update_preserves_other_flag_and_persists(tmp_path):
    config_path = tmp_path / "config.json"
    manager = ConfigManager(str(config_path))

    assert manager.update_access_policy(allow_ddl=True) == {
        "allow_ddl": True,
        "allow_dml": False,
    }
    assert manager.update_access_policy(allow_dml=True) == {
        "allow_ddl": True,
        "allow_dml": True,
    }
    assert manager.update_access_policy(allow_ddl=False) == {
        "allow_ddl": False,
        "allow_dml": True,
    }

    reloaded = ConfigManager(str(config_path))
    assert reloaded.get_access_policy() == {"allow_ddl": False, "allow_dml": True}
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    assert raw["allow_ddl"] is False
    assert raw["allow_dml"] is True


# ---------------------------------------------------------------------------
# MigrationService root
# ---------------------------------------------------------------------------

def test_migration_root_reads_sql_repository_dynamically(tmp_path):
    service = MigrationService()
    repo_a = tmp_path / "repo-a"
    repo_b = tmp_path / "repo-b"

    config_manager.update(sql_repository=str(repo_a))
    assert service.root == repo_a

    config_manager.update(sql_repository=str(repo_b))
    assert service.root == repo_b


def test_migration_root_raises_when_repository_is_empty():
    service = MigrationService()

    with pytest.raises(ValueError, match="sql_repository"):
        _ = service.root

    config_manager.update(sql_repository="")
    with pytest.raises(ValueError, match="sql_repository"):
        _ = service.root


def test_migration_ensure_structure_uses_dynamic_root(tmp_path):
    repo = tmp_path / "repo"
    config_manager.update(sql_repository=str(repo))
    service = MigrationService()

    service.ensure_structure("TestDB")

    for folder in [
        "Procedures",
        "Functions",
        "Views",
        "Tables",
        "Migrations/Procedures",
        "Migrations/Functions",
        "Migrations/Views",
        "Migrations/Tables",
        "Logs",
    ]:
        assert (repo / "TestDB" / folder).is_dir()
