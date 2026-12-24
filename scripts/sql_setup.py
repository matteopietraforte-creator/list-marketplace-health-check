"""
SQLite database.

Builds data/olist.db from the cleaned CSV files in data/processed/. If the
database already has data, nothing is done: to build it again, delete
data/olist.db and run this script.

Run it from the project folder with:
    python scripts/sql_setup.py
"""

import sqlite3

import pandas as pd


PROCESSED_DIR = "data/processed/"
DB_PATH = "data/olist.db"


# ---------------------------------------------------------------------------
# CREATE TABLE statements
# ---------------------------------------------------------------------------
# Dates are stored as text "YYYY-MM-DD HH:MM:SS", which sorts like a date.
# FOREIGN KEY declares the links between the tables (every order belongs to
# a customer...), so the "parent" tables are created first.
# order_items and order_reviews have no unique column, so they get an extra
# "id" column as PRIMARY KEY (numbers created in load_table).

CREATE_STATEMENTS = {
    "customers": """
        CREATE TABLE customers (
            customer_id              TEXT PRIMARY KEY,
            customer_unique_id       TEXT,
            customer_zip_code_prefix INTEGER,
            customer_city            TEXT,
            customer_state           TEXT
        )
    """,
    "sellers": """
        CREATE TABLE sellers (
            seller_id              TEXT PRIMARY KEY,
            seller_zip_code_prefix INTEGER,
            seller_city            TEXT,
            seller_state           TEXT
        )
    """,
    "products": """
        CREATE TABLE products (
            product_id                    TEXT PRIMARY KEY,
            product_name_length           INTEGER,
            product_description_length    INTEGER,
            product_photos_qty            INTEGER,
            product_weight_g              REAL,
            product_length_cm             REAL,
            product_height_cm             REAL,
            product_width_cm              REAL,
            product_category_name_english TEXT
        )
    """,
    "orders": """
        CREATE TABLE orders (
            order_id                      TEXT PRIMARY KEY,
            customer_id                   TEXT,
            order_status                  TEXT,
            order_purchase_timestamp      TEXT,
            order_approved_at             TEXT,
            order_delivered_carrier_date  TEXT,
            order_delivered_customer_date TEXT,
            order_estimated_delivery_date TEXT,
            delivery_days                 INTEGER,
            delay_days                    INTEGER,
            is_late                       INTEGER,  -- 1 = late, 0 = on time, NULL = not delivered
            FOREIGN KEY (customer_id) REFERENCES customers (customer_id)
        )
    """,
    "order_items": """
        CREATE TABLE order_items (
            id                  INTEGER PRIMARY KEY,
            order_id            TEXT,
            order_item_id       INTEGER,  -- position of the product in the order: 1, 2, 3...
            product_id          TEXT,
            seller_id           TEXT,
            shipping_limit_date TEXT,
            price               REAL,
            freight_value       REAL,
            FOREIGN KEY (order_id)   REFERENCES orders (order_id),
            FOREIGN KEY (product_id) REFERENCES products (product_id),
            FOREIGN KEY (seller_id)  REFERENCES sellers (seller_id)
        )
    """,
    "order_reviews": """
        CREATE TABLE order_reviews (
            id                      INTEGER PRIMARY KEY,
            review_id               TEXT,  -- not unique: one review can refer to more orders
            order_id                TEXT,
            review_score            INTEGER,
            review_comment_title    TEXT,
            review_comment_message  TEXT,
            review_creation_date    TEXT,
            review_answer_timestamp TEXT,
            FOREIGN KEY (order_id) REFERENCES orders (order_id)
        )
    """,
    "seller_scorecard": """
        CREATE TABLE seller_scorecard (
            seller_id        TEXT PRIMARY KEY,
            revenue          REAL,
            orders           INTEGER,
            avg_review_score REAL,
            late_percent     REAL,
            tier             TEXT,
            FOREIGN KEY (seller_id) REFERENCES sellers (seller_id)
        )
    """,
}

TABLES_WITH_ID = ["order_items", "order_reviews"]

# Which CSV file fills each table (same order as CREATE_STATEMENTS)
CSV_FILES = {
    "customers": "customers.csv",
    "sellers": "sellers.csv",
    "products": "products.csv",
    "orders": "orders.csv",
    "order_items": "order_items.csv",
    "order_reviews": "order_reviews.csv",
    "seller_scorecard": "seller_scorecard.csv",
}


# ---------------------------------------------------------------------------
# Functions
# ---------------------------------------------------------------------------

def load_table(cursor, table_name, csv_file):
    """Read one CSV file and insert all its rows into a table with executemany."""
    df = pd.read_csv(PROCESSED_DIR + csv_file)

    # id = 1, 2, ..., number of rows (range stops before its end, so len(df) + 1)
    if table_name in TABLES_WITH_ID:
        df["id"] = range(1, len(df) + 1)

    # One ? for each column, for example INSERT INTO sellers (seller_id, seller_city) VALUES (?, ?).
    # Only values can be passed with ?: table and column names come from our own files.
    columns = list(df.columns)
    column_list = ", ".join(columns)
    placeholders = ", ".join(["?"] * len(columns))
    sql = "INSERT INTO " + table_name + " (" + column_list + ") VALUES (" + placeholders + ")"

    # executemany runs the INSERT once for every row; missing values become NULL
    cursor.executemany(sql, df.values)


def build_database(db_path=DB_PATH):
    """
    Create and fill the tables, only if seller_scorecard is still empty.

    All the rows are saved together by commit() at the end, so an interrupted
    run leaves empty tables and the next run fills them.
    """
    connection = sqlite3.connect(db_path)
    cursor = connection.cursor()

    # SQLite checks the FOREIGN KEY links only if this is ON (it is OFF by default):
    # a row that points to a missing order, product, seller or customer is refused
    cursor.execute("PRAGMA foreign_keys = ON")

    for table_name in CREATE_STATEMENTS:
        try:
            cursor.execute(CREATE_STATEMENTS[table_name])
        except Exception:
            pass  # the table already exists: keep it

    cursor.execute("SELECT COUNT(*) FROM seller_scorecard")
    rows = cursor.fetchall()  # one row: [(count,)]
    if rows[0][0] > 0:
        print("The database", db_path, "already has data: nothing to do.")
        print("To build it again from the CSV files, delete the file and run this again.")
        connection.close()
        return

    for table_name in CSV_FILES:
        load_table(cursor, table_name, CSV_FILES[table_name])

    connection.commit()

    print("Rows per table:")
    for table_name in CREATE_STATEMENTS:
        cursor.execute("SELECT COUNT(*) FROM " + table_name)
        rows = cursor.fetchall()
        print("  ", table_name, rows[0][0])

    connection.close()
    print("Database saved in:", db_path)


if __name__ == "__main__":
    build_database(DB_PATH)
