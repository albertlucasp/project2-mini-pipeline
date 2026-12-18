from dataclasses import dataclass

@dataclass(frozen=True)
class RawFile:
    table_name: str
    file_name: str
    primary_key: tuple[str, ...]
    # The exact header the CSV must have. Ingestion fails if a column is
    # missing or an unexpected one appears.
    columns: tuple[str, ...]

EXPECTED_RAW_FILES = (
    RawFile(
        table_name="raw.customers",
        file_name="customers.csv",
        primary_key=("customer_id",),
        columns=("customer_id", "customer_name", "customer_city"),
    ),
    RawFile(
        table_name="raw.orders",
        file_name="orders.csv",
        primary_key=("order_id",),
        columns=("order_id", "customer_id", "order_status", "order_amount"),
    ),
    RawFile(
        table_name="raw.order_items",
        file_name="order_items.csv",
        primary_key=("order_id", "order_item_id",),
        columns=("order_id", "order_item_id", "product_id", "item_price"),
    ),
    RawFile(
        table_name="raw.products",
        file_name="products.csv",
        primary_key=("product_id",),
        columns=("product_id", "product_name", "product_category"),
    ),
)
