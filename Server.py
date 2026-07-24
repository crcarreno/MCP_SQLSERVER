from mcp.server.fastmcp import FastMCP
from services.SqlServer import SqlServer

mcp = FastMCP("Graphify MCP")

sql = SqlServer()

'''
    Consultas de objetos en base
'''
@mcp.tool()
def list_databases():
    """
       Lista todas las bases de datos disponibles en el servidor SQL Server.

       Utiliza esta herramienta cuando el usuario quiera conocer qué bases de
       datos existen o cuando necesites identificar la base de datos antes de
       consultar tablas, procedimientos o funciones.

       Devuelve el nombre de cada base de datos disponible.
       """
    return sql.list_databases()

@mcp.tool()
def list_tables(database: str):
    """
        Lista todas las tablas de una base de datos.

        Utiliza esta herramienta cuando el usuario solicite conocer las tablas
        disponibles o antes de inspeccionar la estructura de una tabla específica.

        Devuelve el esquema, el nombre y el tipo de cada tabla.
    """
    return sql.list_tables(database)

@mcp.tool()
def describe_table(database: str, table: str):
    """
        Devuelve la estructura completa de una tabla.

        Utiliza esta herramienta cuando necesites conocer las columnas,
        tipos de datos, longitudes, precisión, si aceptan valores NULL y
        valores por defecto de una tabla.

        Devuelve la definición detallada de todas las columnas.
    """
    return sql.describe_table(database, table)

@mcp.tool()
def list_procedures(database: str):
    """
        Lista todos los procedimientos almacenados de una base de datos.

        Utiliza esta herramienta cuando el usuario quiera conocer los
        procedimientos existentes o antes de analizar uno en particular.

        Devuelve el esquema, nombre, fecha de creación y fecha de modificación.
    """
    return sql.list_procedures(database)

@mcp.tool()
def describe_procedure(database: str, procedure: str):
    """
        Obtiene la definición completa de un procedimiento almacenado.

        Utiliza esta herramienta cuando necesites explicar, analizar,
        optimizar o modificar un procedimiento almacenado.

        Devuelve los parámetros, el código SQL completo, la fecha de creación
        y la fecha de modificación.
    """
    return sql.describe_procedure(database, procedure)

@mcp.tool()
def list_functions(database:str):
    """
        Lista todas las funciones de una base de datos.

        Utiliza esta herramienta cuando el usuario quiera conocer las funciones
        disponibles antes de inspeccionar alguna de ellas.

        Devuelve el esquema, nombre, fecha de creación y fecha de modificación.
    """
    return sql.list_functions(database)

@mcp.tool()
def describe_function(database: str, function: str):
    """
        Obtiene la definición completa de una función SQL.

        Utiliza esta herramienta cuando necesites analizar, explicar,
        optimizar o comprender el funcionamiento de una función.

        Devuelve los parámetros, el código SQL completo, la fecha de creación
        y la fecha de modificación.
    """
    return sql.describe_function(database, function)

@mcp.tool()
def search_tables(database:str,text:str):
    """
        Busca tablas cuyo nombre coincida parcial o totalmente con el texto indicado.

        Utiliza esta herramienta cuando el usuario conozca únicamente una parte
        del nombre de la tabla.

        Devuelve el esquema y el nombre de las tablas encontradas.
    """
    return sql.search_tables(database,text)

@mcp.tool()
def search_columns(database:str,text:str):
    """
        Busca columnas por nombre en todas las tablas de una base de datos.

        Utiliza esta herramienta cuando el usuario pregunte dónde se encuentra
        un campo específico o necesite localizar una columna.

        Devuelve el esquema, la tabla, la columna y el tipo de dato.
    """
    return sql.search_columns(database,text)

@mcp.tool()
def search_procedures(database:str,text:str):
    """
        Busca procedimientos almacenados cuyo nombre coincida parcial o totalmente
        con el texto indicado.

        Utiliza esta herramienta cuando el usuario recuerde solo una parte
        del nombre del procedimiento.

        Devuelve el esquema y el nombre de los procedimientos encontrados.
    """
    return sql.search_procedures(database,text)

@mcp.tool()
def search_text(database:str,text:str):
    """
        Busca un texto dentro del código fuente de procedimientos y funciones.

        Utiliza esta herramienta cuando necesites localizar referencias a una
        tabla, columna, procedimiento, función o cualquier fragmento de código.

        Devuelve los objetos que contienen el texto buscado.
    """
    return sql.search_text(database,text)

@mcp.tool()
def list_foreign_keys(database: str):
    """
    Lista todas las claves foráneas de una base de datos.

    Devuelve las tablas relacionadas, las columnas involucradas y las
    acciones configuradas para UPDATE y DELETE.
    """
    return sql.list_foreign_keys(database)

@mcp.tool()
def find_relationships(database:str,table:str):
    """
    Busca todas las relaciones de una tabla.

    Incluye relaciones entrantes y salientes.
    """
    return sql.find_relationships(database,table)

'''
    Consultas para extracción de datos
'''
@mcp.tool()
def execute_query(database: str, query: str):
    """
    Ejecuta una consulta SQL de solo lectura.

    Solo se permiten SELECT y CTE.
    """
    return sql.execute_query(database, query)

@mcp.tool()
def ping():
    """
    Verifica que el MCP esté funcionando y que exista conexión con SQL Server.
    """
    return sql.ping()


'''
    Creación y edición de objetos
'''
@mcp.tool()
def execute_ddl(database: str, sql_text: str, description: str):
    """
    Ejecuta CREATE y ALTER sobre objetos SQL Server.
    """
    return sql.execute_ddl(
        database,
        sql_text,
        description
    )

@mcp.tool()
def execute_dml(database: str, query: str, confirmed: bool = False):
    """
    Ejecuta INSERT, UPDATE o DELETE sobre datos.

    Requiere confirmed=True como medida de seguridad.
    El agente mustra los datos que se van a modificar o agregar antes de ejecutar.
    El agente debe solicitar confirmación al usuario antes de ejecutar.
    """
    if not confirmed:
        return {
            "success": False,
            "error": "Operación no confirmada. Debes establecer confirmed=True para ejecutar DML."
        }

    return sql.execute_dml(database, query)


if __name__ == "__main__":
    mcp.run()