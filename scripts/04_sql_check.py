"""
Step 5 - SQL check.

This script:
1. builds the SQLite database (sql_setup.build_database);
2. runs all the queries of sql_queries.py and prints their first rows;
3. computes some of the same results with pandas and checks that SQL and
   pandas give the same numbers ("OK") or not ("DIFFERENT").

Run it from the project folder with:
    python scripts/04_sql_check.py
"""

import numpy as np
import pandas as pd

from business_logic import load_sales_lines
from sql_queries import (
    END_DATE,
    START_DATE,
    late_by_category_and_state,
    open_connection,
    payment_share,
    sales_by_category,
    sales_by_month,
    sales_by_state,
    satisfaction_by_state,
    top_sellers,
)
from sql_setup import DB_PATH, PROCESSED_DIR, build_database


# Show numbers with a comma every 3 digits and 2 decimals
pd.set_option("display.float_format", "{:,.2f}".format)


def compare(name, sql_result, pandas_result, key_column, value_columns):
    """
    Compare a SQL result with the same result computed in pandas.

    The two tables are merged on the key column (for example the category).
    They are the same if they have the same keys and the values of every
    column are equal. Decimal numbers are compared with np.allclose,
    because SQL and pandas can add numbers in a different order and the
    last decimals can be slightly different.
    """
    merged = sql_result.merge(
        pandas_result,
        on=key_column,
        how="outer",
        suffixes=("_sql", "_pandas"),
    )

    same = len(sql_result) == len(pandas_result) and len(merged) == len(sql_result)
    for column in value_columns:
        sql_values = merged[column + "_sql"].to_numpy(dtype=float)
        pandas_values = merged[column + "_pandas"].to_numpy(dtype=float)
        if not np.allclose(sql_values, pandas_values, equal_nan=True):
            same = False

    if same:
        print(name, "->", "OK")
    else:
        print(name, "->", "DIFFERENT")


def main():
    """Build the database, run the queries and compare them with pandas."""

    # 1. Build the database
    build_database(DB_PATH)
    connection = open_connection(DB_PATH)

    # 2. Run all the queries
    results = {
        "a. sales_by_category": sales_by_category(connection, top_n=10),
        "b. sales_by_state": sales_by_state(connection),
        "c. sales_by_month": sales_by_month(connection),
        "d. satisfaction_by_state": satisfaction_by_state(connection),
        "e. late_by_category_and_state": late_by_category_and_state(connection, min_orders=30),
        "f. top_sellers": top_sellers(connection, top_n=50, min_orders=10),
        "g. payment_share": payment_share(connection),
    }
    for name, result in results.items():
        print()
        print(name, "-", len(result), "rows")
        print(result.head().to_string(index=False))

    # Two examples of the optional filters
    print()
    print("a. sales_by_category with state = 'RJ' (top 3)")
    print(sales_by_category(connection, top_n=3, state="RJ").to_string(index=False))
    print()
    print("c. sales_by_month with category = 'health_beauty' (first 3 months)")
    print(sales_by_month(connection, category="health_beauty").head(3).to_string(index=False))

    connection.close()

    # 3. The same calculations with pandas
    print()
    print("Comparison SQL vs pandas")
    print("------------------------")

    # Order lines of the period, without canceled and unavailable orders
    # (the same function used for the seller scorecard in Step 4)
    lines = load_sales_lines()
    products = pd.read_csv(PROCESSED_DIR / "products.csv")
    lines = lines.merge(products, on="product_id", how="left")

    # a. Revenue and orders by category, top 10
    pandas_category = lines.groupby("product_category_name_english").agg(
        revenue=("price", "sum"),
        orders=("order_id", "nunique"),
    )
    pandas_category = pandas_category.sort_values("revenue", ascending=False).head(10)
    pandas_category = pandas_category.reset_index()
    pandas_category = pandas_category.rename(columns={"product_category_name_english": "category"})
    compare("a. sales_by_category", results["a. sales_by_category"], pandas_category, "category", ["revenue", "orders"])

    # c. Revenue and orders by month (month as text "YYYY-MM", like in SQL)
    lines["month"] = lines["order_purchase_timestamp"].dt.strftime("%Y-%m")
    pandas_month = lines.groupby("month").agg(
        revenue=("price", "sum"),
        orders=("order_id", "nunique"),
    )
    pandas_month = pandas_month.reset_index()
    compare("c. sales_by_month", results["c. sales_by_month"], pandas_month, "month", ["revenue", "orders"])

    # d. Mean review score and % of late orders by state (all the orders of the period)
    orders = pd.read_csv(PROCESSED_DIR / "orders.csv", dtype={"is_late": "boolean"})
    customers = pd.read_csv(PROCESSED_DIR / "customers.csv")
    order_reviews = pd.read_csv(PROCESSED_DIR / "order_reviews.csv")

    in_period = (orders["order_purchase_timestamp"] >= START_DATE) & (orders["order_purchase_timestamp"] < END_DATE)
    orders_period = orders[in_period]
    reviews_per_order = order_reviews.groupby("order_id", as_index=False)["review_score"].mean()
    orders_period = orders_period.merge(customers, on="customer_id", how="left")
    orders_period = orders_period.merge(reviews_per_order, on="order_id", how="left")

    pandas_satisfaction = orders_period.groupby("customer_state").agg(
        orders=("order_id", "count"),
        avg_review_score=("review_score", "mean"),
        late_share=("is_late", "mean"),
    )
    pandas_satisfaction["late_percent"] = pandas_satisfaction["late_share"] * 100
    pandas_satisfaction = pandas_satisfaction.reset_index()
    pandas_satisfaction = pandas_satisfaction.rename(columns={"customer_state": "state"})
    compare(
        "d. satisfaction_by_state",
        results["d. satisfaction_by_state"],
        pandas_satisfaction,
        "state",
        ["orders", "avg_review_score", "late_percent"],
    )

    # f. Revenue and orders of the top 50 sellers vs the scorecard of Step 4
    scorecard = pd.read_csv(PROCESSED_DIR / "seller_scorecard.csv")
    sql_sellers = results["f. top_sellers"]
    pandas_sellers = scorecard[scorecard["seller_id"].isin(sql_sellers["seller_id"])]
    compare("f. top_sellers", sql_sellers, pandas_sellers, "seller_id", ["revenue", "orders"])

    # b. Total revenue of all the states vs total revenue of the order lines
    sql_total = results["b. sales_by_state"]["revenue"].sum()
    pandas_total = lines["price"].sum()
    if np.isclose(sql_total, pandas_total):
        print("b. sales_by_state (total revenue) -> OK")
    else:
        print("b. sales_by_state (total revenue) -> DIFFERENT")
    print("   total revenue SQL:", round(sql_total, 2), "- pandas:", round(pandas_total, 2))


if __name__ == "__main__":
    main()
