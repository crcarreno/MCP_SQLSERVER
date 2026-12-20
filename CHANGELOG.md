# Changelog

## [1.2.0] - 2026-12-20

### Added
- Python package metadata in `pyproject.toml` (Hatchling, MIT license) for distribution on PyPI as `mcp-sqlserver`.
- Console entry point `mcp-sqlserver` (`mcp_sqlserver.server:main`) using the MCP STDIO transport.
- Configurable access policy with `allow_ddl` and `allow_dml` flags (both `false` by default) persisted in `config.json`.
- New MCP tool `set_access_policy(allow_ddl, allow_dml)` so the agent can unlock or lock DDL/DML operations.
- `platformdirs`-based per-user configuration location (`%APPDATA%\mcp-sqlserver\config.json`, `~/.config/mcp-sqlserver/config.json`, macOS Application Support), with automatic initial config creation, atomic writes, and best-effort restrictive permissions.
- `src/` package layout (`src/mcp_sqlserver/`), `LICENSE` (MIT), `.gitignore`, and automated tests.
- Optional `MCP_SQLSERVER_CONFIG_DIR` environment override for the configuration directory.
- Docker Compose test environment (`compose.yaml`, `.env.example`) for SQL Server 2022 Developer on `127.0.0.1:14333`, with healthcheck and named volume.
- Integration test suite (`tests/test_integration_sqlserver.py`) gated by `MCP_SQLSERVER_RUN_INTEGRATION=1`, covering real connection, metadata, queries, policy gating, DDL/DML, migrations, logs, and foreign-key relationships.

### Changed
- `ConfigManager` now resolves configuration from the user config directory instead of the current working directory; legacy JSON files remain compatible.
- `MigrationService` resolves `sql_repository` dynamically and refuses to run when it is not configured.
- `configure_connection` now preserves the access policy when updating connection fields.
- `Server.py`, `Config.py`, and `services/` moved into the installable `mcp_sqlserver` package with package-relative imports.
- `README.md` updated with installation, ODBC driver, OpenCode, Claude Desktop, configuration, access policy, troubleshooting, and licensing documentation.
- Reduced direct runtime dependencies to `mcp`, `pyodbc`, and `platformdirs`; removed the transitive `requirements.txt` freeze.

### Fixed
- `find_relationships` now uses two SQL parameters consistent with the two values passed, fixing the placeholder/argument mismatch.
- DDL operations now fail before execution when `sql_repository` is not configured, preventing migrations from being written to the current working directory.

### Security
- DDL (`CREATE`/`ALTER`) and DML (`INSERT`/`UPDATE`/`DELETE`) are locked by default until explicitly enabled with `set_access_policy`.
- `DROP` remains always forbidden, `execute_query` remains SELECT/CTE-only, and `execute_dml` still requires `confirmed=True` even when DML is enabled.
- `get_config` and all configuration responses continue to mask stored passwords.

## [1.1.0] - 2026-07-24

### Added
- `config.json` — Dynamic connection configuration file (server, port, auth, credentials).
- `services/ConfigManager.py` — Class to read, write, validate and build connection strings from `config.json`.
- `get_config()` — MCP tool to view current configuration (password hidden).
- `set_config()` — MCP tool to update specific fields in `config.json`.
- `configure_connection()` — MCP tool to set all connection parameters at once.
- `test_connection()` — MCP tool to verify connectivity with the current config.
- Windows and SQL Server authentication support (via `auth_type`).

### Changed
- `Config.py` — Now loads values from `config.json` instead of hardcoded constants. Added `refresh()` for hot-reload.
- `services/SqlServer.py` — `connect()` now uses `ConfigManager.build_connection_string()` supporting both auth types.
- `README.md` — Translated to English. Added installation, MCP registration, configuration guide, and change tracking section.
- All code comments and user-facing strings translated to English.

### Fixed
- `SERVER`, `DRIVER` and `SQL_REPOSITORY` are no longer hardcoded — editable at runtime via MCP tools.

## [1.0.0] - 2026-07-23

### Initial release
- MCP server with FastMCP.
- SQL Server object exploration (tables, procedures, functions, foreign keys).
- `execute_query` (read-only SELECT/CTE).
- `execute_dml` (INSERT/UPDATE/DELETE with confirmation).
- `execute_ddl` (CREATE/ALTER with automatic versioned migrations).
- `MigrationService` — persists `Current.sql`, creates versioned migrations, logs changes to `Changes.jsonl`.
