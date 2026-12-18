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
            create or replace table staging.stg_orders as
            select
                nullif(trim(order_id), '') as order_id,
                nullif(trim(customer_id), '') as customer_id,
                lower(trim(order_status)) as order_status,
                cast(order_amount as bigint) as order_amount
            from raw.orders
            """
        )

        row_count = total_row_count(con, "select count(*) from staging.stg_orders")
        print(f"Created staging.stg_orders with {row_count} rows")

if __name__ == "__main__":
    main()
