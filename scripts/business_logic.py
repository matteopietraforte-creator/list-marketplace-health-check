"""
Business rules: delivery classes, seller scorecard and seller tiers.

Running the file saves data/processed/seller_scorecard.csv and prints the
number of sellers in each tier. Run it from the project folder with:
    python scripts/business_logic.py
"""

import numpy as np
import pandas as pd


PROCESSED_DIR = "data/processed/"

# Analysis period (end date excluded): the same as in queries.py
START_DATE = "2017-01-01"
END_DATE = "2018-09-01"

# Thresholds of the seller tiers
MIN_ORDERS = 10
GOLD_MIN_SCORE = 4.5
GOLD_MAX_LATE_PERCENT = 5
SILVER_MIN_SCORE = 4.0
SILVER_MAX_LATE_PERCENT = 10


def classify_delivery(delay_days):
    """Delivery class from delay_days (real minus estimated date): early, on time, late, very late."""
    # The missing check comes first: a missing value cannot be compared
    if pd.isna(delay_days):
        return "not delivered"
    elif delay_days <= -7:
        return "early"
    elif delay_days <= 0:
        return "on time"
    elif delay_days <= 7:
        return "late"
    else:
        return "very late"


def seller_scorecard(lines):
    """Revenue, orders, mean score and % of late orders of every seller, from order lines."""
    revenue = lines.groupby("seller_id").agg(revenue=("price", "sum"))

    # An order with 3 products of the same seller must count once: one row per (seller, order)
    seller_orders = lines.drop_duplicates(subset=["seller_id", "order_id"])
    # mean() of is_late (1 or 0) is the share of late orders; it skips the orders not delivered
    order_numbers = seller_orders.groupby("seller_id").agg(
        orders=("order_id", "count"),
        avg_review_score=("review_score", "mean"),
        late_share=("is_late", "mean"),
    )
    order_numbers["late_percent"] = order_numbers["late_share"] * 100
    order_numbers = order_numbers.drop(columns="late_share")

    scorecard = revenue.merge(order_numbers, on="seller_id", how="left")
    return scorecard.reset_index()


def seller_tier(revenue, avg_score, late_percent, orders, revenue_median):
    """Tier of one seller: New, Gold, Silver or Bronze."""
    # The order of the checks matters: New comes first, so a seller with fewer
    # than 10 orders (numbers not reliable) is never Gold, Silver or Bronze;
    # without a score or a delivered order we cannot say that the seller is good
    if orders < MIN_ORDERS:
        return "New"
    elif pd.isna(avg_score) or pd.isna(late_percent):
        return "Bronze"
    elif revenue > revenue_median and avg_score >= GOLD_MIN_SCORE and late_percent <= GOLD_MAX_LATE_PERCENT:
        return "Gold"
    elif avg_score >= SILVER_MIN_SCORE and late_percent <= SILVER_MAX_LATE_PERCENT:
        return "Silver"
    else:
        return "Bronze"


def assign_tiers(scorecard):
    """Add the column "tier" to the scorecard, one seller at a time."""
    scorecard = scorecard.copy()
    # Median of the rated sellers only: the many small "New" sellers would pull it down
    rated = scorecard[scorecard["orders"] >= MIN_ORDERS]
    revenue_median = np.median(rated["revenue"])

    tiers = []
    for i in range(len(scorecard)):
        row = scorecard.iloc[i]
        tier = seller_tier(row["revenue"], row["avg_review_score"], row["late_percent"], row["orders"], revenue_median)
        tiers.append(tier)
    scorecard["tier"] = tiers
    return scorecard


def load_period_data(folder=PROCESSED_DIR):
    """Orders of the analysis period (with state and score) and their sales lines."""
    orders = pd.read_csv(folder + "orders.csv")
    customers = pd.read_csv(folder + "customers.csv")
    order_items = pd.read_csv(folder + "order_items.csv")
    order_reviews = pd.read_csv(folder + "order_reviews.csv")
    products = pd.read_csv(folder + "products.csv")

    orders["order_purchase_timestamp"] = pd.to_datetime(orders["order_purchase_timestamp"])
    purchase = orders["order_purchase_timestamp"]
    orders = orders[(purchase >= START_DATE) & (purchase < END_DATE)]
    orders = orders.merge(customers, on="customer_id", how="left")

    # One score per order: the mean of its reviews (some orders have more than one)
    scores = order_reviews.groupby("order_id")["review_score"].mean().reset_index()
    orders = orders.merge(scores, on="order_id", how="left")

    lines = order_items.merge(orders, on="order_id", how="inner")
    lines = lines.merge(products, on="product_id", how="left")
    # Sales: without canceled and unavailable orders
    sold = (lines["order_status"] != "canceled") & (lines["order_status"] != "unavailable")
    return orders, lines[sold]


if __name__ == "__main__":
    orders, sales = load_period_data()
    scorecard = assign_tiers(seller_scorecard(sales))
    scorecard.to_csv(PROCESSED_DIR + "seller_scorecard.csv", index=False)
    print(scorecard["tier"].value_counts())
    print("Scorecard saved in:", PROCESSED_DIR + "seller_scorecard.csv")
