# Changelog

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
