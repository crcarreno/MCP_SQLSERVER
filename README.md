# mcp-sqlserver

MCP (Model Context Protocol) server for Microsoft SQL Server. It is distributed
as a Python package with a STDIO-console entry point and exposes tools for
connection configuration, database exploration, SQL queries, controlled DML/DDL
execution, and versioned schema migrations.

## Features

- Works as a standard MCP server over **STDIO**, compatible with OpenCode,
  Claude Desktop, and other MCP clients.
- Stores its JSON configuration in the per-user configuration directory
  (never inside the installed package or the repository).
- Supports **Windows authentication** (`Trusted_Connection`) and **SQL Server
  authentication** (`username` / `password`).
- Exposes connection, exploration, query, DML, DDL, and access-policy tools.
- Fails closed: DDL and DML are **disabled by default** until enabled by the
  agent/client through `set_access_policy`.
- Permanent safeguards:
  - `execute_query` only accepts `SELECT` and `WITH` (CTE).
  - `DROP` is always rejected.
  - `execute_dml` always requires `confirmed=True`.
- Every successful DDL operation records `Current.sql`, a versioned migration,
  and an audit entry in `Changes.jsonl` under the configured `sql_repository`.

## Requirements

- Python **3.10+**.
- **Microsoft ODBC Driver for SQL Server** installed at the operating-system
  level (`pyodbc` is a Python driver, but it still needs the Microsoft ODBC
  driver).
- Network access to a SQL Server instance and valid credentials.
- An MCP client such as OpenCode or Claude Desktop.

## Installation

Install from PyPI:

```bash
pip install mcp-sqlserver
```

Or install in an isolated environment with pipx (recommended for console
applications):

```bash
pipx install mcp-sqlserver
```

Check that the console command is available:

```bash
mcp-sqlserver
```

The command starts the MCP server over STDIO, so it will wait for MCP messages
on standard input. In normal use it is launched by the MCP client.

### Install for development

```bash
git clone https://github.com/crcarreno/MCP_SQLSERVER.git
cd MCP_SQLSERVER
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -e ".[test]"
pytest
```

## Microsoft ODBC Driver installation

The ODBC driver is distributed by Microsoft and is not bundled in the Python
package.

- **All platforms:** follow the official instructions at
  <https://learn.microsoft.com/en-us/sql/connect/odbc/download-odbc-driver-for-sql-server>.
- **Windows:** download and run the official `x64` MSI for **Microsoft ODBC
  Driver 18 for SQL Server** from the page above (installation requires
  administrator privileges). Verify it is visible to `pyodbc`:

  ```powershell
  python -c "import pyodbc; print(pyodbc.drivers())"
  ```

  The list must include `ODBC Driver 18 for SQL Server`.
- **Ubuntu/Debian (example for ODBC Driver 18):**

  ```bash
  curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | sudo tee /etc/apt/trusted.gpg.d/microsoft.asc
  curl -fsSL "https://packages.microsoft.com/config/ubuntu/$(lsb_release -rs)/prod.list" | sudo tee /etc/apt/sources.list.d/mssql-release.list
  sudo apt-get update
  sudo ACCEPT_EULA=Y apt-get install -y msodbcsql18 unixodbc-dev
  ```

- **RHEL/Fedora (example):** follow the Microsoft repository instructions and
  install `msodbcsql18` and `unixodbc-devel`.
- **macOS:** install `unixodbc` (for example with Homebrew) and the Microsoft
  ODBC driver from the official download page.
- **Windows:** download and run the MSI installer for the ODBC driver.

The default driver name is `ODBC Driver 18 for SQL Server`. If you installed a
different version, pass its exact name in `driver` when calling
`configure_connection` or `set_config`.

## Configuration file location

The configuration is stored in a per-user directory resolved with
`platformdirs`:

| Platform | Location |
|---|---|
| Windows | `%APPDATA%\mcp-sqlserver\config.json` |
| Linux | `~/.config/mcp-sqlserver/config.json` |
| macOS | `~/Library/Application Support/mcp-sqlserver/config.json` |

- The directory and an initial `config.json` are created automatically the
  first time the package is initialized if they do not exist.
- Optional override for tests or advanced deployments: set the environment
  variable `MCP_SQLSERVER_CONFIG_DIR` to use
  `<MCP_SQLSERVER_CONFIG_DIR>/config.json`.
- On POSIX systems the server attempts to restrict the file to `0600` and its
  directory to `0700`; Windows permissions are applied on a best-effort basis.
- **Never commit `config.json` or credentials to version control.**

Default structure:

```json
{
  "server": "",
  "port": "",
  "database": "",
  "driver": "ODBC Driver 18 for SQL Server",
  "auth_type": "windows",
  "username": "",
  "password": "",
  "trust_server_certificate": true,
  "sql_repository": "",
  "allow_ddl": false,
  "allow_dml": false
}
```

Fields:

- `server`: SQL Server host or IP.
- `port`: optional port; appended as `server,port` when present.
- `database`: default database.
- `driver`: exact ODBC driver name.
- `auth_type`: `"windows"` or `"sqlserver"`.
- `username` / `password`: required for `"sqlserver"` authentication.
- `trust_server_certificate`: `true` / `false`.
- `sql_repository`: base directory for migrations, `Current.sql`, and logs.
- `allow_ddl` / `allow_dml`: access policy, both `false` by default.

`get_config` always masks the password as `********` when it is set.

## Initial connection setup

The agent configures the connection through MCP tools. Typical flow:

```text
1. configure_connection(
       server="MY-SERVER",
       port="1433",
       auth_type="sqlserver",
       username="my_user",
       password="my_password",
       database="MyDB",
       sql_repository="C:\\sql-repository"
   )
2. test_connection()
3. get_config()
4. list_databases()
5. list_tables("MyDB")
6. describe_table("MyDB", "MyTable")
```

For Windows authentication use `auth_type="windows"` and omit credentials:

```text
configure_connection(
    server="MY-SERVER",
    auth_type="windows",
    database="MyDB",
    sql_repository="/home/user/sql-repository"
)
```

Alternatively, use `set_config` to update only selected fields. Values from a
previously existing `config.json` can be copied manually into the user
configuration path.

### Access policy (DDL/DML lock)

Both write permissions are locked by default and can be configured by the agent
with the MCP tool `set_access_policy`:

```text
# Enable DDL only
set_access_policy(allow_ddl=True)

# Enable DML only
set_access_policy(allow_dml=True)

# Enable both
set_access_policy(allow_ddl=True, allow_dml=True)

# Lock both again
set_access_policy(allow_ddl=False, allow_dml=False)
```

- `allow_ddl=True` permits `execute_ddl` for CREATE/ALTER of procedures,
  functions, views, and tables. `DROP` remains blocked and a configured
  `sql_repository` is required.
- `allow_dml=True` permits `execute_dml` for INSERT/UPDATE/DELETE, but
  `confirmed=True` is still mandatory.
- `execute_query` always remains read-only (`SELECT` and `WITH` only).
- Only the permissions explicitly provided are changed; the others are
  preserved. The policy is persisted in `config.json`.
- `set_config` and `configure_connection` preserve the current policy.

## OpenCode configuration

Add the server to your OpenCode configuration (`opencode.json` or
`~/.config/opencode/opencode.json`). The package installs the
`mcp-sqlserver` console script, so it can be launched directly:

```json
{
  "mcp": {
    "sqlserver": {
      "type": "local",
      "enabled": true,
      "command": ["mcp-sqlserver"]
    }
  }
}
```

If OpenCode cannot find `mcp-sqlserver` on `PATH`, use the absolute path to
the installed script, for example:

```json
{
  "mcp": {
    "sqlserver": {
      "type": "local",
      "enabled": true,
      "command": ["C:\\Users\\your-user\\AppData\\Local\\Programs\\Python\\Python313\\Scripts\\mcp-sqlserver.exe"]
    }
  }
}
```

On Linux/macOS the script is typically in a virtual environment's `bin/`
directory (for example `/path/to/venv/bin/mcp-sqlserver`).

The server uses the STDIO transport (`mcp.run(transport="stdio")`); no debug
output is written to `stdout`, which keeps the MCP JSON-RPC stream clean.

## Claude Desktop configuration

Edit `claude_desktop_config.json`:

- Windows: `%APPDATA%\Claude\claude_desktop_config.json`
- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
- Linux: `~/.config/Claude/claude_desktop_config.json`

Use `where mcp-sqlserver` (Windows) or `which mcp-sqlserver` (Linux/macOS) to
find the executable path, then configure Claude Desktop with that absolute path:

```json
{
  "mcpServers": {
    "sqlserver": {
      "command": "C:\\Users\\your-user\\AppData\\Local\\Programs\\Python\\Python313\\Scripts\\mcp-sqlserver.exe"
    }
  }
}
```

For macOS/Linux:

```json
{
  "mcpServers": {
    "sqlserver": {
      "command": "/home/your-user/.local/bin/mcp-sqlserver"
    }
  }
}
```

If `mcp-sqlserver` is on `PATH`, `"command": "mcp-sqlserver"` also works in
clients that resolve `PATH`. Restart the client after editing its config.

## MCP Tools

### Configuration

| Tool | Parameters | Description |
|---|---|---|
| `get_config` | — | Current configuration (password hidden) |
| `set_config` | server, port, database, driver, auth_type, username, password, trust_server_certificate, sql_repository | Updates only the provided fields |
| `configure_connection` | server, auth_type, database, port, driver, username, password, trust_server_certificate, sql_repository | Sets all connection fields at once |
| `test_connection` | database (optional) | Tests connectivity with the current settings |

### Access control

| Tool | Parameters | Description |
|---|---|---|
| `set_access_policy` | allow_ddl (optional), allow_dml (optional) | Enables/disables DDL and DML; both disabled by default |

### Object exploration

| Tool | Parameters | Description |
|---|---|---|
| `ping` | — | Checks SQL Server connectivity |
| `list_databases` | — | Lists active databases |
| `list_tables` | database | Lists tables in a database |
| `describe_table` | database, table | Columns, data types, lengths, nullability, defaults |
| `list_procedures` | database | Lists stored procedures |
| `describe_procedure` | database, procedure | Parameters, source code, dates |
| `list_functions` | database | Lists functions |
| `describe_function` | database, function | Parameters, source code, dates |
| `search_tables` | database, text | Searches tables by partial name (LIKE) |
| `search_columns` | database, text | Searches columns by name across tables |
| `search_procedures` | database, text | Searches procedures by partial name |
| `search_text` | database, text | Searches text in procedure/function definitions |
| `list_foreign_keys` | database | Lists all foreign keys |
| `find_relationships` | database, table | Incoming and outgoing relationships of a table |

### Data operations

| Tool | Parameters | Description |
|---|---|---|
| `execute_query` | database, query | SELECT/CTE only (always read-only) |
| `execute_dml` | database, query, confirmed | INSERT/UPDATE/DELETE; requires `allow_dml=true` and `confirmed=True` |
| `execute_ddl` | database, sql_text, description | CREATE/ALTER; requires `allow_ddl=true`, blocks DROP, generates migration |

## Usage examples

### Inspect the database

```text
list_databases()
list_tables("MyDB")
describe_table("MyDB", "Users")
search_columns("MyDB", "email")
find_relationships("MyDB", "Orders")
```

### Run a read-only query

```text
execute_query("MyDB", "SELECT TOP 10 * FROM dbo.Users ORDER BY Id DESC")
```

### Edit data (DML)

```text
# 1. Show the proposed change to the user and ask for confirmation.
# 2. Unlock DML for this configuration.
set_access_policy(allow_dml=True)
# 3. Execute with confirmed=True.
execute_dml(
    "MyDB",
    "UPDATE dbo.Users SET Active = 0 WHERE LastLogin < '2024-01-01'",
    confirmed=True
)
```

If `allow_dml` is `false`, the server returns an error explaining how to enable
it. If `confirmed` is `False`, the operation is rejected even when DML is
enabled.

### Create or alter an object (DDL)

```text
set_config(sql_repository="C:\\sql-repository")
set_access_policy(allow_ddl=True)
execute_ddl(
    "MyDB",
    "CREATE PROCEDURE dbo.GetUsers AS SELECT * FROM dbo.Users",
    "Create GetUsers procedure"
)
```

A successful DDL operation stores the current definition, creates a versioned
migration file, and appends a log entry. `DROP` is always rejected; remove
objects manually with SQL Server Management Studio or Azure Data Studio.

## Change tracking (logs and migrations)

Every successful `execute_ddl` saves the object history under `sql_repository`:

```text
sql_repository/
└── MyDB/
    ├── Procedures/
    │   └── GetUsers/
    │       └── Current.sql
    ├── Functions/
    ├── Views/
    ├── Tables/
    ├── Migrations/
    │   └── Procedures/
    │       └── 20260724_001_GetUsers.sql
    └── Logs/
        └── Changes.jsonl
```

- `Current.sql` contains the current definition plus a `HISTORY` block with
  version, date, author, and summary.
- `Migrations/` stores one versioned SQL file per change
  (`YYYYMMDD_NNN_Name.sql`).
- `Logs/Changes.jsonl` stores one JSON record per change.

Example record:

```json
{"date": "2026-07-24T20:04:33", "database": "MyDB", "objectType": "PROCEDURE", "object": "GetUsers", "operation": "CREATE", "description": "Create GetUsers procedure", "migration": "20260724_001_GetUsers.sql"}
```

## Troubleshooting

- **`mcp-sqlserver` not found:** ensure the Python scripts directory is on
  `PATH`, use `python -m pip install --user mcp-sqlserver`, `pipx install
  mcp-sqlserver`, or configure the absolute path in the MCP client.
- **ODBC driver not found (`IM002` / `Can't open lib ...`):** install the
  Microsoft ODBC Driver for SQL Server and check that `driver` matches the
  installed name exactly.
- **Login failed (18456):** verify `auth_type`; use `"windows"` for trusted
  connections, or `"sqlserver"` with a valid username and password.
- **SSL/certificate errors:** set `trust_server_certificate=true` for
  development/test servers, or install a trusted certificate for production.
- **Connection is not configured:** call `configure_connection` or `set_config`
  and then `test_connection()`.
- **DDL/DML operations are disabled:** call `set_access_policy` to enable the
  required permission; both are locked by default.
- **`sql_repository is not configured`:** set `sql_repository` with
  `set_config` or `configure_connection` before running DDL.
- **Configuration is not the expected one:** check the platform path listed in
  [Configuration file location](#configuration-file-location), or set
  `MCP_SQLSERVER_CONFIG_DIR` to isolate it.
- **Client cannot start the server:** verify the client launches
  `mcp-sqlserver` or its absolute path, and restart the client after editing
  its configuration. Logs and diagnostics go to `stderr`, never `stdout`.

## Development and packaging

```bash
pip install -e ".[test]"
pytest
python -m pip install --upgrade build twine
python -m build
python -m twine check dist/*
```

Do not upload to PyPI without explicit authorization.

## Integration tests with Docker

`compose.yaml` runs SQL Server 2022 Developer in a local Docker container for
integration tests. Requirements:

- Docker Desktop/Engine with Linux containers.
- **Microsoft ODBC Driver 18 for SQL Server** installed on the host running
  pytest (the container is only the SQL Server instance).
- About **2–3 GB** of free disk space (the pulled image is about 2.2 GB plus
  the database volume); at least 2 GB of memory available to the container.

Setup and execution:

```powershell
# 1. Create your local test-only .env (ignored by git)
Copy-Item .env.example .env
# Edit .env and set a strong test-only MSSQL_SA_PASSWORD

# 2. Start SQL Server and wait until healthy
docker compose up -d --wait

# 3. Run integration tests (pytest auto-loads MSSQL_PORT/MSSQL_SA_PASSWORD from .env)
$env:MCP_SQLSERVER_RUN_INTEGRATION = "1"
pytest -m integration

# 4. Run the complete suite (unit + integration)
pytest
```

On Linux/macOS use `cp .env.example .env`, `export MCP_SQLSERVER_RUN_INTEGRATION=1`
and run the same commands.

- SQL Server listens only on `127.0.0.1:14333` (mapped to container port 1433).
  Override with `MSSQL_PORT` in `.env` or the environment.
- `compose.yaml` uses `MSSQL_PID=Developer` and the official image
  `mcr.microsoft.com/mssql/server:2022-latest`; override with `MSSQL_IMAGE` if
  needed.
- Integration tests create a unique temporary database per test
  (`McpSqlServerIT_<id>`) and drop it in teardown using a direct admin
  connection. They never touch other databases.
- Optional overrides: `MCP_SQLSERVER_TEST_SERVER`,
  `MCP_SQLSERVER_TEST_PORT`, `MCP_SQLSERVER_TEST_DRIVER`,
  `MCP_SQLSERVER_TEST_SA_PASSWORD`.
- Without `MCP_SQLSERVER_RUN_INTEGRATION=1`, integration tests are reported as
  skipped, so `pytest` remains a fast unit-only suite.
- The Docker container uses SQL Server authentication (`sa`) for tests. Windows
  authentication is supported by the package but cannot be exercised by this
  Linux container.
- Stop the container while keeping its volume: `docker compose down`.
- Remove the container, network, and database volume completely:
  `docker compose down -v`. To also reclaim the image (~2.2 GB):
  `docker image rm mcr.microsoft.com/mssql/server:2022-latest`.

## License and contributing

This project is licensed under the **MIT License**. See [LICENSE](LICENSE).

Contributions are welcome through
<https://github.com/crcarreno/MCP_SQLSERVER>: open an issue to report bugs or
discuss changes, and submit pull requests with tests and a `CHANGELOG.md` entry
when applicable. Please never include real SQL Server credentials or
environment-specific `config.json` files in commits, issues, or pull requests.
