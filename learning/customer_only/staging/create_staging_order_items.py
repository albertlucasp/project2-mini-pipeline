from learning.customer_only.utility import (
    create_schema_if_not_exists,
    get_connection,
    total_row_count,
)

def main() -> None:
    with get_connection() as con:
        create_schema_if_not_exists(con, schema="staging")

        # nullif turns a blank key into NULL, so the not-null checks catch it.
        # Money is bigint: a 32-bit integer overflows above about 2.1 billion.
        con.execute(
            """
            create or replace table staging.stg_order_items as
            select
                nullif(trim(order_id), '') as order_id,
                cast(order_item_id as integer) as order_item_id,
                nullif(trim(product_id), '') as product_id,
                cast(item_price as bigint) as item_price
            from raw.order_items
            """
        )

        row_count = total_row_count(con, "select count(*) from staging.stg_order_items")
        print(f"Created staging.stg_order_items with {row_count} rows")

if __name__ == "__main__":
    main()
