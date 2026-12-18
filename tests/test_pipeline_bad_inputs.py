"""The pipeline must refuse bad source data.

Each case breaks one thing in a private copy of the sample CSVs, runs the
whole pipeline, and checks that it fails. The tests deliberately do not check
the error message or which step stops the run (ingestion, staging or the
quality gate): only that the pipeline does not report success.
"""

from pathlib import Path

import pytest

from tests.pipeline_helpers import SUCCESS_MESSAGE


def replace_once(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} not found in {path.name}; did the sample data change?"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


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


def order_item_references_unknown_product(data_dir: Path) -> None:
    replace_once(data_dir / "order_items.csv", "o3,1,p3,50000", "o3,1,p999,50000")


def order_amount_does_not_match_items(data_dir: Path) -> None:
    # o2 has a single 150000 item; claim the order was worth more.
    replace_once(data_dir / "orders.csv", "o2, c2, delivered,150000", "o2, c2, delivered,999999")


def missing_source_file(data_dir: Path) -> None:
    (data_dir / "products.csv").unlink()


def order_references_missing_customer(data_dir: Path) -> None:
    # o2 still points at c2, but c2 is no longer a known customer.
    replace_once(data_dir / "customers.csv", "c2,Billy,Kalimantan\n", "")


@pytest.mark.parametrize(
    "break_input",
    [
        duplicate_customer_id,
        duplicate_order_item_key,
        order_item_references_unknown_product,
        order_amount_does_not_match_items,
        missing_source_file,
        order_references_missing_customer,
    ],
    ids=lambda func: func.__name__,
)
def test_pipeline_fails_on_bad_input(workspace, break_input):
    break_input(workspace.data_dir)

    result = workspace.run_pipeline()

    assert result.returncode != 0, result.stdout
    assert SUCCESS_MESSAGE not in result.stdout
