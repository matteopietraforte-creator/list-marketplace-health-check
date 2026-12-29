"""
Data cleaning.

Reads the raw Olist CSV files of data/raw/, cleans them, saves only the
columns used by the project in data/processed/ and prints a report with the
rows and the missing values before and after cleaning.

Run it from the project folder with:
    python scripts/cleaning.py
"""

import os

import numpy as np
import pandas as pd


RAW_DIR = "data/raw/"
PROCESSED_DIR = "data/processed/"


def clean_orders(orders):
    """Add delivery_days, delay_days and is_late (empty when the order was not delivered)."""
    orders = orders.copy()
    purchase = pd.to_datetime(orders["order_purchase_timestamp"])
    delivered = pd.to_datetime(orders["order_delivered_customer_date"])
    estimated = pd.to_datetime(orders["order_estimated_delivery_date"])
    orders["order_purchase_timestamp"] = purchase

    orders["delivery_days"] = (delivered - purchase).dt.days
    # A delivery before the purchase would mean a wrong date (there are none, but the check stays)
    orders.loc[orders["delivery_days"] < 0, "delivery_days"] = None
    orders["delay_days"] = (delivered - estimated).dt.days

    # A missing delay gives False in the comparison, so is_late is set back to empty
    orders["is_late"] = np.where(orders["delay_days"] > 0, 1.0, 0.0)
    orders.loc[orders["delay_days"].isna(), "is_late"] = None

    columns = ["order_id", "customer_id", "order_status", "order_purchase_timestamp",
               "delivery_days", "delay_days", "is_late"]
    return orders[columns]


def clean_order_items(order_items):
    """Keep the rows with a price of zero or more."""
    order_items = order_items[order_items["price"] >= 0]
    return order_items[["order_id", "product_id", "seller_id", "price"]]


def clean_order_reviews(order_reviews):
    """Remove the repeated (review_id, order_id) pairs."""
    # One review can refer to several orders made together, so only the pair is a duplicate
    order_reviews = order_reviews.drop_duplicates(subset=["review_id", "order_id"])
    return order_reviews[["order_id", "review_score"]]


def clean_products(products, translation):
    """Keep product_id and the English category ("unknown" if missing)."""
    products = products.merge(translation, on="product_category_name", how="left")
    products["category"] = products["product_category_name_english"].fillna("unknown")
    return products[["product_id", "category"]]


def main():
    """Clean and save every table, then print the report."""
    raw = {
        "orders": pd.read_csv(RAW_DIR + "olist_orders_dataset.csv"),
        "order_items": pd.read_csv(RAW_DIR + "olist_order_items_dataset.csv"),
        "order_reviews": pd.read_csv(RAW_DIR + "olist_order_reviews_dataset.csv"),
        "products": pd.read_csv(RAW_DIR + "olist_products_dataset.csv"),
        "customers": pd.read_csv(RAW_DIR + "olist_customers_dataset.csv"),
        "sellers": pd.read_csv(RAW_DIR + "olist_sellers_dataset.csv"),
    }
    translation = pd.read_csv(RAW_DIR + "product_category_name_translation.csv")

    clean = {
        "orders": clean_orders(raw["orders"]),
        "order_items": clean_order_items(raw["order_items"]),
        "order_reviews": clean_order_reviews(raw["order_reviews"]),
        "products": clean_products(raw["products"], translation),
        "customers": raw["customers"][["customer_id", "customer_state"]],
        "sellers": raw["sellers"][["seller_id", "seller_state"]],
    }

    os.makedirs(PROCESSED_DIR, exist_ok=True)
    report = []
    for name in clean:
        clean[name].to_csv(PROCESSED_DIR + name + ".csv", index=False)
        report.append({
            "table": name,
            "rows_before": len(raw[name]),
            "rows_after": len(clean[name]),
            "missing_before": raw[name].isna().sum().sum(),
            "missing_after": clean[name].isna().sum().sum(),
        })
    print(pd.DataFrame(report))
    print("Cleaned files saved in:", PROCESSED_DIR)


if __name__ == "__main__":
    main()
