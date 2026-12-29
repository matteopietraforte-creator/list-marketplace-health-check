"""
SQLite database.

Builds data/olist.db from the CSV files of data/processed/, only if it has no
data yet (to build it again, delete the file). Run it from the project folder with:
    python scripts/database.py
"""

import sqlite3

import pandas as pd


PROCESSED_DIR = "data/processed/"
DB_PATH = "data/olist.db"

# "Parent" tables first, because the FOREIGN KEYs point to them.
# order_items and order_reviews have no unique column, so they get an "id".
TABLES = {
    "customers": """CREATE TABLE customers (
        customer_id TEXT PRIMARY KEY,
        customer_state TEXT)""",
    "sellers": """CREATE TABLE sellers (
        seller_id TEXT PRIMARY KEY,
        seller_state TEXT)""",
    "products": """CREATE TABLE products (
        product_id TEXT PRIMARY KEY,
        category TEXT)""",
    "orders": """CREATE TABLE orders (
        order_id TEXT PRIMARY KEY,
        customer_id TEXT,
        order_status TEXT,
        order_purchase_timestamp TEXT,
        delivery_days INTEGER,
        delay_days INTEGER,
        is_late INTEGER,
        FOREIGN KEY (customer_id) REFERENCES customers (customer_id))""",
    "order_items": """CREATE TABLE order_items (
        id INTEGER PRIMARY KEY,
        order_id TEXT,
        product_id TEXT,
        seller_id TEXT,
        price REAL,
        FOREIGN KEY (order_id) REFERENCES orders (order_id),
        FOREIGN KEY (product_id) REFERENCES products (product_id),
        FOREIGN KEY (seller_id) REFERENCES sellers (seller_id))""",
    "order_reviews": """CREATE TABLE order_reviews (
        id INTEGER PRIMARY KEY,
        order_id TEXT,
        review_score INTEGER,
        FOREIGN KEY (order_id) REFERENCES orders (order_id))""",
    "seller_scorecard": """CREATE TABLE seller_scorecard (
        seller_id TEXT PRIMARY KEY,
        revenue REAL,
        orders INTEGER,
        avg_review_score REAL,
        late_percent REAL,
        tier TEXT,
        FOREIGN KEY (seller_id) REFERENCES sellers (seller_id))""",
}


def database_is_ready(db_path=DB_PATH):
    """True if the database exists and has data."""
    connection = sqlite3.connect(db_path)
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT COUNT(*) FROM seller_scorecard")
        ready = cursor.fetchall()[0][0] > 0
    except Exception:
        ready = False  # the table does not exist yet
    connection.close()
    return ready


def build_database(db_path=DB_PATH):
    """Create the tables and fill them from the CSV files with executemany."""
    if database_is_ready(db_path):
        print("The database already has data:", db_path)
        return
    connection = sqlite3.connect(db_path)
    cursor = connection.cursor()
    # SQLite checks the FOREIGN KEYs only if this is ON: a row pointing to a missing key is refused
    cursor.execute("PRAGMA foreign_keys = ON")
    for name in TABLES:
        try:
            cursor.execute(TABLES[name])
        except Exception:
            pass  # empty table left by an interrupted run: keep it
        df = pd.read_csv(PROCESSED_DIR + name + ".csv")
        if name == "order_items" or name == "order_reviews":
            df["id"] = range(1, len(df) + 1)
        # One ? for each column: only values are passed with ?, never pasted into the text
        placeholders = ", ".join(["?"] * len(df.columns))
        sql = "INSERT INTO " + name + " (" + ", ".join(df.columns) + ") VALUES (" + placeholders + ")"
        cursor.executemany(sql, df.values)
        print(name, len(df), "rows")
    # commit at the end: an interrupted run saves nothing and the next run starts again
    connection.commit()
    connection.close()


if __name__ == "__main__":
    build_database()
