from learning.customer_only.utility import (
    create_schema_if_not_exists,
    get_connection,
    total_row_count,
)

def main() -> None:
    with get_connection() as con:
        create_schema_if_not_exists(con, schema="staging")

        # nullif turns a blank key into NULL, so the not-null checks catch it.
        con.execute(
            """
            create or replace table staging.stg_products as
            select
                nullif(trim(product_id), '') as product_id,
                trim(product_name) as product_name,
                upper(trim(product_category)) as product_category
            from raw.products
            """
        )

        row_count = total_row_count(con, "select count(*) from staging.stg_products")
        print(f"Created staging.stg_products with {row_count} rows")

if __name__ == "__main__":
    main()
