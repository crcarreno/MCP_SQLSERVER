import json
import os
import tempfile
from pathlib import Path
from typing import Optional

from platformdirs import user_config_dir


APP_NAME = "mcp-sqlserver"

# Optional override: set MCP_SQLSERVER_CONFIG_DIR to use a custom directory
# for config.json instead of the per-user platform data directory.
CONFIG_DIR_ENV_VAR = "MCP_SQLSERVER_CONFIG_DIR"


def get_default_config_path() -> Path:
    """
    Resolves the per-user config.json location.

    Windows: %APPDATA%\\mcp-sqlserver\\config.json
    Linux:   ~/.config/mcp-sqlserver/config.json
    macOS:   ~/Library/Application Support/mcp-sqlserver/config.json

    If MCP_SQLSERVER_CONFIG_DIR is defined and non-empty, that directory is
    used instead: <MCP_SQLSERVER_CONFIG_DIR>/config.json
    """
    override = os.environ.get(CONFIG_DIR_ENV_VAR, "").strip()
    if override:
        return Path(override).expanduser() / "config.json"

    base = user_config_dir(APP_NAME, appauthor=False, roaming=True)
    return Path(base) / "config.json"


class ConfigManager:

    DEFAULT_CONFIG = {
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
        "allow_dml": False
    }

    VALID_AUTH_TYPES = ["windows", "sqlserver"]

    def __init__(self, path: Optional[str] = None):
        self.path = Path(path) if path is not None else get_default_config_path()
        self._ensure_exists()

    def _ensure_exists(self):

        if not self.path.exists():
            self.save(dict(self.DEFAULT_CONFIG))

    def _apply_permissions(self):
        """
        Best-effort permissions: file 0o600, directory 0o700.
        Silently ignored where the platform does not support POSIX modes.
        """
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

        try:
            os.chmod(self.path.parent, 0o700)
        except OSError:
            pass

    def _write_atomic(self, config: dict):
        self.path.parent.mkdir(parents=True, exist_ok=True)

        content = json.dumps(config, indent=2, ensure_ascii=False)
        tmp_path = None
        fd = None

        try:
            fd, tmp_name = tempfile.mkstemp(
                dir=str(self.path.parent),
                prefix=".config-",
                suffix=".tmp"
            )
            tmp_path = Path(tmp_name)

            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                fd = None
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())

            os.replace(tmp_path, self.path)
            tmp_path = None
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
            if tmp_path is not None:
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

        self._apply_permissions()

    def load(self) -> dict:

        self._ensure_exists()

        try:
            content = self.path.read_text(encoding="utf-8")
            config = json.loads(content)
            if not isinstance(config, dict):
                config = {}
        except Exception:
            config = {}

        merged = dict(self.DEFAULT_CONFIG)
        merged.update(config)

        return merged

    def save(self, config: dict):

        merged = dict(self.DEFAULT_CONFIG)
        merged.update(config)

        if merged.get("auth_type") not in self.VALID_AUTH_TYPES:
            merged["auth_type"] = "windows"

        self._write_atomic(merged)

    def update(self, **kwargs) -> dict:

        config = self.load()
        config.update(kwargs)
        self.save(config)

        return config

    def get(self) -> dict:
        return self.load()

    def get_safe_config(self) -> dict:

        config = self.load()
        safe = dict(config)

        if safe.get("password"):
            safe["password"] = "********"

        return safe

    def is_configured(self) -> bool:

        config = self.load()

        if not config.get("server"):
            return False

        if config.get("auth_type") == "sqlserver":
            if not config.get("username"):
                return False

        return True

    def build_connection_string(self, database: str = None) -> str:

        config = self.load()

        if not self.is_configured():
            raise Exception(
                "Connection is not configured. "
                "Use set_config or configure_connection to set the parameters."
            )

        server = config["server"]

        if config.get("port"):
            server = f"{server},{config['port']}"

        db = database or config.get("database") or "master"

        parts = [
            f"DRIVER={{{config['driver']}}}",
            f"SERVER={server}",
            f"DATABASE={db}",
        ]

        if config.get("auth_type") == "windows":
            parts.append("Trusted_Connection=yes")
        else:
            parts.append(f"UID={config['username']}")
            parts.append(f"PWD={config['password']}")

        if config.get("trust_server_certificate"):
            parts.append("TrustServerCertificate=yes")

        return ";".join(parts)

    def get_server(self) -> str:
        return self.load().get("server", "")

    def get_driver(self) -> str:
        return self.load().get("driver", self.DEFAULT_CONFIG["driver"])

    def get_sql_repository(self) -> str:
        return self.load().get("sql_repository", "")

    def get_access_policy(self) -> dict:
        """
        Returns the current access policy. Only a strict boolean True enables
        a permission; any other value (missing, string, number) fails closed.
        """
        config = self.load()

        return {
            "allow_ddl": config.get("allow_ddl") is True,
            "allow_dml": config.get("allow_dml") is True
        }

    def is_ddl_allowed(self) -> bool:
        return self.get_access_policy()["allow_ddl"]

    def is_dml_allowed(self) -> bool:
        return self.get_access_policy()["allow_dml"]

    def update_access_policy(
        self,
        allow_ddl: Optional[bool] = None,
        allow_dml: Optional[bool] = None
    ) -> dict:
        if allow_ddl is None and allow_dml is None:
            raise ValueError(
                "Provide at least one permission to update: allow_ddl or allow_dml."
            )

        updates = {}

        if allow_ddl is not None:
            if not isinstance(allow_ddl, bool):
                raise TypeError("allow_ddl must be a boolean.")
            updates["allow_ddl"] = allow_ddl

        if allow_dml is not None:
            if not isinstance(allow_dml, bool):
                raise TypeError("allow_dml must be a boolean.")
            updates["allow_dml"] = allow_dml

        self.update(**updates)

        return self.get_access_policy()


config_manager = ConfigManager()
