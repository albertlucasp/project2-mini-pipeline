import os
from pathlib import Path

import duckdb

BASE_DIR = Path(__file__).resolve().parent

# Paths can be overridden with environment variables so tests and parallel
# runs can point the pipeline at their own database and source files.
DUCKDB_PATH = Path(os.environ.get("MINI_PIPELINE_DB_PATH") or BASE_DIR / "customers.duckdb")
DATA_DIR = Path(os.environ.get("MINI_PIPELINE_DATA_DIR") or BASE_DIR / "data")


def get_connection() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(DUCKDB_PATH))


def create_schema_if_not_exists(con: duckdb.DuckDBPyConnection, schema: str) -> None:
    con.execute(f"create schema if not exists {schema}")


def total_row_count(con: duckdb.DuckDBPyConnection, query: str) -> int:
    return con.execute(query).fetchone()[0]
