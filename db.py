"""Database access. The connection string comes from an app setting,
never from the source code."""

import os

import pyodbc


def get_connection():
    connection_string = os.environ.get("SQL_CONNECTION_STRING")
    if not connection_string:
        raise ValueError("SQL_CONNECTION_STRING app setting is missing")
    return pyodbc.connect(connection_string)


def run_query(sql, params=(), fetch="all"):
    """Run a SQL statement and close the connection afterwards.

    fetch="all"    -> list of dicts
    fetch="one"    -> single dict, or None if no row matched
    fetch="none"   -> number of rows affected (for INSERT/UPDATE/DELETE)
    """
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(sql, params)

        if fetch == "all":
            result = _rows_to_dicts(cursor)
        elif fetch == "one":
            result = _row_to_dict(cursor)
        else:
            result = cursor.rowcount

        connection.commit()
        return result
    finally:
        # Always close. An open connection stops the serverless database
        # from auto-pausing, which uses up the free monthly compute.
        connection.close()


def _rows_to_dicts(cursor):
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def _row_to_dict(cursor):
    row = cursor.fetchone()
    if row is None:
        return None
    columns = [column[0] for column in cursor.description]
    return dict(zip(columns, row))
