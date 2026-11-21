"""Data access layer: connects to PostgreSQL through ODBC (pyodbc)."""
import configparser
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
import pyodbc

CONFIG_PATH = Path(__file__).with_name("config.ini")


def _connection_string(role):
    """Read config.ini and build the ODBC connection string for the given role."""
    config = configparser.ConfigParser()
    if not config.read(CONFIG_PATH, encoding="utf-8"):
        raise FileNotFoundError("app/config.ini not found. Copy config.example.ini as config.ini.")
    db = config["database"]
    user = config[f"role.{role}"]
    return (
        f"DRIVER={{{db['driver']}}};SERVER={db['host']};PORT={db['port']};"
        f"DATABASE={db['name']};UID={user['user']};PWD={user['password']};"
    )


@contextmanager
def connect(role):
    """Open a connection as the role's database user and always close it afterwards."""
    conn = pyodbc.connect(_connection_string(role), autocommit=False)
    try:
        yield conn
    finally:
        conn.close()


def query(role, sql, params=()):
    """Run a SELECT and return the result as a pandas DataFrame."""
    with connect(role) as conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        columns = [col[0] for col in cur.description]
        rows = [tuple(row) for row in cur.fetchall()]
        conn.rollback()  # read only, nothing to save
    return pd.DataFrame(rows, columns=columns)


def execute(role, sql, params=()):
    """Run a single INSERT/UPDATE/DELETE and commit it.
    Returns the number of affected rows."""
    with connect(role) as conn:
        cur = conn.cursor()
        try:
            cur.execute(sql, params)
            count = cur.rowcount
            conn.commit()
            return count
        except Exception:
            conn.rollback()
            raise


@contextmanager
def transaction(role):
    """Use for operations that change several tables together.
    COMMIT if the block finishes without errors, ROLLBACK on any error."""
    with connect(role) as conn:
        cur = conn.cursor()
        try:
            yield cur
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def error_text(error):
    """Extract PostgreSQL's own message from a long ODBC error."""
    message = error.args[1] if len(error.args) > 1 else str(error)
    if "ERROR:" in message:
        message = message.split("ERROR:", 1)[1]
    return message.split(";\nError while executing")[0].strip()