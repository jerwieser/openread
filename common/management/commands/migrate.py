"""Migrate, and adopt an existing OpenRead database instead of refusing it.

The FastAPI app already created these tables. ``users`` is kept: every shelf,
track, reflection and message points at a reader. The other rows are kept as
they are. A new database still gets the tables from the migrations.
"""

from django.core.management.commands.migrate import Command as MigrateCommand
from django.db import DEFAULT_DB_ALIAS, connections
from django.db.utils import OperationalError, ProgrammingError

from common.legacy import adopt_legacy_schema, finish_legacy_schema, legacy_schema


class Command(MigrateCommand):
    def handle(self, *args, **options):
        database = options.get("database") or DEFAULT_DB_ALIAS
        connection = connections[database]
        adopting = False
        try:
            connection.ensure_connection()
            adopting = legacy_schema(connection)
        except (OperationalError, ProgrammingError):
            adopting = False
        if adopting:
            self.stdout.write(
                "Keeping the existing catalogue, shelves, tracks and messages. "
                "Reader accounts stay so that data keeps its owner."
            )
            adopt_legacy_schema(connection)
        # Initial migrations only create a table when it is not already there.
        options["fake_initial"] = True
        result = super().handle(*args, **options)
        try:
            connection.ensure_connection()
            finish_legacy_schema(connection)
        except (OperationalError, ProgrammingError):
            pass
        return result
