"""
Business rules of the project: delivery classes, seller scorecard and seller tiers.

The functions are imported by the app. Running the file saves
data/processed/seller_scorecard.csv and prints the number of sellers by tier.

Run it from the project folder with:
    python scripts/business_logic.py
"""

import numpy as np
import pandas as pd


PROCESSED_DIR = "data/processed/"

# Analysis period chosen in 02_eda.ipynb (the end date is excluded)
START_DATE = "2017-01-01"
END_DATE = "2018-09-01"

# Thresholds of the seller tiers (see seller_tier)
MIN_ORDERS = 10
GOLD_MIN_SCORE = 4.5
GOLD_MAX_LATE_PERCENT = 5
SILVER_MIN_SCORE = 4.0
SILVER_MAX_LATE_PERCENT = 10


# ---------------------------------------------------------------------------
# 1. Delivery class
# ---------------------------------------------------------------------------

def classify_delivery(delay_days):
    """
    Delivery class from delay_days (real - estimated date, negative = early):
    early (<= -7), on time (-6 to 0), late (1 to 7), very late (> 7), not delivered (missing).
    """
    # The missing check must come first: a missing value cannot be compared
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


# ---------------------------------------------------------------------------
# 2. Seller scorecard
# ---------------------------------------------------------------------------

def seller_scorecard(df):
    """
    Revenue, orders, mean score and % of late orders of every seller,
    from order lines (seller_id, order_id, price, review_score, is_late).
    """
    revenue = df.groupby("seller_id").agg(revenue=("price", "sum"))

    # The other numbers are about orders: an order with 3 products of the same
    # seller must count once, so we keep one row per pair (seller, order)
    seller_orders = df.drop_duplicates(subset=["seller_id", "order_id"])

    # mean() of is_late (1/0) is the share of late orders; mean() skips the
    # empty is_late of the orders that were not delivered
    order_numbers = seller_orders.groupby("seller_id").agg(
        orders=("order_id", "count"),
        avg_review_score=("review_score", "mean"),
        late_share=("is_late", "mean"),
    )
    order_numbers["late_percent"] = order_numbers["late_share"] * 100
    order_numbers = order_numbers.drop(columns="late_share")

    scorecard = revenue.merge(order_numbers, on="seller_id", how="left")
    scorecard = scorecard.reset_index()
    return scorecard


# ---------------------------------------------------------------------------
# 3. Seller tier
# ---------------------------------------------------------------------------

def seller_tier(revenue, avg_score, late_rate, orders, revenue_median):
    """
    Tier of a seller: New, Gold, Silver or Bronze (late_rate in %, 0-100).
    revenue_median is the median revenue of the sellers with at least 10 orders.
    """
    # The order of the checks matters:
    # 1. New first: with fewer than 10 orders the numbers are not reliable,
    #    so a small seller never becomes Gold, Silver or Bronze;
    # 2. no score or no delivered orders: we cannot say it is good -> Bronze;
    # 3. Gold: bigger half by sales and clearly better than the average
    #    (about 4.1 and 7% late); 4. Silver: close to the average or better.
    if orders < MIN_ORDERS:
        return "New"
    elif pd.isna(avg_score) or pd.isna(late_rate):
        return "Bronze"
    elif revenue > revenue_median and avg_score >= GOLD_MIN_SCORE and late_rate <= GOLD_MAX_LATE_PERCENT:
        return "Gold"
    elif avg_score >= SILVER_MIN_SCORE and late_rate <= SILVER_MAX_LATE_PERCENT:
        return "Silver"
    else:
        return "Bronze"


# ---------------------------------------------------------------------------
# 4. Tiers for all the sellers
# ---------------------------------------------------------------------------

def assign_tiers(scorecard):
    """Add a "tier" column, with seller_tier on every seller (for loop)."""
    scorecard = scorecard.copy()

    # Median only of the rated sellers: the many small "New" sellers would pull it down
    rated_sellers = scorecard[scorecard["orders"] >= MIN_ORDERS]
    revenue_median = np.median(rated_sellers["revenue"])

    revenues = scorecard["revenue"].values
    scores = scorecard["avg_review_score"].values
    late_rates = scorecard["late_percent"].values
    orders = scorecard["orders"].values

    tiers = []
    for i in range(len(scorecard)):
        tier = seller_tier(revenues[i], scores[i], late_rates[i], orders[i], revenue_median)
        tiers.append(tier)

    scorecard["tier"] = tiers
    return scorecard


# ---------------------------------------------------------------------------
# Data of the scorecard
# ---------------------------------------------------------------------------

def load_sales_lines():
    """Order lines of the sales in the analysis period, with the order data and its score."""
    orders = pd.read_csv(PROCESSED_DIR + "orders.csv")
    order_items = pd.read_csv(PROCESSED_DIR + "order_items.csv")
    order_reviews = pd.read_csv(PROCESSED_DIR + "order_reviews.csv")

    orders["order_purchase_timestamp"] = pd.to_datetime(orders["order_purchase_timestamp"])

    # One score per order: the mean of its reviews (some orders have more than one)
    reviews_per_order = order_reviews.groupby("order_id")["review_score"].mean().reset_index()

    lines = order_items.merge(orders, on="order_id", how="left")
    lines = lines.merge(reviews_per_order, on="order_id", how="left")

    in_period = (lines["order_purchase_timestamp"] >= START_DATE) & (lines["order_purchase_timestamp"] < END_DATE)
    sold = (lines["order_status"] != "canceled") & (lines["order_status"] != "unavailable")
    lines = lines[in_period & sold]

    return lines


# ---------------------------------------------------------------------------
# Main program: seller scorecard with the tiers
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    scorecard = assign_tiers(seller_scorecard(load_sales_lines()))

    print("Sellers by tier:")
    print(scorecard["tier"].value_counts())

    scorecard.to_csv(PROCESSED_DIR + "seller_scorecard.csv", index=False)
    print()
    print("Scorecard saved in:", PROCESSED_DIR + "seller_scorecard.csv")
