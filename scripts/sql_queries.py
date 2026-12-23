"""
SQL queries.

One function for each query. Every function receives an open connection
to the SQLite database (see sql_setup.py), runs the query with parameters
(?), reads the result with fetchall and returns a pandas DataFrame.

Common rules of the queries (the same as in the pandas analysis of 02_eda.ipynb):
- only orders purchased in the analysis period, January 2017 - August 2018;
- for sales, canceled and unavailable orders are not counted;
- revenue = sum of the product prices (price), without the shipping cost;
- at most 3 tables in one query.

Writing style of the queries:
- every table gets a short alias with AS (orders AS o, order_items AS oi,
  products AS p, customers AS c, order_reviews AS r, order_payments AS op,
  sellers AS s, seller_scorecard AS sc), so o.order_id means the column
  order_id of the table orders;
- computed columns get a name with AS (for example SUM(oi.price) AS revenue),
  which can be used again in ORDER BY;
- the sales exclude two statuses with NOT IN ('canceled', 'unavailable').

Optional filters (for example the state): the function starts from the
base query and, only if a value is chosen, adds " AND ... = ?" to the SQL
text and the value to the list of parameters.

The file has two groups of functions:
- queries a-f: totals for the whole analysis period;
- functions of the dashboard (app.py): they read the rows that respect the
  filters chosen by the user, and the app computes the totals in pandas.
"""

import sqlite3

import pandas as pd


# Analysis period (the end date is excluded). Dates are stored as text
# "YYYY-MM-DD HH:MM:SS", so comparing them as text works like comparing dates.
START_DATE = "2017-01-01"
END_DATE = "2018-09-01"


def open_connection(db_path):
    """Open a connection to the database."""
    connection = sqlite3.connect(db_path)
    return connection


def run_query(connection, sql, params, columns):
    """
    Run a query and return the result as a DataFrame.

    fetchall() returns a list of rows (one tuple per row); the column names
    are given by us, in the same order as in the SELECT.
    """
    cursor = connection.cursor()
    cursor.execute(sql, params)
    rows = cursor.fetchall()
    return pd.DataFrame(rows, columns=columns)


# ---------------------------------------------------------------------------
# a. Revenue and orders by category
# ---------------------------------------------------------------------------

def sales_by_category(connection, top_n=10):
    """
    Revenue and number of orders for each product category (top N by revenue).

    Tables: order_items (price of each product sold) + products (category)
    + orders (purchase date and status, for the period and the canceled
    orders). COUNT(DISTINCT ...) counts every order once, also when it has
    more products of the same category.
    The rows are sorted by revenue and LIMIT keeps only the first top_n.
    """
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
    """
    Revenue and number of orders for each customer state.

    Tables: orders (period and status) + order_items (prices)
    + customers (state of the customer).
    """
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
    """
    Revenue and number of orders for each month of purchase.

    Tables: orders (date, period, status) + order_items (prices)
    + customers (state, for the optional filter).
    strftime('%Y-%m', date) gives the year and the month of a date (for
    example "2017-11"), so GROUP BY month makes one row per month.
    The optional filter on the state goes in WHERE, so it is added before
    GROUP BY.
    """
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

    # Optional filter: added only if a state is chosen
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
    Mean review score and % of late orders for each customer state.

    Two queries, merged in pandas:

    1. Late orders - tables: orders + customers. Every order is one row, so
       every order counts once. is_late is 1 (late), 0 (on time) or NULL
       (not delivered): AVG ignores NULL, so AVG(is_late) is the share of
       late orders among the delivered ones, and * 100 gives a percentage.

    2. Review score - tables: orders + customers + order_reviews. Every
       review counts once (an order with two reviews counts twice).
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
    Sellers with the highest revenue, with their tier from the scorecard.

    Tables: order_items (products sold) + orders (period and status)
    + seller_scorecard (tier, mean score and late rate from business_logic.py).
    GROUP BY computes revenue and number of orders of each seller.
    HAVING keeps only the groups (sellers) with at least min_orders orders:
    WHERE filters the rows before GROUP BY, HAVING filters the groups after
    it. Then the sellers are sorted by revenue and LIMIT keeps the first
    top_n. City and state of each seller are added in pandas with pd.merge,
    from the sellers table read from the database (a fourth table in the
    SQL query would be too many).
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

    # City and state of the sellers, from the sellers table of the database
    sellers_sql = "SELECT seller_id, seller_city, seller_state FROM sellers"
    sellers = run_query(connection, sellers_sql, [], ["seller_id", "city", "state"])
    result = pd.merge(result, sellers, on="seller_id", how="left")

    # Order of the columns: seller, place, then the numbers
    result = result[["seller_id", "city", "state", "tier", "revenue", "orders", "avg_review_score", "late_percent"]]
    return result


# ---------------------------------------------------------------------------
# f. Share of revenue by payment method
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
        SELECT op.payment_type,
               COUNT(DISTINCT op.order_id) AS orders,
               SUM(op.payment_value) AS amount_paid
        FROM order_payments AS op
        JOIN orders AS o ON o.order_id = op.order_id
        WHERE o.order_purchase_timestamp >= ?
          AND o.order_purchase_timestamp < ?
          AND o.order_status NOT IN ('canceled', 'unavailable')
        GROUP BY op.payment_type
        ORDER BY amount_paid DESC
    """
    params = [START_DATE, END_DATE]
    result = run_query(connection, sql, params, ["payment_type", "orders", "amount_paid"])
    result["share_percent"] = result["amount_paid"] / result["amount_paid"].sum() * 100
    return result


# ---------------------------------------------------------------------------
# Functions of the dashboard (app.py)
# ---------------------------------------------------------------------------
# The filters on the period and on the category are in SQL, with ?.
# The filter on the states is in pandas (filter_states in app.py): sales by
# state AND category need four tables (orders, order_items, products,
# customers), and we use at most 3 tables in one query. Reading all the
# states also gives the national average, used as a comparison in the app.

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
    """
    Orders purchased in a period (end_date is excluded), one row per order.

    Tables: orders + customers (state of the customer).
    """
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
    """
    Order lines of a period, one row per product sold.

    Tables: order_items + orders (purchase date) + products (category).
    The filter on the category is added only if a category is chosen.
    """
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
    """
    Review score of each order of a period: the mean of its reviews.

    Tables: order_reviews + orders (purchase date).
    """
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
    """
    Tier, city and state of each seller.

    Tables: seller_scorecard (tier, computed on the whole analysis period)
    + sellers (city and state).
    """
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
    Data of a period and a category, for all the states. Returns two DataFrames:

    - orders: one row per order, with its review score (all the statuses);
    - sales: one row per product sold, with the data of its order, without
      canceled and unavailable orders.

    category is None for all the categories. If a category is chosen, orders
    has only the orders with at least one product of that category.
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
