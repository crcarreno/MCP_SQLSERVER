from pathlib import Path
from datetime import datetime
from .ConfigManager import config_manager
import json
import re


class MigrationService:

    @property
    def root(self) -> Path:
        sql_repository = config_manager.get_sql_repository()

        if not sql_repository:
            raise ValueError(
                "sql_repository is not configured. "
                "Set it with set_config or configure_connection before running DDL."
            )

        return Path(sql_repository)

    def ensure_structure(self, database: str):

        folders = [
            "Procedures",
            "Functions",
            "Views",
            "Tables",
            "Migrations/Procedures",
            "Migrations/Functions",
            "Migrations/Views",
            "Migrations/Tables",
            "Logs"
        ]

        db = self.root / database

        for folder in folders:
            (db / folder).mkdir(parents=True, exist_ok=True)

    def save_current_object(
            self,
            database,
            object_type,
            object_name,
            definition,
            description,
            author="unknow"
    ):

        folder = self.get_object_folder(
            database,
            object_type,
            object_name
        )

        current = folder / "Current.sql"

        existing_history = ""
        existing_version = 0

        if current.exists():
            existing_content = current.read_text(encoding="utf-8")
            pattern = re.compile(
                r"/\*{5,}\s*HISTORY(.*?)END_HISTORY\s*\*+/",
                re.DOTALL | re.IGNORECASE
            )
            match = pattern.search(existing_content)
            if match:
                existing_history = match.group(1)
                versions = re.findall(r"Version\s*:\s*(\d+)", existing_history, re.IGNORECASE)
                if versions:
                    existing_version = max(map(int, versions))

        definition = self.update_ai_history(
            definition,
            description,
            author,
            existing_history,
            existing_version
        )

        with open(current, "w", encoding="utf-8") as f:
            f.write(definition)

    def create_migration(
            self,
            database,
            object_type,
            object_name,
            sql
    ):

        folder = (
                self.root /
                database /
                "Migrations" /
                (object_type.title() + "s")
        )

        today = datetime.now().strftime("%Y%m%d")

        files = list(folder.glob(f"{today}_*.sql"))

        number = len(files) + 1

        filename = f"{today}_{number:03}_{object_name}.sql"

        path = folder / filename

        with open(path, "w", encoding="utf-8") as f:
            f.write(sql)

        return path

    def log_change(
            self,
            database,
            object_type,
            object_name,
            operation,
            description,
            migration
    ):

        log = self.root / database / "Logs" / "Changes.jsonl"

        record = {
            "date": datetime.now().isoformat(),
            "database": database,
            "objectType": object_type,
            "object": object_name,
            "operation": operation,
            "description": description,
            "migration": migration.name
        }

        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False))

            f.write("\n")

    def update_ai_history(
            self,
            definition: str,
            description: str,
            author: str = "unknow",
            existing_history: str = "",
            existing_version: int = 0
    ) -> str:

        today = datetime.now().strftime("%Y-%m-%d")

        pattern = re.compile(
            r"/\*{5,}\s*HISTORY(.*?)END_HISTORY\s*\*+/",
            re.DOTALL | re.IGNORECASE
        )

        match = pattern.search(definition)

        version = 1
        history = ""

        if match:
            history = match.group(1)
            versions = re.findall(r"Version\s*:\s*(\d+)", history, re.IGNORECASE)
            if versions:
                version = max(map(int, versions)) + 1
            definition = pattern.sub("", definition).rstrip()

        if existing_version >= version:
            version = existing_version + 1
            history = existing_history
        elif existing_history and not history:
            history = existing_history

        entry = f"""
        Version : {version}
        Date    : {today}
        Author  : {author}
        Summary : {description}

        --------------------------------------------------
        """

        history = entry + history.strip()

        block = f"""

        /******************************************************************************
        HISTORY

        {history}

        END_HISTORY
        ******************************************************************************/
        """

        return definition.rstrip() + block

    def get_object_folder(self, database: str, object_type: str, object_name: str):

        folder = object_type.title() + "s"

        path = self.root / database / folder / object_name

        path.mkdir(parents=True, exist_ok=True)

        return path
