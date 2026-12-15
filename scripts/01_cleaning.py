"""
Step 2 - Data cleaning.

This script reads the 9 raw Olist CSV files from data/raw/, cleans each
table and saves the cleaned tables as CSV files in data/processed/.
At the end it prints a cleaning report with the number of rows and the
number of missing values before and after cleaning, for every table.

Run it from the project folder with:
    python scripts/01_cleaning.py
"""

import numpy as np
import pandas as pd


# Folders used by the script (the script is run from the project folder)
RAW_DIR = "data/raw/"
PROCESSED_DIR = "data/processed/"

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
    return pd.read_csv(RAW_DIR + file_name)


def save_csv(df, file_name):
    """Save a DataFrame as a CSV file in the processed data folder."""
    df.to_csv(PROCESSED_DIR + file_name, index=False)


def clean_city_names(city_column):
    """
    Clean a column of city names.

    1. The names are converted to lowercase, spaces at the start and at the
       end are removed, and two or more spaces in a row become one space.
    2. Some sellers wrote the state after the city, for example
       "sao paulo - sp", "sao paulo/sp" or "sao paulo, sp". We keep only
       the part before the separator, so all of them become "sao paulo".
    3. Values that are not cities (an e-mail address, or only digits)
       become "unknown".
    """
    # Step 1: lowercase and extra spaces
    city_column = city_column.str.lower()
    city_column = city_column.str.strip()
    city_column = city_column.str.replace(r"\s+", " ", regex=True)

    # Step 2: remove the state written after the city.
    # split() cuts the text into a list of pieces at the separator,
    # and .str[0] keeps only the first piece (the city).
    # We do not split on "-" without spaces, because many real city names
    # contain it (for example "ji-parana" or "mogi-mirim").
    separators = ["/", "\\", ",", " - "]
    for separator in separators:
        city_column = city_column.str.split(separator, regex=False).str[0]
    city_column = city_column.str.strip()

    # Step 3: values that are not city names become "unknown".
    # We check for "only digits" and not for "any digit", because there is
    # a real place with a number in its name ("quilometro 14 do mutum").
    is_email = city_column.str.contains("@", regex=False)
    is_only_digits = city_column.str.isdigit()
    city_column.loc[is_email | is_only_digits] = "unknown"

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
    - is_late: 1 if the order arrived after the estimated date, 0 if not.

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
    # The columns are decimal numbers (float), because a column of whole
    # numbers cannot contain missing values: in the CSV we get 8.0, not 8.
    delivery_time = orders["order_delivered_customer_date"] - orders["order_purchase_timestamp"]
    orders["delivery_days"] = delivery_time.dt.days

    delay_time = orders["order_delivered_customer_date"] - orders["order_estimated_delivery_date"]
    orders["delay_days"] = delay_time.dt.days

    # is_late is 1 (late) or 0 (on time). np.where(condition, a, b) gives a
    # where the condition is true and b where it is false.
    # A missing delay gives False in the comparison, so after np.where we
    # set is_late back to empty for the orders without a delivery date.
    orders["is_late"] = np.where(orders["delay_days"] > 0, 1.0, 0.0)
    orders.loc[orders["delay_days"].isna(), "is_late"] = None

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
    - The same review_id can appear in more than one row: this is not an
      error, because one review can refer to more than one order (for
      example when a customer made several orders at the same time and
      wrote one review). So we keep these rows, and each order keeps its
      review. We remove only the rows where the pair (review_id, order_id)
      is repeated, because those are real duplicates.
    - Missing comment titles and messages are normal (the customer did not
      write a comment), so they are left empty.
    """
    order_reviews = order_reviews.copy()

    order_reviews["review_creation_date"] = pd.to_datetime(order_reviews["review_creation_date"])
    order_reviews["review_answer_timestamp"] = pd.to_datetime(order_reviews["review_answer_timestamp"])

    # Number of rows minus number of different review_id = rows that
    # repeat a review_id already seen
    repeated_ids = len(order_reviews) - order_reviews["review_id"].nunique()
    print("order_reviews: rows with a repeated review_id (kept):", repeated_ids)

    rows_before = len(order_reviews)
    order_reviews = order_reviews.drop_duplicates(subset=["review_id", "order_id"], keep="first")
    print("order_reviews: duplicated (review_id, order_id) rows removed:", rows_before - len(order_reviews))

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
        # (dropna first, because np.median of a column with missing values
        # would be missing too)
        overall_median = np.median(products[column].dropna())
        products[column] = products[column].fillna(overall_median)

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
    rows_before = len(geolocation)
    geolocation = geolocation[inside_brazil]
    print("geolocation: rows outside Brazil removed:", rows_before - len(geolocation))

    geolocation = geolocation.groupby("geolocation_zip_code_prefix").agg(
        geolocation_lat=("geolocation_lat", "mean"),
        geolocation_lng=("geolocation_lng", "mean"),
    )
    geolocation = geolocation.reset_index()

    return geolocation


# ---------------------------------------------------------------------------
# Sanity checks on the cleaned tables
# ---------------------------------------------------------------------------

def sanity_checks(orders, order_items, order_reviews, products, sellers):
    """
    Print some checks on the cleaned tables and return the orders table.

    1. Order status and delivery date must agree.
    2. delivery_days cannot be negative: the fix is applied to the orders.
    3. The keys used to join the tables (order_id, product_id, seller_id)
       must exist in the main tables, otherwise a JOIN in SQL loses rows.
    4. How many orders have no review.
    """
    orders = orders.copy()

    print()
    print("Sanity checks")
    print("-------------")

    # Check 1: status and delivery date (the ~ symbol means "not")
    is_delivered = orders["order_status"] == "delivered"
    missing_date = orders["order_delivered_customer_date"].isna()
    print("Orders 'delivered' without a delivery date:", (is_delivered & missing_date).sum())
    print("Orders with a delivery date but status not 'delivered':", (~is_delivered & ~missing_date).sum())

    # Check 2: delivery before purchase.
    # A delivery cannot happen before the purchase, so a negative value
    # means that one of the two dates is wrong. We do not know which one,
    # so we set the value to missing instead of keeping a wrong number.
    # (A missing delivery_days gives False in the comparison.)
    negative_delivery = orders["delivery_days"] < 0
    print("Orders with negative delivery_days (set to missing):", negative_delivery.sum())
    orders.loc[negative_delivery, "delivery_days"] = None

    # Check 3: keys for the future JOINs in SQL.
    # isin() is True when the value exists in the other table;
    # the ~ symbol means "not", so we count the values that do NOT exist.
    missing_orders = ~order_items["order_id"].isin(orders["order_id"])
    missing_products = ~order_items["product_id"].isin(products["product_id"])
    missing_sellers = ~order_items["seller_id"].isin(sellers["seller_id"])
    print("order_items rows with an order_id not in orders:", missing_orders.sum())
    print("order_items rows with a product_id not in products:", missing_products.sum())
    print("order_items rows with a seller_id not in sellers:", missing_sellers.sum())

    # Check 4: orders without a review
    has_review = orders["order_id"].isin(order_reviews["order_id"])
    print("Orders without a review:", (~has_review).sum(), "out of", len(orders))

    return orders


# ---------------------------------------------------------------------------
# Main program
# ---------------------------------------------------------------------------

def main():
    """Load, clean and save all the tables, then print the cleaning report."""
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

    # Check the cleaned tables (this can also fix some values in orders)
    orders_clean = sanity_checks(
        orders_clean,
        order_items_clean,
        order_reviews_clean,
        products_clean,
        sellers_clean,
    )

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
    print(report)
    print()
    print("Cleaned files saved in:", PROCESSED_DIR)


if __name__ == "__main__":
    main()
