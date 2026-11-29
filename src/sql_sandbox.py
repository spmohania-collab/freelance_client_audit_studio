"""SQLite sandbox: load a DataFrame and run ad-hoc SQL queries against it."""
import sqlite3
import pandas as pd


def load_into_sqlite(df: pd.DataFrame, table_name: str = "client_data") -> sqlite3.Connection:
    """
    Load *df* into an in-memory SQLite database as *table_name*.
    Returns the open connection (caller is responsible for closing).
    """
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    df.to_sql(table_name, conn, if_exists="replace", index=False)
    return conn


def run_sql_query(conn: sqlite3.Connection, sql: str) -> pd.DataFrame:
    """
    Execute *sql* against *conn* and return a DataFrame.
    Raises ValueError with a human-friendly message on SQL errors.
    """
    try:
        return pd.read_sql_query(sql, conn)
    except Exception as exc:
        raise ValueError(f"SQL Error: {exc}") from exc
