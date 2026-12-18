"""Inputs that are unusual but valid, and failures that must not leave a mess."""

from tests.test_pipeline_bad_inputs import replace_once


def test_amounts_above_32_bit_range_are_supported(workspace):
    # 3 billion does not fit in a 32-bit INTEGER (max about 2.1 billion).
    replace_once(workspace.data_dir / "orders.csv", "o5, c3, delivered,210000", "o5, c3, delivered,3000000000")
    replace_once(workspace.data_dir / "order_items.csv", "o5,1,p2,210000", "o5,1,p2,3000000000")

    result = workspace.run_pipeline()
    assert result.returncode == 0, result.stdout

    with workspace.connect() as con:
        customer_revenue = con.execute(
            "select total_revenue from marts.mart_revenue where customer_id = 'c3'"
        ).fetchone()[0]
        product_revenue = con.execute(
            "select total_revenue from marts.mart_revenue_by_products where product_id = 'p2'"
        ).fetchone()[0]

    assert int(customer_revenue) == 3_000_000_000
    assert int(product_revenue) == 40_000 + 150_000 + 3_000_000_000


def test_failed_ingest_keeps_the_previous_raw_data(workspace):
    first = workspace.run_pipeline()
    assert first.returncode == 0, first.stdout

    # Next delivery: customers.csv gains a row, but products.csv is missing.
    replace_once(workspace.data_dir / "customers.csv", "c3,Clara,Manado", "c3,Clara,Manado\nc4,Dina,Bandung")
    (workspace.data_dir / "products.csv").unlink()

    second = workspace.run_pipeline()
    assert second.returncode != 0, second.stdout

    # Ingestion loads all sources in one transaction, so the failed run must
    # not leave the new customers next to the old products, or audit rows
    # for a load that never completed.
    with workspace.connect() as con:
        customers = con.execute("select count(*) from raw.customers").fetchone()[0]
        audit_rows = con.execute("select count(*) from audit.ingestion_runs").fetchone()[0]

    assert customers == 3
    assert audit_rows == 4
