import logging
import sys
from typing import Optional

from mcp.server.fastmcp import FastMCP
from .services.SqlServer import SqlServer
from .services.ConfigManager import config_manager
from . import config as Config

mcp = FastMCP("mcp-sqlserver")

sql = SqlServer()


'''
    Connection configuration
'''


def _refresh_config():
    """
    Keeps Config.py constants synchronized with config.json.
    """
    Config.refresh()


@mcp.tool()
def get_config():
    """
    Returns the current SQL Server connection configuration.

    Use this tool to check the server, port, database,
    driver, and authentication type. The password is hidden.
    """
    return config_manager.get_safe_config()


@mcp.tool()
def set_config(
    server: str = None,
    port: str = None,
    database: str = None,
    driver: str = None,
    auth_type: str = None,
    username: str = None,
    password: str = None,
    trust_server_certificate: bool = None,
    sql_repository: str = None
):
    """
    Saves SQL Server connection settings to config.json.

    Only updates the parameters it receives; the rest are preserved.
    auth_type must be "windows" or "sqlserver".
    """
    updates = {}

    if server is not None:
        updates["server"] = server
    if port is not None:
        updates["port"] = port
    if database is not None:
        updates["database"] = database
    if driver is not None:
        updates["driver"] = driver
    if auth_type is not None:
        updates["auth_type"] = auth_type
    if username is not None:
        updates["username"] = username
    if password is not None:
        updates["password"] = password
    if trust_server_certificate is not None:
        updates["trust_server_certificate"] = trust_server_certificate
    if sql_repository is not None:
        updates["sql_repository"] = sql_repository

    config_manager.update(**updates)
    _refresh_config()

    return {
        "success": True,
        "message": "Configuration saved.",
        "config": config_manager.get_safe_config()
    }


@mcp.tool()
def configure_connection(
    server: str,
    auth_type: str,
    database: str = "",
    port: str = "",
    driver: str = "ODBC Driver 18 for SQL Server",
    username: str = "",
    password: str = "",
    trust_server_certificate: bool = True,
    sql_repository: str = ""
):
    """
    Configures the SQL Server connection in a guided way.

    Use this tool when the user wants to change server or database.
    auth_type must be "windows" for domain auth or "sqlserver" for
    username/password authentication.
    """
    config_manager.update(
        server=server,
        port=port,
        database=database,
        driver=driver,
        auth_type=auth_type,
        username=username,
        password=password,
        trust_server_certificate=trust_server_certificate,
        sql_repository=sql_repository
    )

    _refresh_config()

    return {
        "success": True,
        "message": "Connection configured.",
        "config": config_manager.get_safe_config()
    }


@mcp.tool()
def test_connection(database: str = ""):
    """
    Tests the current SQL Server connection.

    If no database is given, uses the configured default.
    Returns success or the error message.
    """
    try:
        db = database or None
        connection = sql.connect(db)
        cursor = connection.cursor()
        cursor.execute("SELECT @@SERVERNAME AS ServerName")
        row = cursor.fetchone()
        connection.close()

        return {
            "success": True,
            "message": "Connection successful.",
            "server": row.ServerName
        }

    except Exception as ex:
        return {
            "success": False,
            "message": "Could not connect to SQL Server.",
            "error": str(ex)
        }

'''
    Database object queries
'''
@mcp.tool()
def list_databases():
    """
       Lists all available databases on the SQL Server.

       Use this tool when the user wants to know which databases
       exist or when you need to identify the database before
       querying tables, procedures, or functions.

       Returns the name of each available database.
       """
    return sql.list_databases()

@mcp.tool()
def list_tables(database: str):
    """
        Lists all tables in a database.

        Use this tool when the user wants to know the available tables
        or before inspecting the structure of a specific table.

        Returns the schema, name, and type of each table.
    """
    return sql.list_tables(database)

@mcp.tool()
def describe_table(database: str, table: str):
    """
        Returns the full structure of a table.

        Use this tool when you need to know the columns,
        data types, lengths, precision, nullability and
        default values of a table.

        Returns the detailed definition of all columns.
    """
    return sql.describe_table(database, table)

@mcp.tool()
def list_procedures(database: str):
    """
        Lists all stored procedures in a database.

        Use this tool when the user wants to know the existing
        procedures or before analyzing a specific one.

        Returns the schema, name, creation date, and modification date.
    """
    return sql.list_procedures(database)

@mcp.tool()
def describe_procedure(database: str, procedure: str):
    """
        Gets the complete definition of a stored procedure.

        Use this tool when you need to explain, analyze,
        optimize, or modify a stored procedure.

        Returns parameters, full SQL code, creation date,
        and modification date.
    """
    return sql.describe_procedure(database, procedure)

@mcp.tool()
def list_functions(database:str):
    """
        Lists all functions in a database.

        Use this tool when the user wants to know the available
        functions before inspecting a specific one.

        Returns the schema, name, creation date, and modification date.
    """
    return sql.list_functions(database)

@mcp.tool()
def describe_function(database: str, function: str):
    """
        Gets the complete definition of a SQL function.

        Use this tool when you need to analyze, explain,
        optimize, or understand how a function works.

        Returns parameters, full SQL code, creation date,
        and modification date.
    """
    return sql.describe_function(database, function)

@mcp.tool()
def search_tables(database:str,text:str):
    """
        Searches for tables whose name partially or fully matches
        the given text.

        Use this tool when the user only knows part of the table name.

        Returns the schema and name of the matching tables.
    """
    return sql.search_tables(database,text)

@mcp.tool()
def search_columns(database:str,text:str):
    """
        Searches for columns by name across all tables in a database.

        Use this tool when the user asks where a specific field
        is located or needs to locate a column.

        Returns the schema, table, column, and data type.
    """
    return sql.search_columns(database,text)

@mcp.tool()
def search_procedures(database:str,text:str):
    """
        Searches for stored procedures whose name partially or fully
        matches the given text.

        Use this tool when the user only remembers part of the
        procedure name.

        Returns the schema and name of the matching procedures.
    """
    return sql.search_procedures(database,text)

@mcp.tool()
def search_text(database:str,text:str):
    """
        Searches for text inside the source code of procedures and functions.

        Use this tool when you need to locate references to a
        table, column, procedure, function, or any code snippet.

        Returns the objects that contain the searched text.
    """
    return sql.search_text(database,text)

@mcp.tool()
def list_foreign_keys(database: str):
    """
    Lists all foreign keys in a database.

    Returns the related tables, the columns involved, and the
    configured actions for UPDATE and DELETE.
    """
    return sql.list_foreign_keys(database)

@mcp.tool()
def find_relationships(database:str,table:str):
    """
    Finds all relationships of a table.

    Includes incoming and outgoing relationships.
    """
    return sql.find_relationships(database,table)

'''
    Data extraction queries
'''
@mcp.tool()
def execute_query(database: str, query: str):
    """
    Executes a read-only SQL query.

    Only SELECT and CTE are allowed.
    """
    return sql.execute_query(database, query)

@mcp.tool()
def ping():
    """
    Verifies that the MCP is running and connected to SQL Server.
    """
    return sql.ping()


'''
    Object creation and editing
'''
@mcp.tool()
def execute_ddl(database: str, sql_text: str, description: str):
    """
    Executes CREATE and ALTER on SQL Server objects.
    """
    return sql.execute_ddl(
        database,
        sql_text,
        description
    )

@mcp.tool()
def execute_dml(database: str, query: str, confirmed: bool = False):
    """
    Executes INSERT, UPDATE, or DELETE on data.

    Requires confirmed=True as a security measure.
    The agent must show the data to be modified or added before executing.
    The agent must ask the user for confirmation before executing.
    """
    if not confirmed:
        return {
            "success": False,
            "error": "Unconfirmed operation. You must set confirmed=True to execute DML."
        }

    return sql.execute_dml(database, query)


@mcp.tool()
def set_access_policy(
    allow_ddl: Optional[bool] = None,
    allow_dml: Optional[bool] = None
):
    """
    Updates the SQL Server access policy persisted in config.json.

    By default both permissions are disabled (fail closed):
    - allow_ddl enables CREATE and ALTER operations via execute_ddl.
      DROP remains blocked regardless of this setting.
    - allow_dml enables INSERT, UPDATE and DELETE via execute_dml.
      execute_dml still requires confirmed=True.
    - execute_query always remains read-only (SELECT and CTE only).

    Only the permissions provided (non-null) are changed; the rest are
    preserved. At least one of allow_ddl or allow_dml must be provided.
    """
    if allow_ddl is None and allow_dml is None:
        return {
            "success": False,
            "error": "Provide at least one permission to update: allow_ddl or allow_dml."
        }

    try:
        policy = config_manager.update_access_policy(
            allow_ddl=allow_ddl,
            allow_dml=allow_dml
        )
    except (ValueError, TypeError) as ex:
        return {
            "success": False,
            "error": str(ex)
        }

    return {
        "success": True,
        "message": "Access policy updated.",
        "access_policy": policy
    }


def main() -> None:
    logging.basicConfig(
        level=logging.WARNING,
        stream=sys.stderr,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
