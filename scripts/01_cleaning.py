"""
Step 2 - Data cleaning.

This script reads the 9 raw Olist CSV files from data/raw/, cleans each
table and saves the cleaned tables as CSV files in data/processed/.
At the end it prints a cleaning report with the number of rows and the
number of missing values before and after cleaning, for every table.

Run it from the project folder with:
    python scripts/01_cleaning.py
"""

from pathlib import Path

import pandas as pd


# Folders used by the script (paths are relative to the project folder)
PROJECT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_DIR / "data" / "raw"
PROCESSED_DIR = PROJECT_DIR / "data" / "processed"

# Approximate limits of Brazil (northernmost, southernmost,
# westernmost and easternmost points of the country)
BRAZIL_LAT_MIN = -33.75
BRAZIL_LAT_MAX = 5.27
BRAZIL_LNG_MIN = -73.99
BRAZIL_LNG_MAX = -34.79


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def load_csv(file_name):
    """Read one CSV file from the raw data folder and return a DataFrame."""
    return pd.read_csv(RAW_DIR / file_name)


def save_csv(df, file_name):
    """Save a DataFrame as a CSV file in the processed data folder."""
    df.to_csv(PROCESSED_DIR / file_name, index=False)


def clean_city_names(city_column):
    """
    Clean a column of city names.

    The names are converted to lowercase, spaces at the start and at the
    end are removed, and two or more spaces in a row become one space.
    """
    city_column = city_column.str.lower()
    city_column = city_column.str.strip()
    city_column = city_column.str.replace(r"\s+", " ", regex=True)
    return city_column


def add_to_report(report, table_name, df_before, df_after):
    """Add one row to the cleaning report (rows and missing values)."""
    report.append({
        "table": table_name,
        "rows_before": len(df_before),
        "rows_after": len(df_after),
        "missing_before": df_before.isna().sum().sum(),
        "missing_after": df_after.isna().sum().sum(),
    })


# ---------------------------------------------------------------------------
# One cleaning function for each table
# ---------------------------------------------------------------------------

def clean_orders(orders):
    """
    Clean the orders table.

    - The 5 date columns are converted to datetime.
    - delivery_days: days between the purchase and the delivery to the customer.
    - delay_days: days between the estimated delivery date and the real one
      (a positive number means the order arrived late).
    - is_late: True if the order arrived after the estimated date.

    Orders without a delivery date (for example canceled or not yet
    delivered) are kept: their three new columns stay empty.
    """
    orders = orders.copy()

    date_columns = [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]
    for column in date_columns:
        orders[column] = pd.to_datetime(orders[column])

    # Subtracting two dates gives a time difference; .dt.days keeps
    # only the number of whole days. Missing dates give a missing result.
    delivery_time = orders["order_delivered_customer_date"] - orders["order_purchase_timestamp"]
    orders["delivery_days"] = delivery_time.dt.days

    delay_time = orders["order_delivered_customer_date"] - orders["order_estimated_delivery_date"]
    orders["delay_days"] = delay_time.dt.days

    # is_late is True/False, and empty when the order has no delivery date.
    # The "boolean" type is the pandas True/False type that allows empty values.
    orders["is_late"] = (orders["delay_days"] > 0).astype("boolean")
    orders.loc[orders["delay_days"].isna(), "is_late"] = pd.NA

    return orders


def clean_order_items(order_items):
    """
    Clean the order items table.

    - shipping_limit_date is converted to datetime.
    - price and freight_value are checked: rows with a negative value
      are removed (in this dataset there are none, but the check stays).
    """
    order_items = order_items.copy()

    order_items["shipping_limit_date"] = pd.to_datetime(order_items["shipping_limit_date"])

    negative_price = order_items["price"] < 0
    negative_freight = order_items["freight_value"] < 0
    print("order_items: rows with negative price:", negative_price.sum())
    print("order_items: rows with negative freight_value:", negative_freight.sum())

    # Keep only the rows where both values are zero or positive
    order_items = order_items[(order_items["price"] >= 0) & (order_items["freight_value"] >= 0)]

    return order_items


def clean_order_payments(order_payments):
    """
    Clean the order payments table.

    - Rows with payment_type "not_defined" are removed: there are only a
      few of them and their payment_value is 0, so they carry no information.
    - payment_installments = 0 is not possible (every payment has at least
      one installment), so these values are replaced with 1.
    """
    order_payments = order_payments.copy()

    not_defined = order_payments["payment_type"] == "not_defined"
    print("order_payments: rows with payment_type 'not_defined':", not_defined.sum())
    order_payments = order_payments[order_payments["payment_type"] != "not_defined"]

    zero_installments = order_payments["payment_installments"] == 0
    print("order_payments: rows with payment_installments = 0:", zero_installments.sum())
    order_payments.loc[zero_installments, "payment_installments"] = 1

    return order_payments


def clean_order_reviews(order_reviews):
    """
    Clean the order reviews table.

    - The two date columns are converted to datetime.
    - Reviews with the same review_id are duplicates: only the first one
      is kept.
    - Missing comment titles and messages are normal (the customer did not
      write a comment), so they are left empty.
    """
    order_reviews = order_reviews.copy()

    order_reviews["review_creation_date"] = pd.to_datetime(order_reviews["review_creation_date"])
    order_reviews["review_answer_timestamp"] = pd.to_datetime(order_reviews["review_answer_timestamp"])

    duplicated_ids = order_reviews["review_id"].duplicated()
    print("order_reviews: duplicated review_id rows removed:", duplicated_ids.sum())
    order_reviews = order_reviews.drop_duplicates(subset="review_id", keep="first")

    return order_reviews


def clean_products(products, translation):
    """
    Clean the products table.

    - Misspelled column names are corrected ("lenght" -> "length").
    - The category names are translated into English using the translation
      table. Categories that are missing or have no translation become "unknown".
    - Missing weight and size values are filled with the median of the
      product's category. If a whole category has no values, the median
      of all products is used.
    """
    products = products.copy()

    products = products.rename(columns={
        "product_name_lenght": "product_name_length",
        "product_description_lenght": "product_description_length",
    })

    # A left merge keeps all the products, also the ones without a translation
    products = products.merge(translation, on="product_category_name", how="left")
    products["product_category_name_english"] = products["product_category_name_english"].fillna("unknown")

    # The Portuguese name is not needed any more: we keep only the English one
    products = products.drop(columns="product_category_name")

    measure_columns = [
        "product_weight_g",
        "product_length_cm",
        "product_height_cm",
        "product_width_cm",
    ]
    for column in measure_columns:
        # For every product, transform("median") gives the median value
        # of the category the product belongs to
        category_median = products.groupby("product_category_name_english")[column].transform("median")
        products[column] = products[column].fillna(category_median)

        # If some values are still missing, use the median of all products
        products[column] = products[column].fillna(products[column].median())

    return products


def clean_customers(customers):
    """Clean the customers table: the city names are cleaned."""
    customers = customers.copy()
    customers["customer_city"] = clean_city_names(customers["customer_city"])
    return customers


def clean_sellers(sellers):
    """Clean the sellers table: the city names are cleaned."""
    sellers = sellers.copy()
    sellers["seller_city"] = clean_city_names(sellers["seller_city"])
    return sellers


def clean_geolocation(geolocation):
    """
    Clean the geolocation table.

    - Only the coordinates inside the limits of Brazil are kept.
    - The table has many rows for the same zip code prefix, so the rows are
      grouped by zip code prefix and we keep the mean latitude and longitude.
      In this way there is one row for each zip code prefix.
    """
    inside_brazil = (
        (geolocation["geolocation_lat"] >= BRAZIL_LAT_MIN)
        & (geolocation["geolocation_lat"] <= BRAZIL_LAT_MAX)
        & (geolocation["geolocation_lng"] >= BRAZIL_LNG_MIN)
        & (geolocation["geolocation_lng"] <= BRAZIL_LNG_MAX)
    )
    print("geolocation: rows outside Brazil removed:", (~inside_brazil).sum())
    geolocation = geolocation[inside_brazil]

    geolocation = geolocation.groupby("geolocation_zip_code_prefix", as_index=False).agg(
        geolocation_lat=("geolocation_lat", "mean"),
        geolocation_lng=("geolocation_lng", "mean"),
    )

    return geolocation


# ---------------------------------------------------------------------------
# Main program
# ---------------------------------------------------------------------------

def main():
    """Load, clean and save all the tables, then print the cleaning report."""
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    report = []

    # Read the raw files
    orders = load_csv("olist_orders_dataset.csv")
    order_items = load_csv("olist_order_items_dataset.csv")
    order_payments = load_csv("olist_order_payments_dataset.csv")
    order_reviews = load_csv("olist_order_reviews_dataset.csv")
    products = load_csv("olist_products_dataset.csv")
    translation = load_csv("product_category_name_translation.csv")
    customers = load_csv("olist_customers_dataset.csv")
    sellers = load_csv("olist_sellers_dataset.csv")
    geolocation = load_csv("olist_geolocation_dataset.csv")

    # Clean every table
    print("Cleaning details")
    print("----------------")
    orders_clean = clean_orders(orders)
    order_items_clean = clean_order_items(order_items)
    order_payments_clean = clean_order_payments(order_payments)
    order_reviews_clean = clean_order_reviews(order_reviews)
    products_clean = clean_products(products, translation)
    customers_clean = clean_customers(customers)
    sellers_clean = clean_sellers(sellers)
    geolocation_clean = clean_geolocation(geolocation)

    # Save the cleaned tables
    save_csv(orders_clean, "orders.csv")
    save_csv(order_items_clean, "order_items.csv")
    save_csv(order_payments_clean, "order_payments.csv")
    save_csv(order_reviews_clean, "order_reviews.csv")
    save_csv(products_clean, "products.csv")
    save_csv(customers_clean, "customers.csv")
    save_csv(sellers_clean, "sellers.csv")
    save_csv(geolocation_clean, "geolocation.csv")

    # Build and print the cleaning report
    add_to_report(report, "orders", orders, orders_clean)
    add_to_report(report, "order_items", order_items, order_items_clean)
    add_to_report(report, "order_payments", order_payments, order_payments_clean)
    add_to_report(report, "order_reviews", order_reviews, order_reviews_clean)
    add_to_report(report, "products", products, products_clean)
    add_to_report(report, "customers", customers, customers_clean)
    add_to_report(report, "sellers", sellers, sellers_clean)
    add_to_report(report, "geolocation", geolocation, geolocation_clean)

    report = pd.DataFrame(report)
    print()
    print("Cleaning report")
    print("---------------")
    print(report.to_string(index=False))
    print()
    print("Cleaned files saved in:", PROCESSED_DIR)


if __name__ == "__main__":
    main()
