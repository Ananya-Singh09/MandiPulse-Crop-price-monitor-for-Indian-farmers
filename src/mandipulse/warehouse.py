"""Thin wrapper around a local DuckDB file that acts as the warehouse."""

from __future__ import annotations

import re
from pathlib import Path

import duckdb
import pandas as pd

from .config import WAREHOUSE_PATH

_TABLE_NAME = re.compile(r"^[a-z_][a-z0-9_]*$")


def connect(path: Path = WAREHOUSE_PATH, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    path = Path(path)
    if not read_only:
        path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path), read_only=read_only)


def write_table(con: duckdb.DuckDBPyConnection, name: str, df: pd.DataFrame) -> None:
    """Replace a table with the contents of a DataFrame (full refresh)."""
    if not _TABLE_NAME.match(name):
        raise ValueError(f"Invalid table name: {name!r}")
    con.register("_incoming", df)
    try:
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM _incoming")
    finally:
        con.unregister("_incoming")


def query(con: duckdb.DuckDBPyConnection, sql: str, params: list | None = None) -> pd.DataFrame:
    return con.execute(sql, params or []).df()
