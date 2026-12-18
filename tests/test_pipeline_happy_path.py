"""End-to-end tests on the sample data in learning/customer_only/data/.

The expected numbers below were worked out by hand from the CSVs:

    orders:  o1 c1 delivered 100000   items: o1/1 p1  60000, o1/2 p2 40000
             o2 c2 delivered 150000          o2/1 p2 150000
             o3 c1 delivered  50000          o3/1 p3  50000
             o4 c3 Canceled  200000          o4/1 p1 200000
             o5 c3 delivered 210000          o5/1 p2 210000

o4 is canceled, so it is left out of both revenue marts. Numbers are
compared as Python ints so the tests do not care whether a column is
INTEGER, BIGINT or HUGEINT.
"""

import pytest

from tests.pipeline_helpers import SUCCESS_MESSAGE

SOURCE_TABLES = ["raw.customers", "raw.order_items", "raw.orders", "raw.products"]


@pytest.fixture(scope="module")
def db(sample_run):
    """Read-only connection to the database built by ``sample_run``."""
    workspace, result = sample_run
    assert result.returncode == 0, result.stdout
    con = workspace.connect()
    yield con
    con.close()


def test_pipeline_succeeds(sample_run):
    _, result = sample_run
    assert result.returncode == 0, result.stdout
    assert SUCCESS_MESSAGE in result.stdout


def test_outputs_are_written_to_the_configured_paths(sample_run):
    workspace, _ = sample_run
    assert workspace.db_path.exists()
    assert workspace.quality_result_path.exists()


def test_mart_revenue(db):
    rows = db.execute(
        "select customer_id, total_orders, total_revenue from marts.mart_revenue"
    ).fetchall()
    revenue = {customer: (int(orders), int(total)) for customer, orders, total in rows}

    assert revenue == {
        "c1": (2, 150000),  # o1 + o3
        "c2": (1, 150000),  # o2
        "c3": (1, 210000),  # o5 only; o4 is canceled
    }


def test_mart_revenue_by_products(db):
    rows = db.execute(
        "select product_id, product_name, total_revenue"
        " from marts.mart_revenue_by_products"
    ).fetchall()
    revenue = {(product, name): int(total) for product, name, total in rows}

    assert revenue == {
        ("p1", "Keyboard"): 60000,  # o1 only; o4 is canceled
        ("p2", "Mouse"): 400000,  # o1 + o2 + o5
        ("p3", "Coffee Beans"): 50000,  # o3
    }


def test_fact_table_grain(db):
    def count(table: str) -> int:
        return db.execute(f"select count(*) from {table}").fetchone()[0]

    assert count("marts.fact_orders") == 5  # one row per order
    assert count("marts.fact_order_items") == 6  # one row per order item


def test_audit_has_one_row_per_source(db):
    rows = db.execute(
        "select table_name, count(*) from audit.ingestion_runs"
        " group by table_name order by table_name"
    ).fetchall()

    assert rows == [(table, 1) for table in SOURCE_TABLES]


def _read_marts(workspace) -> dict[str, list[tuple]]:
    """Every table in the marts schema, with rows in a stable order."""
    with workspace.connect() as con:
        tables = [
            name
            for (name,) in con.execute(
                "select table_name from information_schema.tables"
                " where table_schema = 'marts' order by table_name"
            ).fetchall()
        ]
        return {
            table: con.execute(f"select * from marts.{table} order by all").fetchall()
            for table in tables
        }


def _audit_row_count(workspace) -> int:
    with workspace.connect() as con:
        return con.execute("select count(*) from audit.ingestion_runs").fetchone()[0]


def test_rerunning_the_pipeline_is_idempotent(workspace):
    first = workspace.run_pipeline()
    assert first.returncode == 0, first.stdout
    marts_after_first = _read_marts(workspace)
    audit_after_first = _audit_row_count(workspace)

    second = workspace.run_pipeline()
    assert second.returncode == 0, second.stdout
    marts_after_second = _read_marts(workspace)
    audit_after_second = _audit_row_count(workspace)

    assert marts_after_first, "expected the marts schema to contain tables"
    assert marts_after_second == marts_after_first
    # The audit log is append-only: one new row per source per run.
    assert audit_after_second - audit_after_first == len(SOURCE_TABLES)
