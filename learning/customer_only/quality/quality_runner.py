import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import duckdb

from learning.customer_only.raw_files import EXPECTED_RAW_FILES
from learning.customer_only.utility import get_connection


BASE_DIR = Path(__file__).resolve().parent
QUALITY_SQL_PATH = BASE_DIR / "data_quality.sql"
RESULT_PATH = Path(
    os.environ.get("MINI_PIPELINE_QUALITY_RESULT_PATH")
    or BASE_DIR / "data_quality_result.txt"
)


@dataclass(frozen=True)
class CheckResult:
    check_name: str
    status: str  # "pass", "fail" or "error"
    note: str = ""

    def describe(self) -> str:
        return f"{self.check_name} ({self.note})" if self.note else self.check_name


def build_contract_queries() -> list[str]:
    queries = []

    for raw_file in EXPECTED_RAW_FILES:
        check_prefix = raw_file.table_name.replace(".", "_")
        queries.append(
            f"""
            select
                '{check_prefix}_has_rows' as check_name,
                case when count(*) > 0 then 'pass' else 'fail' end as status
            from {raw_file.table_name}
            """
        )

        if not raw_file.primary_key:
            continue

        key_columns = ", ".join(raw_file.primary_key)
        null_predicate = " or ".join(
            f"{column} is null" for column in raw_file.primary_key
        )
        queries.append(
            f"""
            select
                '{check_prefix}_primary_key_not_null' as check_name,
                case when count(*) = 0 then 'pass' else 'fail' end as status
            from {raw_file.table_name}
            where {null_predicate}
            """
        )
        queries.append(
            f"""
            select
                '{check_prefix}_primary_key_unique' as check_name,
                case when count(*) = 0 then 'pass' else 'fail' end as status
            from (
                select {key_columns}
                from {raw_file.table_name}
                group by {key_columns}
                having count(*) > 1
            ) duplicate_keys
            """
        )

    return queries


def load_sql_queries(con: duckdb.DuckDBPyConnection) -> list[str]:
    # Let DuckDB's own parser split the file. Splitting on ";" breaks as soon
    # as a comment or a string literal contains a semicolon.
    sql_text = QUALITY_SQL_PATH.read_text(encoding="utf-8")
    return [statement.query for statement in con.extract_statements(sql_text)]


def expected_check_name(query: str, position: int) -> str:
    # Gives a name to a check whose query errors or returns nothing usable.
    match = re.search(r"'(\w+)'\s+as\s+check_name", query, re.IGNORECASE)
    return match.group(1) if match else f"query_{position}"


def first_line(error: Exception) -> str:
    return str(error).splitlines()[0]


def run_check(
    con: duckdb.DuckDBPyConnection, query: str, position: int
) -> tuple[list[CheckResult], list[str]]:
    """Run one check query and return its results plus detail lines.

    Fail closed: only a row whose status is exactly 'pass' counts as a pass.
    An error, no rows, or any other status is reported as a problem.
    """
    name = expected_check_name(query, position)
    details = [f"Query: {query}"]

    try:
        rows = con.execute(query).fetchall()
    except duckdb.Error as error:
        details.append(f"Error: {error}")
        return [CheckResult(name, "error", first_line(error))], details

    columns = [column[0] for column in con.description or []]
    details.append(f"Columns: {columns}")
    details.append(f"Rows: {rows}")

    if "check_name" not in columns or "status" not in columns:
        note = "query must return check_name and status columns"
        return [CheckResult(name, "fail", note)], details

    if not rows:
        return [CheckResult(name, "fail", "query returned no rows")], details

    name_index = columns.index("check_name")
    status_index = columns.index("status")
    results = []

    for row in rows:
        check_name = row[name_index] or name
        status = row[status_index]

        if status in ("pass", "fail"):
            results.append(CheckResult(check_name, status))
        else:
            note = f"status must be 'pass' or 'fail', got {status!r}"
            results.append(CheckResult(check_name, "fail", note))

    return results, details


def summary_lines(results: list[CheckResult]) -> list[str]:
    passed = sum(result.status == "pass" for result in results)
    failed = sum(result.status == "fail" for result in results)
    errors = sum(result.status == "error" for result in results)

    lines = [
        f"Summary: {len(results)} checks, {passed} passed, "
        f"{failed} failed, {errors} errors",
        "",
    ]
    for result in results:
        lines.append(f"{result.status.upper():<5}  {result.describe()}")

    return lines


def main() -> None:
    results = []
    details = []

    con = get_connection()

    try:
        queries = build_contract_queries()

        try:
            queries.extend(load_sql_queries(con))
        except duckdb.Error as error:
            # None of the file's checks can run, so the whole file is an error.
            results.append(
                CheckResult(QUALITY_SQL_PATH.name, "error", first_line(error))
            )
            details.extend([f"Could not parse {QUALITY_SQL_PATH}: {error}", ""])

        for position, query in enumerate(queries, start=1):
            query_results, query_details = run_check(con, query.strip(), position)
            results.extend(query_results)
            details.extend(query_details)
            details.append("")
    finally:
        con.close()

    report = summary_lines(results) + ["", "Details", ""] + details
    RESULT_PATH.write_text("\n".join(report), encoding="utf-8")

    problems = [result for result in results if result.status != "pass"]

    if problems:
        print(
            f"Data quality checks failed: {len(problems)} of "
            f"{len(results)} checks did not pass"
        )
        for result in problems:
            print(f"  {result.status.upper()}: {result.describe()}")
        print(f"Details: {RESULT_PATH}")
        sys.exit(1)

    print(f"Data quality checks passed ({len(results)} checks)")


if __name__ == "__main__":
    main()
