"""
Step 5 - SQL queries.

One function for each query. Every function receives an open connection
to the SQLite database (see sql_setup.py), runs the query with parameters
(?), reads the result with fetchall and returns a pandas DataFrame.

Common rules of the queries (the same as in the pandas analysis of Step 3):
- only orders purchased in the analysis period, January 2017 - August 2018;
- for sales, canceled and unavailable orders are not counted;
- revenue = sum of the product prices (price), without the shipping cost;
- at most 3 tables in one query.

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
    The rows are sorted by revenue in SQL; the first top_n rows are kept
    in Python with rows[:top_n].
    """
    sql = """
        SELECT products.product_category_name_english,
               SUM(order_items.price),
               COUNT(DISTINCT order_items.order_id)
        FROM order_items
        JOIN products ON products.product_id = order_items.product_id
        JOIN orders   ON orders.order_id     = order_items.order_id
        WHERE orders.order_purchase_timestamp >= ?
          AND orders.order_purchase_timestamp < ?
          AND orders.order_status != 'canceled'
          AND orders.order_status != 'unavailable'
        GROUP BY products.product_category_name_english
        ORDER BY SUM(order_items.price) DESC
    """
    params = [START_DATE, END_DATE]

    cursor = connection.cursor()
    cursor.execute(sql, params)
    rows = cursor.fetchall()
    rows = rows[:top_n]  # keep only the first top_n categories
    return pd.DataFrame(rows, columns=["category", "revenue", "orders"])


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
        SELECT customers.customer_state,
               SUM(order_items.price),
               COUNT(DISTINCT orders.order_id)
        FROM orders
        JOIN order_items ON order_items.order_id = orders.order_id
        JOIN customers   ON customers.customer_id = orders.customer_id
        WHERE orders.order_purchase_timestamp >= ?
          AND orders.order_purchase_timestamp < ?
          AND orders.order_status != 'canceled'
          AND orders.order_status != 'unavailable'
        GROUP BY customers.customer_state
        ORDER BY SUM(order_items.price) DESC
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
    SQL returns one row per product sold with its purchase date; the rows
    are then grouped by month in pandas (str(d)[:7] keeps the first 7
    characters of a date: year and month, for example "2017-11").
    """
    sql = """
        SELECT orders.order_purchase_timestamp,
               orders.order_id,
               order_items.price
        FROM orders
        JOIN order_items ON order_items.order_id = orders.order_id
        JOIN customers   ON customers.customer_id = orders.customer_id
        WHERE orders.order_purchase_timestamp >= ?
          AND orders.order_purchase_timestamp < ?
          AND orders.order_status != 'canceled'
          AND orders.order_status != 'unavailable'
    """
    params = [START_DATE, END_DATE]

    # Optional filter: added only if a state is chosen
    if state is not None:
        sql = sql + " AND customers.customer_state = ?"
        params.append(state)

    lines = run_query(connection, sql, params, ["purchase_timestamp", "order_id", "price"])

    # Group by month in pandas
    lines["month"] = lines["purchase_timestamp"].apply(lambda d: str(d)[:7])
    result = lines.groupby("month").agg(
        revenue=("price", "sum"),
        orders=("order_id", "nunique"),
    )
    result = result.reset_index()
    return result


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
        SELECT customers.customer_state,
               COUNT(orders.order_id),
               AVG(orders.is_late) * 100
        FROM orders
        JOIN customers ON customers.customer_id = orders.customer_id
        WHERE orders.order_purchase_timestamp >= ?
          AND orders.order_purchase_timestamp < ?
        GROUP BY customers.customer_state
    """
    score_sql = """
        SELECT customers.customer_state,
               AVG(order_reviews.review_score)
        FROM orders
        JOIN customers     ON customers.customer_id = orders.customer_id
        JOIN order_reviews ON order_reviews.order_id = orders.order_id
        WHERE orders.order_purchase_timestamp >= ?
          AND orders.order_purchase_timestamp < ?
        GROUP BY customers.customer_state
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
    + seller_scorecard (tier, mean score and late rate of Step 4).
    GROUP BY computes revenue and number of orders of each seller.
    Then, in pandas:
    - city and state of each seller are added with pd.merge, from the
      sellers table read from the database (a fourth table in the SQL
      query would be too many);
    - we keep only the sellers with at least min_orders orders and the
      first top_n rows.
    """
    sql = """
        SELECT order_items.seller_id,
               seller_scorecard.tier,
               SUM(order_items.price),
               COUNT(DISTINCT order_items.order_id),
               seller_scorecard.avg_review_score,
               seller_scorecard.late_percent
        FROM order_items
        JOIN orders           ON orders.order_id = order_items.order_id
        JOIN seller_scorecard ON seller_scorecard.seller_id = order_items.seller_id
        WHERE orders.order_purchase_timestamp >= ?
          AND orders.order_purchase_timestamp < ?
          AND orders.order_status != 'canceled'
          AND orders.order_status != 'unavailable'
        GROUP BY order_items.seller_id, seller_scorecard.tier,
                 seller_scorecard.avg_review_score, seller_scorecard.late_percent
        ORDER BY SUM(order_items.price) DESC
    """
    params = [START_DATE, END_DATE]
    columns = ["seller_id", "tier", "revenue", "orders", "avg_review_score", "late_percent"]
    result = run_query(connection, sql, params, columns)

    # City and state of the sellers, from the sellers table of the database
    sellers_sql = "SELECT seller_id, seller_city, seller_state FROM sellers"
    sellers = run_query(connection, sellers_sql, [], ["seller_id", "city", "state"])
    result = pd.merge(result, sellers, on="seller_id", how="left")

    # Order of the columns: seller, place, then the numbers
    result = result[["seller_id", "city", "state", "tier", "revenue", "orders", "avg_review_score", "late_percent"]]

    # Filter on the number of orders in pandas, after the query
    result = result[result["orders"] >= min_orders]
    result = result.head(top_n)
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
        SELECT order_payments.payment_type,
               COUNT(DISTINCT order_payments.order_id),
               SUM(order_payments.payment_value)
        FROM order_payments
        JOIN orders ON orders.order_id = order_payments.order_id
        WHERE orders.order_purchase_timestamp >= ?
          AND orders.order_purchase_timestamp < ?
          AND orders.order_status != 'canceled'
          AND orders.order_status != 'unavailable'
        GROUP BY order_payments.payment_type
        ORDER BY SUM(order_payments.payment_value) DESC
    """
    params = [START_DATE, END_DATE]
    result = run_query(connection, sql, params, ["payment_type", "orders", "amount_paid"])
    result["share_percent"] = result["amount_paid"] / result["amount_paid"].sum() * 100
    return result


# ---------------------------------------------------------------------------
# Functions of the dashboard (app.py)
# ---------------------------------------------------------------------------
# The filters on the period and on the category are in SQL, with ?.
# The filter on the states is in pandas: sales by state AND category need
# four tables (orders, order_items, products, customers), and we use at
# most 3 tables in one query.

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
        SELECT orders.order_id,
               orders.order_status,
               orders.order_purchase_timestamp,
               orders.delay_days,
               orders.is_late,
               customers.customer_state
        FROM orders
        JOIN customers ON customers.customer_id = orders.customer_id
        WHERE orders.order_purchase_timestamp >= ?
          AND orders.order_purchase_timestamp < ?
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
        SELECT order_items.order_id,
               order_items.seller_id,
               order_items.price,
               products.product_category_name_english
        FROM order_items
        JOIN orders   ON orders.order_id     = order_items.order_id
        JOIN products ON products.product_id = order_items.product_id
        WHERE orders.order_purchase_timestamp >= ?
          AND orders.order_purchase_timestamp < ?
    """
    params = [start_date, end_date]

    if category is not None:
        sql = sql + " AND products.product_category_name_english = ?"
        params.append(category)

    return run_query(connection, sql, params, ["order_id", "seller_id", "price", "category"])


def load_order_scores(connection, start_date, end_date):
    """
    Review score of each order of a period: the mean of its reviews.

    Tables: order_reviews + orders (purchase date).
    """
    sql = """
        SELECT order_reviews.order_id,
               AVG(order_reviews.review_score)
        FROM order_reviews
        JOIN orders ON orders.order_id = order_reviews.order_id
        WHERE orders.order_purchase_timestamp >= ?
          AND orders.order_purchase_timestamp < ?
        GROUP BY order_reviews.order_id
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
        SELECT seller_scorecard.seller_id,
               seller_scorecard.tier,
               sellers.seller_city,
               sellers.seller_state
        FROM seller_scorecard
        JOIN sellers ON sellers.seller_id = seller_scorecard.seller_id
    """
    return run_query(connection, sql, [], ["seller_id", "tier", "city", "state"])


def load_selection(connection, start_date, end_date, category, states):
    """
    Data that respect all the filters of the app. Returns two DataFrames:

    - orders: one row per order, with its review score (all the statuses);
    - sales: one row per product sold, with the data of its order, without
      canceled and unavailable orders.

    category is None for all the categories; states is a list, and an empty
    list means all the states. If a category is chosen, orders has only the
    orders with at least one product of that category.
    """
    orders = load_orders(connection, start_date, end_date)
    scores = load_order_scores(connection, start_date, end_date)
    lines = load_lines(connection, start_date, end_date, category)

    orders = orders.merge(scores, on="order_id", how="left")

    if len(states) > 0:
        orders = orders[orders["state"].isin(states)]
    if category is not None:
        orders = orders[orders["order_id"].isin(lines["order_id"])]

    # "inner" keeps only the lines of the orders that passed the filters
    sales = lines.merge(orders, on="order_id", how="inner")
    sold = (sales["order_status"] != "canceled") & (sales["order_status"] != "unavailable")
    sales = sales[sold].copy()

    # The first 7 characters of a date are the year and the month
    sales["month"] = sales["purchase_timestamp"].apply(lambda d: str(d)[:7])

    return orders, sales
