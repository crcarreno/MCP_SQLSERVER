from .services.ConfigManager import ConfigManager, config_manager


def refresh():
    """
    Reloads values from config.json.
    Call it after updating the configuration at runtime.
    """
    global SERVER, DRIVER, SQL_REPOSITORY

    config = config_manager.load()

    SERVER = config.get("server", "")
    DRIVER = config.get("driver", "ODBC Driver 18 for SQL Server")
    SQL_REPOSITORY = config.get("sql_repository", "")


# Initial values when the module is imported
refresh()
