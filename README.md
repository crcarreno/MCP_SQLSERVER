# MCP SQL Server

MCP (Model Context Protocol) para gestión de bases de datos SQL Server. Expone herramientas de consulta, análisis y modificación de objetos de base de datos mediante FastMCP.

---

## Configuración

| Variable | Descripción                                       |
|---|---------------------------------------------------|
| `SERVER` | Servidor SQL Server (127.0.0.1:1433)              |
| `DRIVER` | ODBC Driver 18 for SQL Server                     |
| `SQL_REPOSITORY` | Ruta donde se persisten migraciones y Current.sql |

---

## Herramientas MCP (Server.py)

### Exploración de objetos

| Herramienta | Parámetros | Descripción |
|---|---|---|
| `ping` | — | Verifica conectividad con SQL Server |
| `list_databases` | — | Lista todas las bases activas |
| `list_tables` | database | Lista tablas de una base |
| `describe_table` | database, table | Columnas, tipos, nulos, defaults |
| `list_procedures` | database | Lista procedimientos almacenados |
| `describe_procedure` | database, procedure | Código fuente y parámetros del SP |
| `list_functions` | database | Lista funciones |
| `describe_function` | database, function | Código fuente y parámetros de la función |
| `search_tables` | database, text | Busca tablas por nombre parcial (LIKE) |
| `search_columns` | database, text | Busca columnas por nombre en todas las tablas |
| `search_procedures` | database, text | Busca SP por nombre parcial |
| `search_text` | database, text | Busca texto en definiciones de SP/funciones |
| `list_foreign_keys` | database | Lista todas las FK de la base |
| `find_relationships` | database, table | Relaciones entrantes y salientes de una tabla |

### Manipulación de datos

| Herramienta | Parámetros | Descripción |
|---|---|---|
| `execute_query` | database, query | SELECT o CTE (solo lectura con validación) |
| `execute_dml` | database, query, confirmed | INSERT/UPDATE/DELETE (requiere confirmed=True) |
| `execute_ddl` | database, sql_text, description | CREATE/ALTER con migración automática |

---

## Clase SqlServer (services/SqlServer.py)

Métodos privados de validación y parseo:

| Método | Parámetros | Descripción |
|---|---|---|
| `connect` | database="dbWaste2" | Abre conexión pyodbc con Trusted_Connection |
| `ping` | — | SELECT @@SERVERNAME, retorna éxito/error |
| `list_databases` | — | SELECT FROM sys.databases WHERE state=0 |
| `list_tables` | database | SELECT FROM INFORMATION_SCHEMA.TABLES |
| `describe_table` | database, table | SELECT FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME=? |
| `list_procedures` | database | JOIN sys.procedures + sys.schemas |
| `describe_procedure` | database, procedure | sys.procedures + sys.sql_modules + sys.parameters |
| `list_functions` | database | sys.objects WHERE type IN ('FN','IF','TF') |
| `describe_function` | database, function | sys.objects + sys.sql_modules + sys.parameters |
| `search_tables` | database, text | INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME LIKE '%text%' |
| `search_columns` | database, text | INFORMATION_SCHEMA.COLUMNS WHERE COLUMN_NAME LIKE '%text%' |
| `search_procedures` | database, text | sys.procedures WHERE name LIKE '%text%' |
| `search_text` | database, text | sys.sql_modules WHERE definition LIKE '%text%' |
| `list_foreign_keys` | database | sys.foreign_keys + sys.foreign_key_columns + sys.tables + sys.columns |
| `find_relationships` | database, table | Misma lógica que FK pero filtra por tabla y agrega Direction (INCOMING/OUTGOING) |
| `validate_query` | query | Rechaza INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, TRUNCATE, MERGE. Solo SELECT/WITH |
| `execute_query` | database, query | Valida, ejecuta, retorna array de dicts |
| `parse_ddl` | sql | Regex para extraer operation, objectType, schema, objectName del DDL |
| `validate_ddl` | sql | Verifica que empiece con CREATE/ALTER PROCEDURE|FUNCTION|VIEW|TABLE |
| `execute_ddl` | database, sql, description | Valida, ejecuta, persiste Current.sql, crea migración, loggea cambio |
| `validate_dml` | sql | Verifica que empiece con INSERT, UPDATE o DELETE |
| `execute_dml` | database, query | Valida, ejecuta, retorna filas afectadas |
| `describe_table_script` | database, table | Genera script CREATE TABLE a partir de INFORMATION_SCHEMA.COLUMNS |

---

## Clase MigrationService (services/MigrationServices.py)

| Método | Parámetros | Descripción |
|---|---|---|
| `__init__` | — | Inicializa root = Path(SQL_REPOSITORY) |
| `ensure_structure` | database | Crea carpetas Procedures, Functions, Views, Tables, Migrations/, Logs/ |
| `save_current_object` | database, object_type, object_name, definition, description, author | Guarda Current.sql con bloque HISTORY versionado |
| `create_migration` | database, object_type, object_name, sql | Crea archivo YYYYMMDD_NNN_Nombre.sql en Migrations/ |
| `log_change` | database, object_type, object_name, operation, description, migration | Append a Logs/Changes.jsonl |
| `update_ai_history` | definition, description, author, existing_history, existing_version | Inyecta/complementa bloque HISTORY en el SQL |
| `get_object_folder` | database, object_type, object_name | Retorna Path a la carpeta del objeto, creándola si no existe |

---

## Flujo DDL (execute_ddl)

```
1. Validar: no DROP, solo CREATE/ALTER de PROCEDURE|FUNCTION|VIEW|TABLE
2. Parsear DDL → extraer operación, tipo, schema, nombre
3. Ejecutar SQL en transacción
4. Commit
5. MigrationService.ensure_structure(database)
6. Recuperar definición actual del objeto desde SQL Server
7. MigrationService.save_current_object() → Current.sql con HISTORY
8. MigrationService.create_migration() → archivo versionado
9. MigrationService.log_change() → Changes.jsonl
```

---

## Documentación adicional

```bash
pip install -r requirements.txt
python Server.py
```