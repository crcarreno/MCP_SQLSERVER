import pyodbc
import re
from .ConfigManager import config_manager
from .MigrationServices import MigrationService


class SqlServer:

    def __init__(self):
        self.migration = MigrationService()

    def connect(self, database=None):

        connection_string = config_manager.build_connection_string(database)

        connection = pyodbc.connect(connection_string)

        return connection

    '''
        Query
    '''

    def ping(self):
        connection = None

        try:
            connection = self.connect("master")
            cursor = connection.cursor()
            cursor.execute("SELECT @@SERVERNAME AS ServerName")
            row = cursor.fetchone()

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

        finally:

            if connection:
                connection.close()

    def list_databases(self):

        connection = self.connect("master")

        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                name
            FROM sys.databases
            WHERE state = 0
            ORDER BY name
        """)

        databases = []

        for row in cursor.fetchall():
            databases.append({
                "name": row.name
            })

        connection.close()

        return databases

    def list_tables(self, database):
        connection = self.connect(database)

        cursor = connection.cursor()

        cursor.execute("""
                SELECT
                TABLE_SCHEMA,
                TABLE_NAME,
                TABLE_TYPE
                FROM INFORMATION_SCHEMA.TABLES
                ORDER BY TABLE_NAME
           """)

        tables = []

        for row in cursor.fetchall():
            tables.append({
                "schema": row.TABLE_SCHEMA,
                "table": row.TABLE_NAME
            })

        connection.close()

        return tables

    def describe_table(self, database: str, table: str):

        connection = self.connect(database)

        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                COLUMN_NAME,
                DATA_TYPE,
                CHARACTER_MAXIMUM_LENGTH,
                NUMERIC_PRECISION,
                NUMERIC_SCALE,
                IS_NULLABLE,
                COLUMN_DEFAULT
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_NAME = ?
            ORDER BY ORDINAL_POSITION
        """, table)

        columns = []

        for row in cursor.fetchall():
            columns.append({
                "name": row.COLUMN_NAME,
                "type": row.DATA_TYPE,
                "length": row.CHARACTER_MAXIMUM_LENGTH,
                "precision": row.NUMERIC_PRECISION,
                "scale": row.NUMERIC_SCALE,
                "nullable": row.IS_NULLABLE == "YES",
                "default": row.COLUMN_DEFAULT
            })

        connection.close()

        return columns

    def list_procedures(self, database):

        connection = self.connect(database)

        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                s.name AS SchemaName,
                p.name AS ProcedureName,
                p.create_date,
                p.modify_date
            FROM sys.procedures p
            INNER JOIN sys.schemas s
                ON p.schema_id = s.schema_id
            ORDER BY s.name, p.name;
        """)

        procedures = []

        for row in cursor.fetchall():
            procedures.append({
                "schema": row.SchemaName,
                "procedure": row.ProcedureName,
                "created": row.create_date,
                "modified": row.modify_date
            })

        connection.close()

        return procedures

    def describe_procedure(self, database, procedure):

        connection = self.connect(database)

        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                s.name AS SchemaName,
                p.name AS ProcedureName,
                p.create_date,
                p.modify_date,
                m.definition
            FROM sys.procedures p
            INNER JOIN sys.schemas s
                ON p.schema_id = s.schema_id
            INNER JOIN sys.sql_modules m
                ON p.object_id = m.object_id
            WHERE p.name = ?
        """, procedure)

        row = cursor.fetchone()

        if row is None:
            connection.close()

            return None

        cursor.execute("""
            SELECT
                name,
                TYPE_NAME(user_type_id) AS DataType,
                max_length,
                precision,
                scale,
                is_output
            FROM sys.parameters
            WHERE object_id = OBJECT_ID(?)
            ORDER BY parameter_id
        """, row.SchemaName + "." + row.ProcedureName)

        parameters = []

        for p in cursor.fetchall():
            parameters.append({
                "name": p.name,
                "type": p.DataType,
                "length": p.max_length,
                "precision": p.precision,
                "scale": p.scale,
                "output": p.is_output
            })

        result = {
            "schema": row.SchemaName,
            "procedure": row.ProcedureName,
            "created": row.create_date,
            "modified": row.modify_date,
            "parameters": parameters,
            "definition": row.definition
        }

        connection.close()

        return result

    def list_functions(self, database):

        connection = self.connect(database)

        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                s.name,
                o.name,
                o.create_date,
                o.modify_date
            FROM sys.objects o
            INNER JOIN sys.schemas s
                ON o.schema_id=s.schema_id
            WHERE o.type IN ('FN','IF','TF')
            ORDER BY s.name,o.name
        """)

        functions = []

        for row in cursor.fetchall():
            functions.append({
                "schema": row.name,
                "function": row[1],
                "created": row.create_date,
                "modified": row.modify_date
            })

        connection.close()

        return functions

    def describe_function(self, database, function):

        connection = self.connect(database)

        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                s.name AS SchemaName,
                f.name AS FunctionName,
                f.create_date,
                f.modify_date,
                m.definition
            FROM sys.objects f
            INNER JOIN sys.schemas s
                ON f.schema_id = s.schema_id
            INNER JOIN sys.sql_modules m
                ON f.object_id = m.object_id
            WHERE f.name = ?
        """, function)

        row = cursor.fetchone()

        if row is None:
            connection.close()
            return None

        cursor.execute("""
            SELECT
                name,
                TYPE_NAME(user_type_id) AS DataType,
                max_length,
                precision,
                scale,
                is_output
            FROM sys.parameters
            WHERE object_id = OBJECT_ID(?)
            ORDER BY parameter_id
        """, f"{row.SchemaName}.{row.FunctionName}")

        parameters = []

        for p in cursor.fetchall():
            parameters.append({
                "name": p.name,
                "type": p.DataType,
                "length": p.max_length,
                "precision": p.precision,
                "scale": p.scale,
                "output": p.is_output
            })

        result = {
            "schema": row.SchemaName,
            "function": row.FunctionName,
            "created": row.create_date,
            "modified": row.modify_date,
            "parameters": parameters,
            "definition": row.definition
        }

        connection.close()

        return result

    def search_tables(self, database, text):

        connection = self.connect(database)

        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                TABLE_SCHEMA,
                TABLE_NAME
            FROM INFORMATION_SCHEMA.TABLES
            WHERE TABLE_TYPE='BASE TABLE'
              AND TABLE_NAME LIKE ?
            ORDER BY TABLE_NAME
        """, f"%{text}%")

        result = []

        for row in cursor.fetchall():
            result.append({
                "schema": row.TABLE_SCHEMA,
                "table": row.TABLE_NAME
            })

        connection.close()

        return result

    def search_columns(self, database, text):

        connection = self.connect(database)

        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                TABLE_SCHEMA,
                TABLE_NAME,
                COLUMN_NAME,
                DATA_TYPE
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE COLUMN_NAME LIKE ?
            ORDER BY TABLE_NAME
        """, f"%{text}%")

        result = []

        for row in cursor.fetchall():
            result.append({
                "schema": row.TABLE_SCHEMA,
                "table": row.TABLE_NAME,
                "column": row.COLUMN_NAME,
                "type": row.DATA_TYPE
            })

        connection.close()

        return result

    def search_procedures(self, database, text):

        connection = self.connect(database)

        cursor = connection.cursor()

        cursor.execute("""

            SELECT

                s.name,

                p.name

            FROM sys.procedures p

            INNER JOIN sys.schemas s

                ON p.schema_id=s.schema_id

            WHERE p.name LIKE ?

            ORDER BY p.name

        """, f"%{text}%")

        result = []

        for row in cursor.fetchall():
            result.append({

                "schema": row[0],

                "procedure": row[1]

            })

        connection.close()

        return result

    def search_text(self, database, text):

        connection = self.connect(database)

        cursor = connection.cursor()

        cursor.execute("""

            SELECT

                o.type_desc,

                s.name,

                o.name

            FROM sys.sql_modules m

            INNER JOIN sys.objects o

                ON m.object_id=o.object_id

            INNER JOIN sys.schemas s

                ON o.schema_id=s.schema_id

            WHERE m.definition LIKE ?

            ORDER BY o.name

        """, f"%{text}%")

        result = []

        for row in cursor.fetchall():
            result.append({

                "schema": row[1],

                "name": row[2],

                "type": row[0]

            })

        connection.close()

        return result

    def list_foreign_keys(self, database):

        connection = self.connect(database)

        cursor = connection.cursor()

        cursor.execute("""
            SELECT

                fk.name AS ConstraintName,

                ps.name AS ParentSchema,
                pt.name AS ParentTable,
                pc.name AS ParentColumn,

                rs.name AS ReferencedSchema,
                rt.name AS ReferencedTable,
                rc.name AS ReferencedColumn,

                fk.delete_referential_action_desc,
                fk.update_referential_action_desc

            FROM sys.foreign_keys fk

            INNER JOIN sys.foreign_key_columns fkc
                ON fk.object_id=fkc.constraint_object_id

            INNER JOIN sys.tables pt
                ON fkc.parent_object_id=pt.object_id

            INNER JOIN sys.schemas ps
                ON pt.schema_id=ps.schema_id

            INNER JOIN sys.columns pc
                ON pc.object_id=pt.object_id
                AND pc.column_id=fkc.parent_column_id

            INNER JOIN sys.tables rt
                ON fkc.referenced_object_id=rt.object_id

            INNER JOIN sys.schemas rs
                ON rt.schema_id=rs.schema_id

            INNER JOIN sys.columns rc
                ON rc.object_id=rt.object_id
                AND rc.column_id=fkc.referenced_column_id

            ORDER BY
                ParentTable,
                ReferencedTable
        """)

        relationships = []

        for row in cursor.fetchall():
            relationships.append({

                "constraint": row.ConstraintName,

                "parent_schema": row.ParentSchema,
                "parent_table": row.ParentTable,
                "parent_column": row.ParentColumn,

                "referenced_schema": row.ReferencedSchema,
                "referenced_table": row.ReferencedTable,
                "referenced_column": row.ReferencedColumn,

                "delete_action": row.delete_referential_action_desc,
                "update_action": row.update_referential_action_desc

            })

        connection.close()

        return relationships

    def find_relationships(self, database, table):

        connection = self.connect(database)

        cursor = connection.cursor()

        cursor.execute("""

                        SELECT
                        fk.name AS ConstraintName,

                        ps.name AS ParentSchema,
                        pt.name AS ParentTable,
                        pc.name AS ParentColumn,
                        TYPE_NAME(pc.user_type_id) AS ParentType,

                        rs.name AS ReferencedSchema,
                        rt.name AS ReferencedTable,
                        rc.name AS ReferencedColumn,
                        TYPE_NAME(rc.user_type_id) AS ReferencedType,

                        fk.delete_referential_action_desc AS DeleteAction,
                        fk.update_referential_action_desc AS UpdateAction

                    FROM sys.foreign_keys fk

                    INNER JOIN sys.foreign_key_columns fkc
                        ON fk.object_id = fkc.constraint_object_id

                    INNER JOIN sys.tables pt
                        ON fkc.parent_object_id = pt.object_id

                    INNER JOIN sys.schemas ps
                        ON pt.schema_id = ps.schema_id

                    INNER JOIN sys.columns pc
                        ON pc.object_id = pt.object_id
                       AND pc.column_id = fkc.parent_column_id

                    INNER JOIN sys.tables rt
                        ON fkc.referenced_object_id = rt.object_id

                    INNER JOIN sys.schemas rs
                        ON rt.schema_id = rs.schema_id

                    INNER JOIN sys.columns rc
                        ON rc.object_id = rt.object_id
                       AND rc.column_id = fkc.referenced_column_id

                    WHERE
                        pt.name = ?
                        OR rt.name = ?

                    ORDER BY
                        ParentTable,
                        ReferencedTable,
                        ConstraintName;

        """, table, table)

        relationships = []

        for row in cursor.fetchall():
            direction = (
                "outgoing"
                if row.ParentTable.lower() == table.lower()
                else "incoming"
            )

            relationships.append({

                "constraint": row.ConstraintName,

                "direction": direction,

                "from_schema": row.ParentSchema,
                "from_table": row.ParentTable,
                "from_column": row.ParentColumn,

                "to_schema": row.ReferencedSchema,
                "to_table": row.ReferencedTable,
                "to_column": row.ReferencedColumn,

                "delete_action": row.DeleteAction,
                "update_action": row.UpdateAction

            })

        connection.close()

        return relationships

    def validate_query(self, query):

        sql = query.strip().upper()

        forbidden = [
            "INSERT",
            "UPDATE",
            "DELETE",
            "DROP",
            "ALTER",
            "CREATE",
            "TRUNCATE",
            "MERGE"
        ]

        for word in forbidden:

            if word in sql:
                raise Exception(f"Operation not allowed: {word}")

        if not (
                sql.startswith("SELECT")
                or sql.startswith("WITH")
        ):
            raise Exception(
                "Only SELECT queries are allowed."
            )

    def execute_query(self, database, query):

        self.validate_query(query)

        connection = self.connect(database)

        cursor = connection.cursor()

        cursor.execute(query)

        columns = [column[0] for column in cursor.description]

        rows = []

        for row in cursor.fetchall():
            rows.append(dict(zip(columns, row)))

        connection.close()

        return rows

    def parse_ddl(self, sql: str):

        pattern = re.compile(
            r"(CREATE|ALTER)\s+"
            r"(PROCEDURE|FUNCTION|VIEW|TABLE)\s+"
            r"(?:(?:\[?(\w+)\]?)\.)?"
            r"\[?(\w+)\]?",
            re.IGNORECASE
        )

        match = pattern.search(sql)

        if not match:
            return None

        return {
            "operation": match.group(1).upper(),
            "objectType": match.group(2).upper(),
            "schema": match.group(3) or "dbo",
            "objectName": match.group(4)
        }

    def validate_ddl(self, sql: str):

        sql = sql.strip()

        allowed = [

            "CREATE PROCEDURE",
            "ALTER PROCEDURE",

            "CREATE FUNCTION",
            "ALTER FUNCTION",

            "CREATE VIEW",
            "ALTER VIEW",

            "CREATE TABLE",
            "ALTER TABLE"
        ]

        upper = sql.upper()

        return any(upper.startswith(item) for item in allowed)

    def execute_ddl(self, database: str, sql: str, description: str):

        if not config_manager.is_ddl_allowed():
            return {
                "success": False,
                "error": "DDL operations are disabled. Use set_access_policy(allow_ddl=True) to allow CREATE/ALTER operations."
            }

        if not config_manager.get_sql_repository():
            return {
                "success": False,
                "error": "sql_repository is not configured. Set it with set_config or configure_connection before running DDL."
            }

        if re.search(r"\bDROP\b", sql, re.IGNORECASE):
            return {
                "success": False,
                "error": "DROP is not allowed. You must delete the object manually from SQL Server Management Studio or Azure Data Studio."
            }

        if not self.validate_ddl(sql):
            return {
                "success": False,
                "error": "Only CREATE and ALTER operations are allowed."
            }

        info = self.parse_ddl(sql)

        if info is None:
            return {
                "success": False,
                "error": "Could not identify the DDL object."
            }

        connection = self.connect(database)
        cursor = connection.cursor()

        try:
            cursor.execute(sql)

            connection.commit()

            # 1. Create folder structure
            self.migration.ensure_structure(database)

            # 2. Fetch the object definition from SQL Server again
            if info["objectType"] == "PROCEDURE":

                definition = self.describe_procedure(
                    database,
                    info["objectName"]
                )

            elif info["objectType"] == "FUNCTION":

                definition = self.describe_function(
                    database,
                    info["objectName"]
                )

            elif info["objectType"] == "VIEW":
                definition = None
                '''definition = self.describe_view(
                    database,
                    info["objectName"]
                )'''


            elif info["objectType"] == "TABLE":

                definition = self.describe_table_script(
                    database,
                    info["objectName"]
                )

            else:

                definition = None

            if definition is None:
                raise Exception(
                    f"Could not retrieve the definition of {info['objectType']} '{info['objectName']}'."
                )

            # 3. Save Current.sql
            self.migration.save_current_object(
                database,
                info["objectType"],
                info["objectName"],
                definition["definition"],
                description
            )

            # 4. Create migration
            migration = self.migration.create_migration(
                database,
                info["objectType"],
                info["objectName"],
                definition["definition"]
            )

            # 5. Log the change
            self.migration.log_change(
                database,
                info["objectType"],
                info["objectName"],
                info["operation"],
                description,
                migration
            )

            return {
                "success": True
            }

        except Exception as ex:

            connection.rollback()

            return {
                "success": False,
                "error": str(ex)
            }

        finally:
            cursor.close()
            connection.close()

    def validate_dml(self, sql: str):

        sql_upper = sql.strip().upper()

        allowed = [
            "INSERT",
            "UPDATE",
            "DELETE"
        ]

        return any(sql_upper.startswith(word) for word in allowed)

    def execute_dml(self, database: str, query: str):

        if not config_manager.is_dml_allowed():
            return {
                "success": False,
                "error": "DML operations are disabled. Use set_access_policy(allow_dml=True) to allow INSERT, UPDATE and DELETE."
            }

        if not self.validate_dml(query):
            return {
                "success": False,
                "error": "Only INSERT, UPDATE and DELETE are allowed."
            }

        connection = self.connect(database)
        cursor = connection.cursor()

        try:
            cursor.execute(query)
            connection.commit()
            affected = cursor.rowcount

            return {
                "success": True,
                "affected_rows": affected
            }

        except Exception as ex:
            connection.rollback()
            return {
                "success": False,
                "error": str(ex)
            }

        finally:
            cursor.close()
            connection.close()

    def describe_table_script(self, database: str, table: str):

        connection = self.connect(database)
        cursor = connection.cursor()

        try:

            cursor.execute("""
            SELECT
                c.COLUMN_NAME,
                c.DATA_TYPE,
                c.CHARACTER_MAXIMUM_LENGTH,
                c.NUMERIC_PRECISION,
                c.NUMERIC_SCALE,
                c.IS_NULLABLE
            FROM INFORMATION_SCHEMA.COLUMNS c
            WHERE c.TABLE_NAME = ?
            ORDER BY c.ORDINAL_POSITION
            """, table)

            columns = []

            for row in cursor.fetchall():

                datatype = row.DATA_TYPE.upper()

                if row.CHARACTER_MAXIMUM_LENGTH is not None:

                    if row.CHARACTER_MAXIMUM_LENGTH == -1:
                        datatype += "(MAX)"

                    elif datatype in (
                            "VARCHAR",
                            "NVARCHAR",
                            "CHAR",
                            "NCHAR",
                            "BINARY",
                            "VARBINARY"
                    ):
                        datatype += f"({row.CHARACTER_MAXIMUM_LENGTH})"

                elif row.NUMERIC_PRECISION is not None and datatype in (
                        "DECIMAL",
                        "NUMERIC"
                ):

                    datatype += f"({row.NUMERIC_PRECISION},{row.NUMERIC_SCALE})"

                nullable = "NULL" if row.IS_NULLABLE == "YES" else "NOT NULL"

                columns.append(
                    f"    [{row.COLUMN_NAME}] {datatype} {nullable}"
                )

            definition = (
                    f"CREATE TABLE [dbo].[{table}]\n(\n"
                    + ",\n".join(columns)
                    + "\n)"
            )

            return {
                "schema": "dbo",
                "table": table,
                "definition": definition
            }

        finally:
            cursor.close()
            connection.close()