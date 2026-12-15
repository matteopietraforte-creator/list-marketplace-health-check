"""
Step 5 - SQL check.

This script:
1. builds the SQLite database (sql_setup.build_database), if it does not
   exist yet;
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
    open_connection,
    payment_share,
    sales_by_category,
    sales_by_month,
    sales_by_state,
    satisfaction_by_state,
    top_sellers,
)
from sql_setup import DB_PATH, PROCESSED_DIR, build_database


def compare(name, sql_result, pandas_result, key_column, value_columns):
    """
    Compare a SQL result with the same result computed in pandas.

    The two tables are merged on the key column (for example the category).
    They are the same if they have the same keys and the values of every
    column are equal. SQL and pandas can add decimal numbers in a different
    order, so the last decimals can be slightly different: we compute the
    sum of the squared differences, which is 0 (or almost 0) when the
    values are the same. A missing key gives a missing value (NaN) in the
    merge, and then the comparison fails, as it should.
    """
    merged = sql_result.merge(
        pandas_result,
        on=key_column,
        how="outer",
        suffixes=("_sql", "_pandas"),
    )

    same = len(sql_result) == len(pandas_result) and len(merged) == len(sql_result)
    for column in value_columns:
        differences = merged[column + "_sql"].values - merged[column + "_pandas"].values
        squared_error = np.sum(differences ** 2)
        if not squared_error < 0.000001:
            same = False

    if same:
        print(name, "->", "OK")
    else:
        print(name, "->", "DIFFERENT")


def main():
    """Build the database, run the queries and compare them with pandas."""

    # 1. Build the database (if it already exists, nothing is done)
    build_database(DB_PATH)
    connection = open_connection(DB_PATH)

    # 2. Run all the queries
    results = {
        "a. sales_by_category": sales_by_category(connection, top_n=10),
        "b. sales_by_state": sales_by_state(connection),
        "c. sales_by_month": sales_by_month(connection),
        "d. satisfaction_by_state": satisfaction_by_state(connection),
        "e. top_sellers": top_sellers(connection, top_n=50, min_orders=10),
        "f. payment_share": payment_share(connection),
    }
    for name in results:
        result = results[name]
        print()
        print(name, "-", len(result), "rows")
        print(result.head())

    # Example of the optional filter
    print()
    print("c. sales_by_month with state = 'RJ' (first 3 months)")
    print(sales_by_month(connection, state="RJ").head(3))

    connection.close()

    # 3. The same calculations with pandas
    print()
    print("Comparison SQL vs pandas")
    print("------------------------")

    # Order lines of the period, without canceled and unavailable orders
    # (the same function used for the seller scorecard in Step 4)
    lines = load_sales_lines()
    products = pd.read_csv(PROCESSED_DIR + "products.csv")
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

    # c. Revenue and orders by month
    lines["month"] = lines["order_purchase_timestamp"].apply(lambda d: str(d)[:7])
    pandas_month = lines.groupby("month").agg(
        revenue=("price", "sum"),
        orders=("order_id", "nunique"),
    )
    pandas_month = pandas_month.reset_index()
    compare("c. sales_by_month", results["c. sales_by_month"], pandas_month, "month", ["revenue", "orders"])

    # d. % of late orders (every order once) and mean review score (every
    #    review once) by state, for all the orders of the period
    orders = pd.read_csv(PROCESSED_DIR + "orders.csv")
    customers = pd.read_csv(PROCESSED_DIR + "customers.csv")
    order_reviews = pd.read_csv(PROCESSED_DIR + "order_reviews.csv")

    in_period = (orders["order_purchase_timestamp"] >= START_DATE) & (orders["order_purchase_timestamp"] < END_DATE)
    orders_period = orders[in_period]
    orders_period = orders_period.merge(customers, on="customer_id", how="left")

    pandas_late = orders_period.groupby("customer_state").agg(
        orders=("order_id", "count"),
        late_share=("is_late", "mean"),
    )
    pandas_late = pandas_late.reset_index()
    pandas_late["late_percent"] = pandas_late["late_share"] * 100

    reviews_period = orders_period.merge(order_reviews, on="order_id", how="inner")
    pandas_score = reviews_period.groupby("customer_state").agg(
        avg_review_score=("review_score", "mean"),
    )
    pandas_score = pandas_score.reset_index()

    pandas_satisfaction = pandas_late.merge(pandas_score, on="customer_state", how="left")
    pandas_satisfaction = pandas_satisfaction.rename(columns={"customer_state": "state"})
    compare(
        "d. satisfaction_by_state",
        results["d. satisfaction_by_state"],
        pandas_satisfaction,
        "state",
        ["orders", "late_percent", "avg_review_score"],
    )

    # e. Revenue and orders of the top 50 sellers vs the scorecard of Step 4
    scorecard = pd.read_csv(PROCESSED_DIR + "seller_scorecard.csv")
    sql_sellers = results["e. top_sellers"]
    pandas_sellers = scorecard[scorecard["seller_id"].isin(sql_sellers["seller_id"])]
    compare("e. top_sellers", sql_sellers, pandas_sellers, "seller_id", ["revenue", "orders"])

    # b. Total revenue of all the states vs total revenue of the order lines
    sql_total = results["b. sales_by_state"]["revenue"].sum()
    pandas_total = lines["price"].sum()
    if round(sql_total, 2) == round(pandas_total, 2):
        print("b. sales_by_state (total revenue) -> OK")
    else:
        print("b. sales_by_state (total revenue) -> DIFFERENT")
    print("   total revenue SQL:", round(sql_total, 2), "- pandas:", round(pandas_total, 2))


if __name__ == "__main__":
    main()
