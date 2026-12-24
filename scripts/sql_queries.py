"""
SQL queries.

Every function runs a query with parameters (?) on an open connection and
returns a DataFrame. Common rules: orders of January 2017 - August 2018,
sales without canceled and unavailable orders, revenue = sum of the prices
(no freight), at most 3 tables in one query. Every table has a short alias
(orders AS o, order_items AS oi, ...).

Two groups of functions:
- queries a-e: totals for the whole period (printed by 04_sql_analysis.py);
- functions of the dashboard: they read the rows of the chosen filters, and
  app.py computes the totals in pandas.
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
    """Run a query; each ? is replaced by the next value of params (never pasted into the text)."""
    cursor = connection.cursor()
    cursor.execute(sql, params)
    rows = cursor.fetchall()
    return pd.DataFrame(rows, columns=columns)


# ---------------------------------------------------------------------------
# a. Revenue and orders by category
# ---------------------------------------------------------------------------

def sales_by_category(connection, top_n=10):
    """Revenue and orders of the top_n categories (COUNT(DISTINCT) counts each order once)."""
    sql = """
        SELECT p.product_category_name_english,
               SUM(oi.price) AS revenue,
               COUNT(DISTINCT oi.order_id) AS orders
        FROM order_items AS oi
        JOIN products AS p ON p.product_id = oi.product_id
        JOIN orders AS o   ON o.order_id   = oi.order_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
          AND o.order_status NOT IN ('canceled', 'unavailable')
        GROUP BY p.product_category_name_english
        ORDER BY revenue DESC
        LIMIT ?
    """
    params = [START_DATE, END_DATE, top_n]
    return run_query(connection, sql, params, ["category", "revenue", "orders"])


# ---------------------------------------------------------------------------
# b. Revenue by customer state
# ---------------------------------------------------------------------------

def sales_by_state(connection):
    """Revenue and orders for each customer state."""
    sql = """
        SELECT c.customer_state,
               SUM(oi.price) AS revenue,
               COUNT(DISTINCT o.order_id) AS orders
        FROM orders AS o
        JOIN order_items AS oi ON oi.order_id   = o.order_id
        JOIN customers AS c    ON c.customer_id = o.customer_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
          AND o.order_status NOT IN ('canceled', 'unavailable')
        GROUP BY c.customer_state
        ORDER BY revenue DESC
    """
    params = [START_DATE, END_DATE]
    return run_query(connection, sql, params, ["state", "revenue", "orders"])


# ---------------------------------------------------------------------------
# c. Revenue and orders by month
# ---------------------------------------------------------------------------

def sales_by_month(connection, state=None):
    """Revenue and orders for each month; strftime('%Y-%m', date) gives for example "2017-11"."""
    sql = """
        SELECT strftime('%Y-%m', o.order_purchase_timestamp) AS month,
               SUM(oi.price) AS revenue,
               COUNT(DISTINCT o.order_id) AS orders
        FROM orders AS o
        JOIN order_items AS oi ON oi.order_id   = o.order_id
        JOIN customers AS c    ON c.customer_id = o.customer_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
          AND o.order_status NOT IN ('canceled', 'unavailable')
    """
    params = [START_DATE, END_DATE]

    # The optional filter goes in WHERE, so it is added before GROUP BY
    if state is not None:
        sql = sql + " AND c.customer_state = ?"
        params.append(state)

    sql = sql + " GROUP BY month ORDER BY month"
    return run_query(connection, sql, params, ["month", "revenue", "orders"])


# ---------------------------------------------------------------------------
# d. Review score and late orders by state
# ---------------------------------------------------------------------------

def satisfaction_by_state(connection):
    """
    % of late orders and mean review score for each state (two queries merged in pandas).

    AVG ignores NULL, so AVG(is_late) is the share of late orders among the
    delivered ones. In the score query an order with two reviews counts twice.
    """
    late_sql = """
        SELECT c.customer_state,
               COUNT(o.order_id) AS orders,
               AVG(o.is_late) * 100 AS late_percent
        FROM orders AS o
        JOIN customers AS c ON c.customer_id = o.customer_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
        GROUP BY c.customer_state
    """
    score_sql = """
        SELECT c.customer_state,
               AVG(r.review_score) AS avg_review_score
        FROM orders AS o
        JOIN customers AS c     ON c.customer_id = o.customer_id
        JOIN order_reviews AS r ON r.order_id    = o.order_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
        GROUP BY c.customer_state
    """
    params = [START_DATE, END_DATE]

    late = run_query(connection, late_sql, params, ["state", "orders", "late_percent"])
    score = run_query(connection, score_sql, params, ["state", "avg_review_score"])

    result = late.merge(score, on="state", how="left")
    result = result.sort_values("late_percent", ascending=False)
    result = result.reset_index(drop=True)
    return result


# ---------------------------------------------------------------------------
# e. Best sellers with their tier
# ---------------------------------------------------------------------------

def top_sellers(connection, top_n=20, min_orders=10):
    """
    The top_n sellers by revenue with at least min_orders orders, with their tier.

    WHERE filters the rows before GROUP BY, HAVING filters the groups (sellers)
    after it. City and state are added with pd.merge (a fourth table would be too many).
    """
    sql = """
        SELECT oi.seller_id,
               sc.tier,
               SUM(oi.price) AS revenue,
               COUNT(DISTINCT oi.order_id) AS orders,
               sc.avg_review_score,
               sc.late_percent
        FROM order_items AS oi
        JOIN orders AS o            ON o.order_id   = oi.order_id
        JOIN seller_scorecard AS sc ON sc.seller_id = oi.seller_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
          AND o.order_status NOT IN ('canceled', 'unavailable')
        GROUP BY oi.seller_id, sc.tier, sc.avg_review_score, sc.late_percent
        HAVING COUNT(DISTINCT oi.order_id) >= ?
        ORDER BY revenue DESC
        LIMIT ?
    """
    params = [START_DATE, END_DATE, min_orders, top_n]
    columns = ["seller_id", "tier", "revenue", "orders", "avg_review_score", "late_percent"]
    result = run_query(connection, sql, params, columns)

    sellers_sql = "SELECT seller_id, seller_city, seller_state FROM sellers"
    sellers = run_query(connection, sellers_sql, [], ["seller_id", "city", "state"])
    result = pd.merge(result, sellers, on="seller_id", how="left")

    result = result[["seller_id", "city", "state", "tier", "revenue", "orders", "avg_review_score", "late_percent"]]
    return result


# ---------------------------------------------------------------------------
# Functions of the dashboard (app.py)
# ---------------------------------------------------------------------------
# Period and category are filtered in SQL. The states are filtered in pandas
# (filter_states in app.py): state and category together would need 4 tables,
# and all the states are needed anyway for the national average.

def load_states(connection):
    """List of the customer states, for the filter of the app."""
    sql = """
        SELECT customer_state
        FROM customers
        GROUP BY customer_state
        ORDER BY customer_state
    """
    result = run_query(connection, sql, [], ["state"])
    return list(result["state"])


def load_categories(connection):
    """List of the product categories, for the filter of the app."""
    sql = """
        SELECT product_category_name_english
        FROM products
        GROUP BY product_category_name_english
        ORDER BY product_category_name_english
    """
    result = run_query(connection, sql, [], ["category"])
    return list(result["category"])


def load_orders(connection, start_date, end_date):
    """Orders of a period (end_date excluded) with the customer state, one row per order."""
    sql = """
        SELECT o.order_id,
               o.order_status,
               o.order_purchase_timestamp,
               o.delay_days,
               o.is_late,
               c.customer_state
        FROM orders AS o
        JOIN customers AS c ON c.customer_id = o.customer_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
    """
    params = [start_date, end_date]
    columns = ["order_id", "order_status", "purchase_timestamp", "delay_days", "is_late", "state"]
    return run_query(connection, sql, params, columns)


def load_lines(connection, start_date, end_date, category=None):
    """Order lines of a period (one row per product sold), only of one category if chosen."""
    sql = """
        SELECT oi.order_id,
               oi.seller_id,
               oi.price,
               p.product_category_name_english
        FROM order_items AS oi
        JOIN orders AS o   ON o.order_id   = oi.order_id
        JOIN products AS p ON p.product_id = oi.product_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
    """
    params = [start_date, end_date]

    if category is not None:
        sql = sql + " AND p.product_category_name_english = ?"
        params.append(category)

    return run_query(connection, sql, params, ["order_id", "seller_id", "price", "category"])


def load_order_scores(connection, start_date, end_date):
    """One review score per order: the mean of its reviews."""
    sql = """
        SELECT r.order_id,
               AVG(r.review_score) AS review_score
        FROM order_reviews AS r
        JOIN orders AS o ON o.order_id = r.order_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
        GROUP BY r.order_id
    """
    params = [start_date, end_date]
    return run_query(connection, sql, params, ["order_id", "review_score"])


def load_sellers(connection):
    """Tier (computed on the whole period), city and state of each seller."""
    sql = """
        SELECT sc.seller_id,
               sc.tier,
               s.seller_city,
               s.seller_state
        FROM seller_scorecard AS sc
        JOIN sellers AS s ON s.seller_id = sc.seller_id
    """
    return run_query(connection, sql, [], ["seller_id", "tier", "city", "state"])


def load_selection(connection, start_date, end_date, category):
    """
    Data of a period and a category (None = all), for all the states.

    Returns orders (one row per order, with its score; with a category, only the
    orders with a product of it) and sales (one row per product sold, no canceled
    or unavailable orders).
    """
    orders = load_orders(connection, start_date, end_date)
    scores = load_order_scores(connection, start_date, end_date)
    lines = load_lines(connection, start_date, end_date, category)

    orders = orders.merge(scores, on="order_id", how="left")

    if category is not None:
        orders = orders[orders["order_id"].isin(lines["order_id"])]

    # "inner" keeps only the lines of the orders of the period
    sales = lines.merge(orders, on="order_id", how="inner")
    sold = (sales["order_status"] != "canceled") & (sales["order_status"] != "unavailable")
    sales = sales[sold].copy()

    # The first 7 characters of a date are the year and the month
    sales["month"] = sales["purchase_timestamp"].apply(lambda d: str(d)[:7])

    return orders, sales
