"""
Step 5 - SQL queries.

One function for each query. Every function receives an open connection
to the SQLite database (see sql_setup.py) and returns a pandas DataFrame,
using pd.read_sql_query with parameters (?).

Common rules of the queries (the same as in the pandas analysis of Step 3):
- only orders purchased in the analysis period, January 2017 - August 2018;
- for sales, canceled and unavailable orders are not counted;
- revenue = sum of the product prices (price), without the shipping cost.

Optional filters (state, category): when the value is None the filter is
switched off. In SQL this is written as
    (? IS NULL OR c.customer_state = ?)
and the same value is passed twice: if it is None, "? IS NULL" is true and
the row is kept; otherwise the second part checks the state.
"""

import sqlite3

import pandas as pd


# Analysis period (the end date is excluded). Dates are stored as text
# "YYYY-MM-DD HH:MM:SS", so comparing them as text works like comparing dates.
START_DATE = "2017-01-01"
END_DATE = "2018-09-01"


def open_connection(db_path):
    """Open a connection to the database with the foreign keys switched on."""
    connection = sqlite3.connect(db_path)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


# ---------------------------------------------------------------------------
# a. Revenue and orders by category
# ---------------------------------------------------------------------------

def sales_by_category(connection, top_n=10, state=None):
    """
    Revenue and number of orders for each product category (top N by revenue).

    Tables: order_items (price of each product sold) + products (category)
    + orders (purchase date and status, for the period and the canceled
    orders) + customers (state, for the optional state filter).
    """
    sql = """
        SELECT
            p.product_category_name_english AS category,
            SUM(oi.price)                   AS revenue,
            COUNT(DISTINCT oi.order_id)     AS orders
        FROM order_items AS oi
        JOIN products  AS p ON p.product_id  = oi.product_id
        JOIN orders    AS o ON o.order_id    = oi.order_id
        JOIN customers AS c ON c.customer_id = o.customer_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
          AND o.order_status NOT IN ('canceled', 'unavailable')
          AND (? IS NULL OR c.customer_state = ?)
        GROUP BY p.product_category_name_english
        ORDER BY revenue DESC
        LIMIT ?
    """
    params = [START_DATE, END_DATE, state, state, top_n]
    return pd.read_sql_query(sql, connection, params=params)


# ---------------------------------------------------------------------------
# b. Revenue by customer state
# ---------------------------------------------------------------------------

def sales_by_state(connection, category=None):
    """
    Revenue and number of orders for each customer state.

    Tables: orders + order_items (prices) + customers (state of the
    customer); products is joined only for the optional category filter.
    """
    sql = """
        SELECT
            c.customer_state            AS state,
            SUM(oi.price)               AS revenue,
            COUNT(DISTINCT o.order_id)  AS orders
        FROM orders AS o
        JOIN order_items AS oi ON oi.order_id   = o.order_id
        JOIN customers   AS c  ON c.customer_id = o.customer_id
        JOIN products    AS p  ON p.product_id  = oi.product_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
          AND o.order_status NOT IN ('canceled', 'unavailable')
          AND (? IS NULL OR p.product_category_name_english = ?)
        GROUP BY c.customer_state
        ORDER BY revenue DESC
    """
    params = [START_DATE, END_DATE, category, category]
    return pd.read_sql_query(sql, connection, params=params)


# ---------------------------------------------------------------------------
# c. Revenue and orders by month
# ---------------------------------------------------------------------------

def sales_by_month(connection, state=None, category=None):
    """
    Revenue and number of orders for each month of purchase.

    strftime('%Y-%m', date) keeps only year and month of the date (for
    example "2017-11"), so GROUP BY puts together all the orders of a month.
    Tables: orders + order_items, plus customers and products for the
    optional filters.
    """
    sql = """
        SELECT
            strftime('%Y-%m', o.order_purchase_timestamp) AS month,
            SUM(oi.price)                                  AS revenue,
            COUNT(DISTINCT o.order_id)                     AS orders
        FROM orders AS o
        JOIN order_items AS oi ON oi.order_id   = o.order_id
        JOIN customers   AS c  ON c.customer_id = o.customer_id
        JOIN products    AS p  ON p.product_id  = oi.product_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
          AND o.order_status NOT IN ('canceled', 'unavailable')
          AND (? IS NULL OR c.customer_state = ?)
          AND (? IS NULL OR p.product_category_name_english = ?)
        GROUP BY month
        ORDER BY month
    """
    params = [START_DATE, END_DATE, state, state, category, category]
    return pd.read_sql_query(sql, connection, params=params)


# ---------------------------------------------------------------------------
# d. Review score and late orders by state
# ---------------------------------------------------------------------------

def satisfaction_by_state(connection):
    """
    Mean review score and % of late orders for each customer state.

    Tables: orders + customers (state) + order_reviews (score).
    Some orders have more than one review, so the reviews are first reduced
    to one score per order (the mean) in a subquery; otherwise those orders
    would be counted twice. LEFT JOIN keeps the orders without a review.

    AVG ignores NULL values: AVG(r.review_score) uses only orders with a
    review, and AVG(o.is_late) uses only delivered orders (1 = late, 0 = on
    time), so it gives the share of late orders.
    """
    sql = """
        SELECT
            c.customer_state          AS state,
            COUNT(o.order_id)         AS orders,
            AVG(r.review_score)       AS avg_review_score,
            AVG(o.is_late) * 100      AS late_percent
        FROM orders AS o
        JOIN customers AS c ON c.customer_id = o.customer_id
        LEFT JOIN (
            SELECT order_id, AVG(review_score) AS review_score
            FROM order_reviews
            GROUP BY order_id
        ) AS r ON r.order_id = o.order_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
        GROUP BY c.customer_state
        ORDER BY late_percent DESC
    """
    params = [START_DATE, END_DATE]
    return pd.read_sql_query(sql, connection, params=params)


# ---------------------------------------------------------------------------
# e. Late orders by category and state (4 tables)
# ---------------------------------------------------------------------------

def late_by_category_and_state(connection, min_orders=30, state=None, category=None):
    """
    % of late orders for each pair (product category, customer state).

    Four tables are joined:
    - orders:      delivery status (is_late) and purchase date
    - order_items: links each order to its products
    - products:    category of the product
    - customers:   state of the customer

    An order with two products of the same category appears in two rows
    after the JOIN, so we count orders with COUNT(DISTINCT o.order_id).
    For the late orders, CASE WHEN keeps the order_id only when the order is
    late (otherwise NULL, which COUNT ignores).
    Only delivered orders are used (is_late is not NULL).
    HAVING removes the pairs with fewer than min_orders orders, because a
    percentage computed on very few orders is not reliable.
    """
    sql = """
        SELECT
            p.product_category_name_english                         AS category,
            c.customer_state                                        AS state,
            COUNT(DISTINCT o.order_id)                              AS delivered_orders,
            COUNT(DISTINCT CASE WHEN o.is_late = 1 THEN o.order_id END) AS late_orders,
            100.0 * COUNT(DISTINCT CASE WHEN o.is_late = 1 THEN o.order_id END)
                  / COUNT(DISTINCT o.order_id)                      AS late_percent
        FROM orders AS o
        JOIN order_items AS oi ON oi.order_id   = o.order_id
        JOIN products    AS p  ON p.product_id  = oi.product_id
        JOIN customers   AS c  ON c.customer_id = o.customer_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
          AND o.is_late IS NOT NULL
          AND (? IS NULL OR c.customer_state = ?)
          AND (? IS NULL OR p.product_category_name_english = ?)
        GROUP BY p.product_category_name_english, c.customer_state
        HAVING COUNT(DISTINCT o.order_id) >= ?
        ORDER BY late_percent DESC
    """
    params = [START_DATE, END_DATE, state, state, category, category, min_orders]
    return pd.read_sql_query(sql, connection, params=params)


# ---------------------------------------------------------------------------
# f. Best sellers with their tier
# ---------------------------------------------------------------------------

def top_sellers(connection, top_n=20, min_orders=10, state=None):
    """
    Sellers with the highest revenue, with their tier from the scorecard.

    Tables: sellers (city and state) + seller_scorecard (tier, score, late
    rate) + order_items (products sold) + orders (period and status).
    GROUP BY computes revenue and orders of each seller; HAVING keeps only
    the sellers with at least min_orders orders (HAVING filters the groups
    after GROUP BY, while WHERE filters the rows before).
    """
    sql = """
        SELECT
            s.seller_id                  AS seller_id,
            s.seller_city                AS city,
            s.seller_state               AS state,
            sc.tier                      AS tier,
            SUM(oi.price)                AS revenue,
            COUNT(DISTINCT oi.order_id)  AS orders,
            sc.avg_review_score          AS avg_review_score,
            sc.late_percent              AS late_percent
        FROM sellers AS s
        JOIN seller_scorecard AS sc ON sc.seller_id = s.seller_id
        JOIN order_items      AS oi ON oi.seller_id = s.seller_id
        JOIN orders           AS o  ON o.order_id   = oi.order_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
          AND o.order_status NOT IN ('canceled', 'unavailable')
          AND (? IS NULL OR s.seller_state = ?)
        GROUP BY s.seller_id, s.seller_city, s.seller_state, sc.tier,
                 sc.avg_review_score, sc.late_percent
        HAVING COUNT(DISTINCT oi.order_id) >= ?
        ORDER BY revenue DESC
        LIMIT ?
    """
    params = [START_DATE, END_DATE, state, state, min_orders, top_n]
    return pd.read_sql_query(sql, connection, params=params)


# ---------------------------------------------------------------------------
# g. Share of revenue by payment method
# ---------------------------------------------------------------------------

def payment_share(connection):
    """
    Amount paid with each payment method and its share of the total.

    Tables: order_payments (method and amount) + orders (period and status).
    Note: payment_value is what the customer paid, so it includes the
    shipping cost; this total is higher than the revenue of the other
    queries (prices only).
    The share is computed in pandas after the query: each amount divided by
    the sum of all the amounts.
    """
    sql = """
        SELECT
            op.payment_type             AS payment_type,
            COUNT(DISTINCT op.order_id) AS orders,
            SUM(op.payment_value)       AS amount_paid
        FROM order_payments AS op
        JOIN orders AS o ON o.order_id = op.order_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
          AND o.order_status NOT IN ('canceled', 'unavailable')
        GROUP BY op.payment_type
        ORDER BY amount_paid DESC
    """
    params = [START_DATE, END_DATE]
    result = pd.read_sql_query(sql, connection, params=params)
    result["share_percent"] = result["amount_paid"] / result["amount_paid"].sum() * 100
    return result
