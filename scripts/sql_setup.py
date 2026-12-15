"""
Step 5 - SQLite database.

This module builds the SQLite database data/olist.db from the cleaned CSV
files in data/processed/. The main function is build_database(db_path).

If the database already has data, the function says so and stops. If the
tables are missing or empty, it creates and fills them. To build the
database again from the CSV files, delete the file data/olist.db and run
this script.

Run it from the project folder with:
    python scripts/sql_setup.py
"""

import sqlite3

import pandas as pd


# Paths (the script is run from the project folder)
PROCESSED_DIR = "data/processed/"
DB_PATH = "data/olist.db"


# ---------------------------------------------------------------------------
# CREATE TABLE statements
# ---------------------------------------------------------------------------
# SQLite types used: TEXT (strings and dates), INTEGER, REAL (decimal numbers).
# SQLite has no date type: dates are stored as text in the format
# "YYYY-MM-DD HH:MM:SS", which can be compared and sorted like dates.
#
# FOREIGN KEY ... REFERENCES ... declares the links between the tables
# (for example every order belongs to a customer). The tables are created
# in the order of these links: first the "parent" tables (customers,
# sellers, products, geolocation), then the tables that refer to them.
# The keys were already checked in pandas: sanity_checks() in
# 01_cleaning.py verifies that every order_id, product_id and seller_id
# of order_items exists in its main table.
#
# order_items, order_payments and order_reviews have no column that is
# unique by itself (for example one order has many items), so they get an
# extra column "id" as PRIMARY KEY. The numbers 1, 2, 3, ... are created
# in pandas before the insert (see load_table).
#
# The zip code prefixes of customers and sellers are NOT foreign keys to
# geolocation, because some zip code prefixes are missing in geolocation,
# so the link would not hold for every row.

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
    "geolocation": """
        CREATE TABLE geolocation (
            geolocation_zip_code_prefix INTEGER PRIMARY KEY,
            geolocation_lat             REAL,
            geolocation_lng             REAL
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
    "order_payments": """
        CREATE TABLE order_payments (
            id                   INTEGER PRIMARY KEY,
            order_id             TEXT,
            payment_sequential   INTEGER,  -- 1, 2, 3... when an order is paid in more ways
            payment_type         TEXT,
            payment_installments INTEGER,
            payment_value        REAL,
            FOREIGN KEY (order_id) REFERENCES orders (order_id)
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

# Tables with the extra "id" column (numbers created in load_table)
TABLES_WITH_ID = ["order_items", "order_payments", "order_reviews"]

# Which CSV file fills each table (same order as CREATE_STATEMENTS)
CSV_FILES = {
    "customers": "customers.csv",
    "sellers": "sellers.csv",
    "products": "products.csv",
    "geolocation": "geolocation.csv",
    "orders": "orders.csv",
    "order_items": "order_items.csv",
    "order_payments": "order_payments.csv",
    "order_reviews": "order_reviews.csv",
    "seller_scorecard": "seller_scorecard.csv",
}


# ---------------------------------------------------------------------------
# Functions
# ---------------------------------------------------------------------------

def load_table(cursor, table_name, csv_file):
    """Read one CSV file and insert all its rows into a table with executemany."""
    df = pd.read_csv(PROCESSED_DIR + csv_file)

    # For the tables without a unique column, create the "id" column:
    # the numbers from 1 to the number of rows (range stops before the end,
    # so we write len(df) + 1)
    if table_name in TABLES_WITH_ID:
        df["id"] = range(1, len(df) + 1)

    # Build the INSERT statement from the column names of the CSV file,
    # with one ? for each column, for example:
    # INSERT INTO sellers (seller_id, seller_city) VALUES (?, ?)
    # Table and column names cannot be passed with ?, only values can;
    # here they come from our own files, not from the user.
    columns = list(df.columns)
    column_list = ", ".join(columns)
    placeholders = ", ".join(["?"] * len(columns))
    sql = "INSERT INTO " + table_name + " (" + column_list + ") VALUES (" + placeholders + ")"

    # df.values is the table as a NumPy array (one row per row of the CSV).
    # executemany runs the same INSERT once for every row.
    # Missing values (NaN) are saved as NULL by SQLite.
    cursor.executemany(sql, df.values)


def build_database(db_path=DB_PATH):
    """
    Create the SQLite database from the cleaned CSV files.

    sqlite3.connect creates the file if it does not exist. If a table
    already exists, CREATE TABLE fails and we keep the existing table.
    Then we count the rows: if there are some, the database is already
    built and the function stops; if there are none, the tables are filled.

    All the rows are saved together by commit() at the end. If the program
    is interrupted before, no row is saved: the tables stay empty and the
    next run fills them. So one table is enough for the check.
    """
    connection = sqlite3.connect(db_path)
    cursor = connection.cursor()

    for table_name in CREATE_STATEMENTS:
        try:
            cursor.execute(CREATE_STATEMENTS[table_name])
        except Exception:
            pass  # the table already exists: keep it

    cursor.execute("SELECT COUNT(*) FROM seller_scorecard")
    rows = cursor.fetchall()  # a list with one row: [(count,)]
    if rows[0][0] > 0:
        print("The database", db_path, "already has data: nothing to do.")
        print("To build it again from the CSV files, delete the file and run this again.")
        connection.close()
        return

    for table_name in CSV_FILES:
        load_table(cursor, table_name, CSV_FILES[table_name])

    # Save the changes in the file
    connection.commit()

    print("Rows per table:")
    for table_name in CREATE_STATEMENTS:
        cursor.execute("SELECT COUNT(*) FROM " + table_name)
        rows = cursor.fetchall()  # a list with one row: [(count,)]
        print("  ", table_name, rows[0][0])

    connection.close()
    print("Database saved in:", db_path)


if __name__ == "__main__":
    build_database(DB_PATH)
