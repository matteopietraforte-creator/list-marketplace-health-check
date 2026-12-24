"""
SQL analysis.

This script:
1. builds the SQLite database (sql_setup.build_database), if it does not
   exist yet;
2. runs the main queries of sql_queries.py and prints their results, each
   one with a title;
3. checks that the total sales computed in SQL are equal to the total sales
   computed in pandas.

Run it from the project folder with:
    python scripts/04_sql_analysis.py
"""

from business_logic import load_sales_lines
from sql_queries import (
    open_connection,
    sales_by_category,
    sales_by_month,
    sales_by_state,
    satisfaction_by_state,
    top_sellers,
)
from sql_setup import DB_PATH, build_database


def show(title, result):
    """Print a title and a table of results."""
    print()
    print(title)
    print("-" * len(title))
    print(round(result, 2))


def main():
    # 1. Database (it is built only if it does not exist)
    build_database(DB_PATH)
    connection = open_connection(DB_PATH)

    # 2. Main queries
    show("a. Top 10 categories by sales", sales_by_category(connection, top_n=10))
    by_state = sales_by_state(connection)
    show("b. Sales by customer state", by_state)
    show("c. Sales by month", sales_by_month(connection))
    show("d. Late deliveries and review score by state", satisfaction_by_state(connection))
    sellers = top_sellers(connection, top_n=20, min_orders=10)
    connection.close()
    # Short id (the first 8 characters are different for every seller) and no city,
    # so that the table fits in the terminal
    sellers["seller_id"] = sellers["seller_id"].apply(lambda s: s[:8])
    sellers = sellers[["seller_id", "state", "tier", "revenue", "orders", "avg_review_score", "late_percent"]]
    show("e. Top 20 sellers with at least 10 orders", sellers)

    # 3. Check: total sales in SQL and in pandas
    sql_total = round(by_state["revenue"].sum(), 2)
    pandas_total = round(load_sales_lines()["price"].sum(), 2)
    print()
    print("Total sales (BRL) - SQL:", sql_total, "| pandas:", pandas_total)
    if sql_total == pandas_total:
        print("Check -> OK: SQL and pandas give the same total")
    else:
        print("Check -> DIFFERENT")


if __name__ == "__main__":
    main()
