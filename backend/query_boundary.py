"""Read-only, bounded SQLite execution for Artha's analytics query paths."""

import sqlite3
from contextlib import closing
from pathlib import Path
from time import monotonic

ROW_LIMIT = 100
_RESULT_BYTES = 1024 * 1024
_ALLOWED_FUNCTIONS = frozenset({
    "abs", "avg", "coalesce", "count", "date", "datetime", "ifnull", "length",
    "like", "lower", "max", "min", "nullif", "round", "strftime", "substr", "sum",
    "total", "trim", "upper",
})


def quote_identifier(identifier: str) -> str:
    """Quote one column identifier from the current dataset schema."""
    return '"' + identifier.replace('"', '""') + '"'


def open_readonly(db_path) -> sqlite3.Connection:
    """Open an existing SQLite file without allowing writes or creation."""
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, timeout=1, uri=True)


def read_query(db_path, table_name: str, sql: str) -> tuple[list[str], list[tuple]]:
    """Read one statement from the analytics table; return at most 100 rows."""
    if not isinstance(sql, str) or not sql.strip() or len(sql) > 16_384:
        raise ValueError("Invalid analytics statement")

    read_analytics = False

    def authorize(action, first, second, database, source):
        nonlocal read_analytics
        if action == sqlite3.SQLITE_SELECT:
            return sqlite3.SQLITE_OK
        # For a table-level read such as COUNT(*), SQLite can omit the
        # schema name and pass an empty column name. No temp/attached schema
        # can be created through this connection's authorizer.
        if (action == sqlite3.SQLITE_READ and first == table_name and source is None
                and (database == "main" or (database is None and second == ""))):
            read_analytics = True
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_FUNCTION and second in _ALLOWED_FUNCTIONS:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    with closing(open_readonly(db_path)) as connection:
        connection.execute("PRAGMA query_only = ON")
        connection.execute("PRAGMA trusted_schema = OFF")
        if hasattr(connection, "setlimit"):
            connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, _RESULT_BYTES)
        connection.set_authorizer(authorize)
        deadline = monotonic() + 2
        remaining_callbacks = 5000

        def stop_query():
            nonlocal remaining_callbacks
            remaining_callbacks -= 1
            return remaining_callbacks <= 0 or monotonic() >= deadline

        connection.set_progress_handler(stop_query, 1000)
        cursor = connection.execute(sql)
        if cursor.description is None or not read_analytics:
            raise ValueError("Analytics must read the marketing dataset")
        columns = [item[0] for item in cursor.description]
        rows = []
        remaining_bytes = _RESULT_BYTES
        for _ in range(ROW_LIMIT):
            row = cursor.fetchone()
            if row is None:
                break
            remaining_bytes -= sum(
                len(value.encode("utf-8")) if isinstance(value, str)
                else len(value) if isinstance(value, bytes) else 16
                for value in row
            )
            if remaining_bytes < 0:
                raise ValueError("Analytics result is too large")
            rows.append(row)
        return columns, rows
