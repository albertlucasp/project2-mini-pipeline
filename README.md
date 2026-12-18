# Mini Data Pipeline: Milestone 3

A four-source DuckDB pipeline for learning source contracts, layered data
modeling, fact-table grain, reconciliation, and quality gates.

## Architecture

```text
customers.csv  orders.csv  order_items.csv  products.csv
                         |
                         v
               raw schema + audit log
                         |
                         v
                  staging schema
                         |
                         v
        dim_customers       dim_products
        fact_orders         fact_order_items
                         |
                         v
          mart_revenue      mart_revenue_by_products
                         |
                         v
             contract and SQL quality checks
```

## Declared Grain

The fact tables intentionally represent different business events:

| Table | Grain | Additive measure |
| --- | --- | --- |
| `marts.fact_orders` | One row per `order_id` | `order_amount` |
| `marts.fact_order_items` | One row per `(order_id, order_item_id)` | `item_price` |

Order-level measures must not be summed after joining directly to order-item
rows. The revenue mart therefore derives from `fact_orders`.

## Step-by-Step Build Process

This milestone was built incrementally from the earlier customers-and-orders
pipeline:

1. Added `order_items.csv` and `products.csv` as new source data.
2. Reorganized the project into `data`, `staging`, `marts`, and `quality`
   directories.
3. Created `utility.py` so every pipeline step uses the same DuckDB path,
   connection helper, schema helper, and row-count helper.
4. Expanded `raw_files.py` so each source contract contains its fully
   qualified raw table name, expected file name, and primary key.
5. Updated ingestion to load every source contract through one loop and record
   each load in the audit table.
6. Created staging models for customers, orders, order items, and products,
   including trimming, case normalization, and type casting.
7. Separated the two fact grains:
   - `fact_orders`: one row per order.
   - `fact_order_items`: one row per item line within an order.
8. Added the new staging, dimension, fact, mart, and quality steps to the
   pipeline orchestrator in dependency order.
9. Built two business outputs:
   - customer revenue from the order-grain fact;
   - product revenue from the order-item-grain fact.
10. Added quality checks for source-contract keys, fact grains, relationships,
    and reconciliation between order amounts and item prices.

## Project Structure

```text
learning/customer_only/
├── data/
│   ├── customers.csv
│   ├── orders.csv
│   ├── order_items.csv
│   └── products.csv
├── staging/
├── marts/
├── quality/
├── ingest.py
├── raw_files.py
├── run_pipeline.py
└── utility.py

tests/                     pytest suite, see "Tests and CI"
.github/workflows/ci.yml   runs the tests and the pipeline on every push
```

## Run the Pipeline

From the repository root:

```bash
uv run python learning/customer_only/run_pipeline.py
```

The pipeline can also be launched from another working directory because all
source, database, script, and quality-result paths are resolved explicitly.

Every step is a script with a `main()` function, so one step can be rerun on
its own from the repository root:

```bash
uv run python -m learning.customer_only.marts.create_mart_revenue
uv run python -m learning.customer_only.quality.quality_runner
```

Three environment variables override the default paths. The tests use them so
each run gets its own database and its own copy of the source files:

| Variable | Default |
| --- | --- |
| `MINI_PIPELINE_DB_PATH` | `learning/customer_only/customers.duckdb` |
| `MINI_PIPELINE_DATA_DIR` | `learning/customer_only/data/` |
| `MINI_PIPELINE_QUALITY_RESULT_PATH` | `learning/customer_only/quality/data_quality_result.txt` |

## Source Contract

`raw_files.py` declares the expected source files, destination raw tables,
business keys, and the exact header of each file.

Ingestion uses the contract to:

- stop with a clear error when a file is missing, or when its columns do not
  match the declared header (a renamed column, a missing column, or a row with
  the wrong number of fields);
- load every value into raw as text, so raw column types never change with the
  data. Staging does all trimming and type casting;
- load all four sources in one transaction. If any file fails, the raw tables
  and the audit log keep the previous run's data.

The quality runner uses every declared primary key to check:

- the raw table has rows;
- primary-key columns are non-null;
- the primary key is unique.

## Quality Gates

The pipeline fails when any of these invariants is violated:

- customer, product, order, or order-item keys are invalid. Staging turns a
  blank or whitespace-only key into NULL so the not-null checks catch it;
- facts reference missing dimensions or parent orders;
- an order-level amount does not reconcile to its item prices;
- `fact_orders` contains more than one row per order;
- `fact_order_items` contains duplicate item keys;
- a fact table has a different row count than its raw source, which means a
  join dropped rows or fanned out;
- an order status is not `delivered` or `canceled`. Revenue only counts
  `delivered`, so a typo would otherwise drop the order from revenue silently;
- an order amount or item price is null or negative;
- the customer revenue mart does not reconcile to delivered orders;
- the product revenue mart has a null or duplicate product, or does not
  reconcile to delivered order items.

The sample data deliberately includes an order with two items. This protects
against the common error of joining item rows into an order-grain fact and
double-counting order revenue.

The runner fails closed. A check fails when its status is anything other than
`pass`, when it returns no rows, or when its query raises an error. A broken
check never counts as a pass. To add a check, append a query to
`data_quality.sql` that returns `check_name` and a `status` of `pass` or
`fail`.

Quality evidence is written to:

```text
learning/customer_only/quality/data_quality_result.txt
```

The file opens with a summary line and one `PASS`, `FAIL`, or `ERROR` line per
check, followed by each query and its result. When a check fails, the console
lists it by name.

## Tests and CI

```bash
uv run pytest
```

The suite runs the real pipeline in a temporary folder with its own copy of the
sample data, so it never writes into the repository. It checks:

- the exact revenue per customer and per product on the sample data;
- the grain of both fact tables;
- that a second run gives identical marts and adds exactly one audit row per
  source;
- that each kind of bad input fails the run, and that the output names the
  check or ingestion error that caught it;
- that amounts above the 32-bit integer range load correctly;
- that a failed ingest leaves the previous raw data untouched.

GitHub Actions runs the tests and the pipeline on every push and pull request
(`.github/workflows/ci.yml`).

## Learning Outcome

Milestone 3 is complete when every source contributes to a business model,
each fact has an explicit and enforced grain, relationships are tested, and
aggregated outputs reconcile to their authoritative source grain.
