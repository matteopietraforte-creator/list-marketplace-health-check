"""
SQL queries.

Every function runs a query with parameters (?) and returns a DataFrame.
Rules: orders of January 2017 - August 2018, sales without canceled and
unavailable orders, revenue = sum of the prices, at most 3 tables in a query.
"""

import sqlite3

import pandas as pd


# Analysis period (end date excluded). Dates are text "YYYY-MM-DD HH:MM:SS",
# so comparing them as text works like comparing dates.
START_DATE = "2017-01-01"
END_DATE = "2018-09-01"


def open_connection(db_path):
    """Open a connection to the database."""
    return sqlite3.connect(db_path)


def run_query(connection, sql, params, columns):
    """Run a query: each ? is replaced by the next value of params."""
    cursor = connection.cursor()
    cursor.execute(sql, params)
    return pd.DataFrame(cursor.fetchall(), columns=columns)


def sales_by_category(connection, top_n):
    """Revenue and orders of the top_n categories (3 tables)."""
    sql = """
        SELECT p.category, SUM(oi.price) AS revenue, COUNT(DISTINCT oi.order_id) AS orders
        FROM order_items AS oi
        JOIN products AS p ON p.product_id = oi.product_id
        JOIN orders AS o ON o.order_id = oi.order_id
        WHERE o.order_purchase_timestamp >= ? AND o.order_purchase_timestamp < ?
          AND o.order_status NOT IN ('canceled', 'unavailable')
        GROUP BY p.category
        ORDER BY revenue DESC
        LIMIT ?
    """
    return run_query(connection, sql, [START_DATE, END_DATE, top_n], ["category", "revenue", "orders"])


def late_by_state(connection, start_date, end_date, min_deliveries):
    """% of late deliveries of a period, for the states with at least min_deliveries deliveries."""
    # COUNT(o.is_late) and AVG(o.is_late) skip NULL, so they use only the delivered orders
    sql = """
        SELECT c.customer_state, COUNT(o.is_late) AS deliveries, AVG(o.is_late) * 100 AS late_percent
        FROM orders AS o
        JOIN customers AS c ON c.customer_id = o.customer_id
        WHERE o.order_purchase_timestamp >= ? AND o.order_purchase_timestamp < ?
        GROUP BY c.customer_state
        HAVING COUNT(o.is_late) >= ?
        ORDER BY late_percent DESC
    """
    params = [start_date, end_date, min_deliveries]
    return run_query(connection, sql, params, ["state", "deliveries", "late_percent"])


def top_sellers(connection, top_n, min_orders):
    """The top_n sellers by revenue with at least min_orders orders, with their tier."""
    # WHERE filters the rows before GROUP BY, HAVING filters the groups (sellers) after it
    sql = """
        SELECT oi.seller_id, sc.tier, SUM(oi.price) AS revenue, COUNT(DISTINCT oi.order_id) AS orders
        FROM order_items AS oi
        JOIN orders AS o ON o.order_id = oi.order_id
        JOIN seller_scorecard AS sc ON sc.seller_id = oi.seller_id
        WHERE o.order_purchase_timestamp >= ? AND o.order_purchase_timestamp < ?
          AND o.order_status NOT IN ('canceled', 'unavailable')
        GROUP BY oi.seller_id, sc.tier
        HAVING COUNT(DISTINCT oi.order_id) >= ?
        ORDER BY revenue DESC
        LIMIT ?
    """
    params = [START_DATE, END_DATE, min_orders, top_n]
    return run_query(connection, sql, params, ["seller_id", "tier", "revenue", "orders"])


def load_months(connection):
    """Months of the analysis period, for the filters of the app."""
    sql = """
        SELECT strftime('%Y-%m', order_purchase_timestamp) AS month
        FROM orders
        WHERE order_purchase_timestamp >= ? AND order_purchase_timestamp < ?
        GROUP BY month
        ORDER BY month
    """
    return list(run_query(connection, sql, [START_DATE, END_DATE], ["month"])["month"])


def load_states(connection):
    """Customer states, for the filter of the app."""
    sql = "SELECT customer_state FROM customers GROUP BY customer_state ORDER BY customer_state"
    return list(run_query(connection, sql, [], ["state"])["state"])


def load_orders(connection, start_date, end_date):
    """Orders of a period (end excluded) with month, customer state and the mean score of their reviews."""
    sql = """
        SELECT o.order_id, strftime('%Y-%m', o.order_purchase_timestamp) AS month,
               o.order_status, o.delay_days, o.is_late, c.customer_state
        FROM orders AS o
        JOIN customers AS c ON c.customer_id = o.customer_id
        WHERE o.order_purchase_timestamp >= ? AND o.order_purchase_timestamp < ?
    """
    orders = run_query(connection, sql, [start_date, end_date], ["order_id", "month", "status", "delay_days", "is_late", "state"])
    sql = """
        SELECT r.order_id, AVG(r.review_score) AS review_score
        FROM order_reviews AS r
        JOIN orders AS o ON o.order_id = r.order_id
        WHERE o.order_purchase_timestamp >= ? AND o.order_purchase_timestamp < ?
        GROUP BY r.order_id
    """
    scores = run_query(connection, sql, [start_date, end_date], ["order_id", "review_score"])
    return orders.merge(scores, on="order_id", how="left")


def load_sales(connection, start_date, end_date):
    """Sales lines of a period: one row per product sold, without canceled and unavailable orders."""
    sql = """
        SELECT oi.order_id, oi.seller_id, oi.price
        FROM order_items AS oi
        JOIN orders AS o ON o.order_id = oi.order_id
        WHERE o.order_purchase_timestamp >= ? AND o.order_purchase_timestamp < ?
          AND o.order_status NOT IN ('canceled', 'unavailable')
    """
    return run_query(connection, sql, [start_date, end_date], ["order_id", "seller_id", "price"])


def load_tiers(connection):
    """Tier of each seller, computed on the whole period."""
    sql = "SELECT seller_id, tier FROM seller_scorecard"
    return run_query(connection, sql, [], ["seller_id", "tier"])
