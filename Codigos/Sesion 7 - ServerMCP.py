import asyncio
import json
import pyodbc
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

# Configuración de la conexión
SERVER = "localhost\\SQLEXPRESS"
DEFAULT_DATABASE = "AdventureWorks2019"

app = Server("sql-server-mcp")

## La siguiente función es un traductor de ida y vuelta.  
## Recibe un SQL en texto, lo ejecuta contra SQL Server, y devuelve los resultados en un formato que Python puede manejar y Claude puede leer.
## Es el puente real entre los dos mundos.

def execute_query(database: str, query: str):
    """Ejecuta una consulta SQL y devuelve los resultados"""
    try:
        conn_str = (
            f'DRIVER={{ODBC Driver 17 for SQL Server}};'
            f'SERVER={SERVER};'
            f'DATABASE={database};'
            f'Trusted_Connection=yes;'
        )
        conn = pyodbc.connect(conn_str)
        cursor = conn.cursor()
        cursor.execute(query)
        
        # Obtener nombres de columnas
        columns = [column[0] for column in cursor.description] if cursor.description else []
        
        # Obtener resultados
        results = []
        for row in cursor.fetchall():
            results.append(dict(zip(columns, row)))
        
        ## [{"BusinessEntityID": 1, "FirstName": "Ken", "LastName": "Sánchez"},
        ## {"BusinessEntityID": 2, "FirstName": "Adams", "LastName": "Acrombide"},
        ## {"BusinessEntityID": 3, "FirstName": "Kim", "LastName": "John"}]

        conn.close()
        
        return {
            "success": True,
            "rowCount": len(results),
            "columns": columns,
            "data": results ## Almacena todos los resultados
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e) ## Mensaje de Error
        }

# La palabra async indica que esta función es asíncrona. 
# Significa que puede quedarse esperando (por ejemplo, una respuesta de red) sin bloquear todo el programa mientras tanto.

# El siguiente bloque no ejecuta nada. No toca SQL Server.
# Su único trabajo es publicar el menú de lo que este servidor puede hacer. Es la capa de comunicación entre Claude y el resto del script.
# Sin este bloque, Claude no sabría que las herramientas existen.

@app.list_tools()
async def list_tools() -> list[Tool]: ## ¿ue herramientas estan disponibles? 
    """Lista las herramientas disponibles"""
    return [
        Tool(
            name="query_sql_server",
            description="Ejecuta una consulta SQL en SQL Server. Usa esto para consultar bases de datos, tablas, obtener datos, etc.",
            inputSchema={
                "type": "object",
                "properties": {
                    "database": {
                        "type": "string",
                        "description": f"Nombre de la base de datos (default: {DEFAULT_DATABASE})",
                        "default": DEFAULT_DATABASE
                    },
                    "query": {
                        "type": "string",
                        "description": "Consulta SQL a ejecutar (ej: SELECT TOP 5 * FROM Person.Person)"
                    }
                },
                "required": ["query"]
            }
        ),
        Tool(
            name="list_databases",
            description="Lista todas las bases de datos disponibles en SQL Server",
            inputSchema={
                "type": "object",
                "properties": {}
            }
        ),
        Tool(
            name="list_tables",
            description="Lista todas las tablas de una base de datos específica",
            inputSchema={
                "type": "object",
                "properties": {
                    "database": {
                        "type": "string",
                        "description": f"Nombre de la base de datos (default: {DEFAULT_DATABASE})",
                        "default": DEFAULT_DATABASE
                    }
                }
            }
        )
    ]

# Es un semáforo de tres caminos. Según el nombre de la herramienta que llegó, el script toma un camino distinto. 
# Notá que los nombres acá deben coincidir exactamente con los nombres definidos en el bloque 4.

# Si el bloque 4 era el menú, este bloque es la cocina. 
# Cuando Claude elige un plato, este bloque lo prepara: 
# toma los ingredientes (argumentos), ejecuta el SQL correspondiente llamando a execute_query y devuelve el resultado empaquetado y formato adecuado



@app.call_tool() # esta función es la que se ejecuta cuando Claude elige una herramienta y la llama
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    """Ejecuta las herramientas"""
    
    if name == "query_sql_server":
        database = arguments.get("database", DEFAULT_DATABASE)
        query = arguments["query"] # Este argumento es obligatorio
        result = execute_query(database, query)
        
        return [TextContent(
            type="text",
            text=json.dumps(result, indent=2, default=str)
        )]
    
    elif name == "list_databases":
        query = "SELECT name FROM sys.databases ORDER BY name"
        result = execute_query("master", query)
        
        return [TextContent(
            type="text",
            text=json.dumps(result, indent=2, default=str)
        )]
    
    elif name == "list_tables":
        database = arguments.get("database", DEFAULT_DATABASE)
        query = """
        SELECT 
            TABLE_SCHEMA + '.' + TABLE_NAME as FullTableName,
            TABLE_SCHEMA as SchemaName,
            TABLE_NAME as TableName
        FROM INFORMATION_SCHEMA.TABLES 
        WHERE TABLE_TYPE = 'BASE TABLE'
        ORDER BY TABLE_SCHEMA, TABLE_NAME
        """
        result = execute_query(database, query)
        
        return [TextContent(
            type="text",
            text=json.dumps(result, indent=2, default=str)
        )]
    
    else:
        raise ValueError(f"Unknown tool: {name}")
    
# json.dumps() convierte el diccionario de resultados en un texto JSON legible
# indent=2 le da sangría para que sea ordenado visualmente.
# default=str le dice que si encuentra un tipo de dato que no sabe convertir (como una fecha), lo convierta a texto simple


# Último bloque, y el más corto. Pero es el que enciende todo.
# Por convención en Python, main() es el nombre que se le da a la función principal de un programa. 
# Es el punto de partida, el director de orquesta.

# Acá aparece stdio_server, que importaste en el bloque 1. Su trabajo es abrir dos canales de comunicación:
# read_stream → por donde el servidor escucha los mensajes que llegan de Claude
# write_stream → por donde el servidor envía las respuestas de vuelta a Claude

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())

if __name__ == "__main__":
    asyncio.run(main())