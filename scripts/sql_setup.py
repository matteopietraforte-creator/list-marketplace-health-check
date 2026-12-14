"""
Step 5 - SQLite database.

This module builds the SQLite database data/olist.db from the cleaned CSV
files in data/processed/. The main function is build_database(db_path):
the Streamlit app can call it at start if the .db file does not exist.

Run it from the project folder with:
    python scripts/sql_setup.py
"""

import sqlite3
from pathlib import Path

import pandas as pd


PROJECT_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = PROJECT_DIR / "data" / "processed"
DB_PATH = PROJECT_DIR / "data" / "olist.db"


# ---------------------------------------------------------------------------
# CREATE TABLE statements
# ---------------------------------------------------------------------------
# SQLite types used: TEXT (strings and dates), INTEGER, REAL (decimal numbers).
# SQLite has no date type: dates are stored as text in the format
# "YYYY-MM-DD HH:MM:SS", which can be compared and sorted like dates.
#
# The tables are created in this order because a FOREIGN KEY can only point
# to a table that already exists: first the "parent" tables (customers,
# sellers, products, geolocation), then the tables that refer to them.
#
# The zip code prefixes of customers and sellers are NOT foreign keys to
# geolocation, because some zip code prefixes are missing in geolocation
# and a foreign key would refuse those rows.

CREATE_STATEMENTS = {
    "customers": """
        CREATE TABLE customers (
            customer_id              TEXT PRIMARY KEY,
            customer_unique_id       TEXT NOT NULL,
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
            customer_id                   TEXT NOT NULL,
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
            order_id            TEXT NOT NULL,
            order_item_id       INTEGER NOT NULL,  -- position of the product in the order: 1, 2, 3...
            product_id          TEXT NOT NULL,
            seller_id           TEXT NOT NULL,
            shipping_limit_date TEXT,
            price               REAL,
            freight_value       REAL,
            PRIMARY KEY (order_id, order_item_id),
            FOREIGN KEY (order_id)   REFERENCES orders (order_id),
            FOREIGN KEY (product_id) REFERENCES products (product_id),
            FOREIGN KEY (seller_id)  REFERENCES sellers (seller_id)
        )
    """,
    "order_payments": """
        CREATE TABLE order_payments (
            order_id             TEXT NOT NULL,
            payment_sequential   INTEGER NOT NULL,  -- 1, 2, 3... when an order is paid in more ways
            payment_type         TEXT,
            payment_installments INTEGER,
            payment_value        REAL,
            PRIMARY KEY (order_id, payment_sequential),
            FOREIGN KEY (order_id) REFERENCES orders (order_id)
        )
    """,
    "order_reviews": """
        CREATE TABLE order_reviews (
            review_id               TEXT NOT NULL,
            order_id                TEXT NOT NULL,
            review_score            INTEGER,
            review_comment_title    TEXT,
            review_comment_message  TEXT,
            review_creation_date    TEXT,
            review_answer_timestamp TEXT,
            -- One review can refer to more than one order, and one order can
            -- have more than one review: only the pair is unique
            PRIMARY KEY (review_id, order_id),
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

def dataframe_to_rows(df):
    """
    Convert a DataFrame into a list of rows (one list of values per row).

    sqlite3 understands normal Python values (str, int, float, bool, None)
    but not the missing values of pandas (NaN). So every column is turned
    into Python objects and every missing value becomes None, which is
    saved as NULL in the database.
    """
    df = df.astype(object)
    df = df.where(df.notna(), None)
    return df.values.tolist()


def load_table(cursor, table_name, csv_file):
    """Read one CSV file and insert all its rows into a table with executemany."""
    df = pd.read_csv(PROCESSED_DIR / csv_file)

    # Build the INSERT statement from the column names of the CSV file,
    # with one ? for each column, for example:
    # INSERT INTO sellers (seller_id, seller_city) VALUES (?, ?)
    # Table and column names cannot be passed with ?, only values can;
    # here they come from our own files, not from the user.
    columns = df.columns.tolist()
    column_list = ", ".join(columns)
    placeholders = ", ".join(["?"] * len(columns))
    sql = f"INSERT INTO {table_name} ({column_list}) VALUES ({placeholders})"

    # executemany runs the same INSERT once for every row of the list
    rows = dataframe_to_rows(df)
    cursor.executemany(sql, rows)


def build_database(db_path=DB_PATH):
    """
    Create the SQLite database from the cleaned CSV files.

    If the database file already exists it is deleted first, so the
    database is always built from scratch and matches the CSV files.
    """
    db_path = Path(db_path)
    if db_path.exists():
        db_path.unlink()

    connection = sqlite3.connect(db_path)
    cursor = connection.cursor()

    # In SQLite foreign keys are checked only if this option is ON
    # (it must be set for every new connection)
    cursor.execute("PRAGMA foreign_keys = ON")

    for table_name in CREATE_STATEMENTS:
        cursor.execute(CREATE_STATEMENTS[table_name])

    for table_name in CSV_FILES:
        load_table(cursor, table_name, CSV_FILES[table_name])

    # Save the changes in the file
    connection.commit()

    print("Rows per table:")
    for table_name in CREATE_STATEMENTS:
        cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
        count = cursor.fetchone()[0]  # fetchone() returns a tuple with one value
        print("  ", table_name, count)

    connection.close()
    print("Database saved in:", db_path)


if __name__ == "__main__":
    build_database(DB_PATH)
