import json
from pathlib import Path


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
        "sql_repository": ""
    }

    VALID_AUTH_TYPES = ["windows", "sqlserver"]

    def __init__(self, path: str = "config.json"):
        self.path = Path(path)
        self._ensure_exists()

    def _ensure_exists(self):

        if not self.path.exists():
            self.save(self.DEFAULT_CONFIG)

    def load(self) -> dict:

        self._ensure_exists()

        try:
            content = self.path.read_text(encoding="utf-8")
            config = json.loads(content)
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

        self.path.write_text(
            json.dumps(merged, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )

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


config_manager = ConfigManager()
