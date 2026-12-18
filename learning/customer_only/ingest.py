from pathlib import Path

from learning.customer_only.raw_files import EXPECTED_RAW_FILES, RawFile
from learning.customer_only.utility import DATA_DIR, get_connection

def check_columns(raw_file: RawFile, csv_path: Path, columns: list[str]) -> None:
    missing = [column for column in raw_file.columns if column not in columns]
    unexpected = [column for column in columns if column not in raw_file.columns]

    if missing or unexpected:
        raise ValueError(
            f"{csv_path} does not match the source contract for {raw_file.table_name}: "
            f"missing columns {missing}, unexpected columns {unexpected}. "
            "Check the header row, and that every row has the same number of fields."
        )

def ingest_raw_files() -> None:
    loaded = []

    # The with block closes the connection even when an error is raised.
    # Every source loads in one transaction, so if any file fails, closing
    # without a commit rolls back all raw tables and audit rows of this run.
    with get_connection() as con:
        con.begin()

        con.execute("create schema if not exists raw")
        con.execute("create schema if not exists audit")

        con.execute(
            """
            create table if not exists audit.ingestion_runs
            (
                table_name varchar,
                source_file varchar,
                row_count integer,
                loaded_at timestamp
            )
            """
        )

        for raw_file in EXPECTED_RAW_FILES:
            csv_path = DATA_DIR / raw_file.file_name
            table_name = raw_file.table_name

            if not csv_path.exists():
                raise FileNotFoundError(f"Required source file does not exist: {csv_path}")

            # Raw keeps every value as text, exactly as it is in the file, so
            # raw column types never change with the data. Staging does all
            # trimming and type casting.
            con.execute(
                f"""
                create or replace table {table_name} as
                select *
                from read_csv(?, header = true, all_varchar = true)
                """,
                [str(csv_path)],
            )

            description = con.execute(f"select * from {table_name} limit 0").description
            check_columns(raw_file, csv_path, [column[0] for column in description])

            row_count = con.execute(f"select count(*) from {table_name}").fetchone()[0]

            con.execute(
                """
                insert into audit.ingestion_runs
                select
                    ? as table_name,
                    ? as source_file,
                    ? as row_count,
                    current_timestamp as loaded_at
                """,
                [table_name, str(csv_path), row_count],
            )
            loaded.append((table_name, row_count))

        con.commit()

    for table_name, row_count in loaded:
        print(f"Loaded {table_name} with {row_count} rows")

if __name__ == "__main__":
    ingest_raw_files()
