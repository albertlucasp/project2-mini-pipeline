"""The pipeline must refuse bad source data.

Each case breaks one thing in a private copy of the sample CSVs, runs the
whole pipeline, and checks that it fails for the intended reason: the output
must name the quality check (or the ingestion error) that caught the problem.
A test that only checked the exit code could keep passing after the check it
was written for stopped working, because some other step failed instead.
"""

from pathlib import Path

import pytest

from tests.pipeline_helpers import SUCCESS_MESSAGE

SOURCE_CONTRACT_ERROR = "does not match the source contract"


def replace_once(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} not found in {path.name}; did the sample data change?"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


# --- Keys and relationships -------------------------------------------------


def duplicate_customer_id(data_dir: Path) -> None:
    replace_once(
        data_dir / "customers.csv",
        "c2,Billy,Kalimantan",
        "c2,Billy,Kalimantan\nc2,Billy Again,Kalimantan",
    )


def duplicate_order_item_key(data_dir: Path) -> None:
    # Renumber o1's second item so (o1, 1) appears twice. The item prices
    # still add up to the order amount, so only the key is wrong.
    replace_once(data_dir / "order_items.csv", "o1,2,p2,40000", "o1,1,p2,40000")


def blank_customer_key(data_dir: Path) -> None:
    # A whitespace-only id is not NULL in raw, but staging trims it to NULL.
    replace_once(
        data_dir / "customers.csv",
        "c3,Clara,Manado",
        "c3,Clara,Manado\n  ,Ghost,Jakarta",
    )


def order_item_references_unknown_product(data_dir: Path) -> None:
    replace_once(data_dir / "order_items.csv", "o3,1,p3,50000", "o3,1,p999,50000")


def order_references_missing_customer(data_dir: Path) -> None:
    # o2 still points at c2, but c2 is no longer a known customer.
    replace_once(data_dir / "customers.csv", "c2,Billy,Kalimantan\n", "")


# --- Amounts and statuses ---------------------------------------------------


def order_amount_does_not_match_items(data_dir: Path) -> None:
    # o2 has a single 150000 item; claim the order was worth more.
    replace_once(data_dir / "orders.csv", "o2, c2, delivered,150000", "o2, c2, delivered,999999")


def order_status_typo(data_dir: Path) -> None:
    # Revenue only counts 'delivered', so a typo would silently drop o1.
    replace_once(data_dir / "orders.csv", "o1, c1, delivered,", "o1, c1, delivred,")


def missing_order_amount(data_dir: Path) -> None:
    replace_once(data_dir / "orders.csv", "o3, c1, delivered,50000", "o3, c1, delivered,")


def missing_item_price(data_dir: Path) -> None:
    # Blank o1's second item and lower the order total to match, so the
    # order-to-items reconciliation still passes and only the null is wrong.
    replace_once(data_dir / "order_items.csv", "o1,2,p2,40000", "o1,2,p2,")
    replace_once(data_dir / "orders.csv", "o1, c1, delivered,100000", "o1, c1, delivered,60000")


def negative_amounts(data_dir: Path) -> None:
    # A refund booked as a negative order. Order and item still reconcile.
    replace_once(data_dir / "orders.csv", "o3, c1, delivered,50000", "o3, c1, delivered,-50000")
    replace_once(data_dir / "order_items.csv", "o3,1,p3,50000", "o3,1,p3,-50000")


# --- File shape -------------------------------------------------------------


def missing_source_file(data_dir: Path) -> None:
    (data_dir / "products.csv").unlink()


def renamed_header_column(data_dir: Path) -> None:
    replace_once(data_dir / "orders.csv", "order_amount", "amount")


def row_with_extra_field(data_dir: Path) -> None:
    replace_once(data_dir / "order_items.csv", "o2,1,p2,150000", "o2,1,p2,150000,oops")


def case(break_input, expected_in_output: str):
    return pytest.param(break_input, expected_in_output, id=break_input.__name__)


@pytest.mark.parametrize(
    ("break_input", "expected_in_output"),
    [
        case(duplicate_customer_id, "raw_customers_primary_key_unique"),
        case(duplicate_order_item_key, "raw_order_items_primary_key_unique"),
        case(blank_customer_key, "dim_customers_customer_id_not_null"),
        case(order_item_references_unknown_product, "fact_order_items_products_relationship"),
        case(order_references_missing_customer, "fact_orders_customers_relationship"),
        case(order_amount_does_not_match_items, "orders_reconcile_to_order_items"),
        case(order_status_typo, "fact_orders_order_status_accepted_values"),
        case(missing_order_amount, "fact_orders_order_amount_not_null"),
        case(missing_item_price, "fact_order_items_item_price_not_null"),
        case(negative_amounts, "fact_orders_order_amount_non_negative"),
        case(missing_source_file, "Required source file does not exist"),
        case(renamed_header_column, SOURCE_CONTRACT_ERROR),
        case(row_with_extra_field, SOURCE_CONTRACT_ERROR),
    ],
)
def test_pipeline_fails_on_bad_input(workspace, break_input, expected_in_output):
    break_input(workspace.data_dir)

    result = workspace.run_pipeline()

    assert result.returncode != 0, result.stdout
    assert SUCCESS_MESSAGE not in result.stdout
    assert expected_in_output in result.stdout, result.stdout
