"""
Data cleaning.

Reads the raw Olist CSV files from data/raw/, cleans them and saves them in
data/processed/, then prints a cleaning report (rows and missing values).
The payments and geolocation files are not used. Customers and sellers are
saved as they are: the analysis uses only their state, not their city.

Run it from the project folder with:
    python scripts/01_cleaning.py
"""

import numpy as np
import pandas as pd


RAW_DIR = "data/raw/"
PROCESSED_DIR = "data/processed/"


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def load_csv(file_name):
    """Read one raw CSV file."""
    return pd.read_csv(RAW_DIR + file_name)


def save_csv(df, file_name):
    """Save a DataFrame in the processed folder."""
    df.to_csv(PROCESSED_DIR + file_name, index=False)


def add_to_report(report, table_name, df_before, df_after):
    """Add one row (rows and missing values) to the cleaning report."""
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
    """Convert the dates and add delivery_days, delay_days and is_late (empty if not delivered)."""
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

    # .dt.days keeps the whole days; a missing date gives a missing result
    delivery_time = orders["order_delivered_customer_date"] - orders["order_purchase_timestamp"]
    orders["delivery_days"] = delivery_time.dt.days

    # A delivery before the purchase means a wrong date: we set it to missing
    orders.loc[orders["delivery_days"] < 0, "delivery_days"] = None

    delay_time = orders["order_delivered_customer_date"] - orders["order_estimated_delivery_date"]
    orders["delay_days"] = delay_time.dt.days

    # A missing delay gives False in the comparison (so 0 with np.where):
    # is_late is set back to empty for the orders without a delivery date
    orders["is_late"] = np.where(orders["delay_days"] > 0, 1.0, 0.0)
    orders.loc[orders["delay_days"].isna(), "is_late"] = None

    return orders


def clean_order_items(order_items):
    """Convert shipping_limit_date and remove rows with a negative price or freight (none here)."""
    order_items = order_items.copy()

    order_items["shipping_limit_date"] = pd.to_datetime(order_items["shipping_limit_date"])

    negative_price = order_items["price"] < 0
    negative_freight = order_items["freight_value"] < 0
    print("order_items: rows with negative price:", negative_price.sum())
    print("order_items: rows with negative freight_value:", negative_freight.sum())

    order_items = order_items[(order_items["price"] >= 0) & (order_items["freight_value"] >= 0)]

    return order_items


def clean_order_reviews(order_reviews):
    """Convert the dates and remove the repeated (review_id, order_id) pairs."""
    order_reviews = order_reviews.copy()

    order_reviews["review_creation_date"] = pd.to_datetime(order_reviews["review_creation_date"])
    order_reviews["review_answer_timestamp"] = pd.to_datetime(order_reviews["review_answer_timestamp"])

    # One review can refer to several orders made together, so a repeated
    # review_id is kept; only a repeated (review_id, order_id) pair is a duplicate
    repeated_ids = len(order_reviews) - order_reviews["review_id"].nunique()
    print("order_reviews: rows with a repeated review_id (kept):", repeated_ids)

    rows_before = len(order_reviews)
    order_reviews = order_reviews.drop_duplicates(subset=["review_id", "order_id"], keep="first")
    print("order_reviews: duplicated (review_id, order_id) rows removed:", rows_before - len(order_reviews))

    return order_reviews


def clean_products(products, translation):
    """Fix the column names, translate the categories and fill the missing sizes with medians."""
    products = products.copy()

    products = products.rename(columns={
        "product_name_lenght": "product_name_length",
        "product_description_lenght": "product_description_length",
    })

    # A left merge keeps the products without a translation: they become "unknown"
    products = products.merge(translation, on="product_category_name", how="left")
    products["product_category_name_english"] = products["product_category_name_english"].fillna("unknown")
    products = products.drop(columns="product_category_name")

    measure_columns = [
        "product_weight_g",
        "product_length_cm",
        "product_height_cm",
        "product_width_cm",
    ]
    for column in measure_columns:
        # transform("median") gives each product the median of its own category
        category_median = products.groupby("product_category_name_english")[column].transform("median")
        products[column] = products[column].fillna(category_median)

        # Categories with no values at all: median of all the products
        # (dropna first, because np.median with missing values gives a missing value)
        overall_median = np.median(products[column].dropna())
        products[column] = products[column].fillna(overall_median)

    return products


# ---------------------------------------------------------------------------
# Main program
# ---------------------------------------------------------------------------

def main():
    """Load, clean and save all the tables, then print the cleaning report."""
    report = []

    orders = load_csv("olist_orders_dataset.csv")
    order_items = load_csv("olist_order_items_dataset.csv")
    order_reviews = load_csv("olist_order_reviews_dataset.csv")
    products = load_csv("olist_products_dataset.csv")
    translation = load_csv("product_category_name_translation.csv")
    customers = load_csv("olist_customers_dataset.csv")
    sellers = load_csv("olist_sellers_dataset.csv")

    print("Cleaning details")
    print("----------------")
    orders_clean = clean_orders(orders)
    order_items_clean = clean_order_items(order_items)
    order_reviews_clean = clean_order_reviews(order_reviews)
    products_clean = clean_products(products, translation)

    save_csv(orders_clean, "orders.csv")
    save_csv(order_items_clean, "order_items.csv")
    save_csv(order_reviews_clean, "order_reviews.csv")
    save_csv(products_clean, "products.csv")
    save_csv(customers, "customers.csv")
    save_csv(sellers, "sellers.csv")

    add_to_report(report, "orders", orders, orders_clean)
    add_to_report(report, "order_items", order_items, order_items_clean)
    add_to_report(report, "order_reviews", order_reviews, order_reviews_clean)
    add_to_report(report, "products", products, products_clean)
    add_to_report(report, "customers", customers, customers)
    add_to_report(report, "sellers", sellers, sellers)

    report = pd.DataFrame(report)
    print()
    print("Cleaning report")
    print("---------------")
    print(report)
    print()
    print("Cleaned files saved in:", PROCESSED_DIR)


if __name__ == "__main__":
    main()
