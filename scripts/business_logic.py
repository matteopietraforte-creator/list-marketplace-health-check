"""
Business logic functions.

This is a module: its functions can be imported by other files of the
project (for example the Streamlit app), with
    from business_logic import classify_delivery, seller_tier

It contains small functions with the business rules of the project:
- classify_delivery: puts an order in a delivery class from its delay;
- freight_ratio: weight of the shipping cost on the product price;
- seller_scorecard: main numbers of every seller;
- seller_tier and assign_tiers: New / Gold / Silver / Bronze level of every seller;
- monthly_growth: month-over-month growth of the revenue.

At the bottom of the file (under if __name__ == "__main__":) there is an
example of use of every function. Running the file also saves the seller
scorecard in data/processed/seller_scorecard.csv.

Run it from the project folder with:
    python scripts/business_logic.py
"""

import numpy as np
import pandas as pd


# Folder of the cleaned files (the script is run from the project folder)
PROCESSED_DIR = "data/processed/"

# Analysis period chosen in 02_eda.ipynb (the end date is excluded)
START_DATE = "2017-01-01"
END_DATE = "2018-09-01"

# Thresholds for the seller tiers (see seller_tier for the explanation)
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
    Return the delivery class of an order from its delay in days.

    delay_days = real delivery date - estimated delivery date, so a negative
    number means the order arrived before the estimated date.

    - "early":         7 or more days before the estimated date (<= -7)
    - "on time":       from 6 days before to the estimated day (-6 to 0)
    - "late":          from 1 to 7 days after the estimated date
    - "very late":     more than 7 days after the estimated date
    - "not delivered": the delay is missing (the order has no delivery date)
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
# 2. Freight ratio
# ---------------------------------------------------------------------------

def freight_ratio(price, freight_value):
    """
    Return the shipping cost as a share of the product price.

    For example price 100 and freight_value 20 give 0.2 (the shipping
    costs 20% of the price). If the price is 0 (or a value is missing)
    the ratio cannot be computed, because we cannot divide by zero:
    in this case the function returns None.
    """
    if pd.isna(price) or pd.isna(freight_value):
        return None
    elif price == 0:
        return None
    else:
        return freight_value / price


# ---------------------------------------------------------------------------
# 3. Seller scorecard
# ---------------------------------------------------------------------------

def seller_scorecard(df):
    """
    Compute the main numbers of every seller from a table of order lines.

    The table must have the columns seller_id, order_id, price,
    review_score and is_late (one row for each product sold).

    Returns one row per seller with:
    - revenue:          sum of the prices of the products sold
    - orders:           number of different orders
    - avg_review_score: mean review score of the seller's orders
    - late_percent:     % of the seller's delivered orders that arrived late
    """
    # Revenue: one row per product sold, so we sum all the lines
    revenue = df.groupby("seller_id").agg(revenue=("price", "sum"))

    # The other numbers are about orders, not lines: an order with 3 products
    # of the same seller must count once. So we keep one row for each
    # pair (seller, order) before counting.
    seller_orders = df.drop_duplicates(subset=["seller_id", "order_id"])

    # mean() of is_late (1 = late, 0 = on time) is the share of late orders; orders
    # that were not delivered have an empty is_late and are not counted
    order_numbers = seller_orders.groupby("seller_id").agg(
        orders=("order_id", "count"),
        avg_review_score=("review_score", "mean"),
        late_share=("is_late", "mean"),
    )
    order_numbers["late_percent"] = order_numbers["late_share"] * 100
    order_numbers = order_numbers.drop(columns="late_share")

    # Put the two tables together (both have seller_id as index)
    scorecard = revenue.merge(order_numbers, on="seller_id", how="left")
    scorecard = scorecard.reset_index()
    return scorecard


# ---------------------------------------------------------------------------
# 4. Seller tier
# ---------------------------------------------------------------------------

def seller_tier(revenue, avg_score, late_rate, orders, revenue_median):
    """
    Return the tier of a seller: "New", "Gold", "Silver" or "Bronze".

    late_rate is the percentage of late orders (from 0 to 100).
    orders is the number of orders of the seller.
    revenue_median is the median revenue of the sellers with at least
    10 orders (the sellers that can be evaluated).

    Rules and thresholds (checked in this order):
    - New: fewer than 10 orders. With so few orders the mean score and the
      late rate depend on one or two orders (one order with 5 stars gives a
      perfect score), so they are not a reliable evaluation. These sellers
      get their own tier instead of "Bronze", because Bronze means "poor"
      and we have no evidence that they are poor. This check comes first,
      so a small seller never becomes Gold, Silver or Bronze.
    - Gold: revenue above the median of the rated sellers (at least 10
      orders), mean score >= 4.5 and
      late orders <= 5%. The seller is in the bigger half by sales, and is
      clearly better than the platform average (mean score about 4.1,
      about 7% of late orders in 02_eda.ipynb).
    - Silver: mean score >= 4.0 and late orders <= 10%, with any revenue.
      The seller is close to the platform average or better.
    - Bronze: all the other sellers, below the platform average on score
      or on delays.

    If the score or the late rate is missing (no reviews, or no delivered
    orders) we cannot say that the seller is good, so the seller is Bronze.
    """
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
# 5. Tiers for all the sellers
# ---------------------------------------------------------------------------

def assign_tiers(scorecard):
    """
    Add a "tier" column to the scorecard, using seller_tier on every seller.

    An explicit for loop goes through the sellers one by one and the result
    of each seller is added to a list; at the end the list becomes a column.
    """
    scorecard = scorecard.copy()

    # The median is computed once, before the loop, only on the sellers
    # with at least MIN_ORDERS orders. "New" sellers are excluded: they are
    # many and very small, so they would pull the median down and almost
    # every rated seller would be "above the median".
    rated_sellers = scorecard[scorecard["orders"] >= MIN_ORDERS]
    revenue_median = np.median(rated_sellers["revenue"])

    # .values gives the column as a NumPy array, so values[i] is the
    # value of the seller in position i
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
# 6. Monthly growth
# ---------------------------------------------------------------------------

def monthly_growth(monthly_revenue):
    """
    Return the month-over-month growth of the revenue, in percent.

    monthly_revenue is a pandas Series with one value per month, in order.
    growth = (this month - previous month) / previous month * 100

    Returns a list with one value per month. The first month has no
    previous month, so its growth is None. If the previous month is 0 we
    cannot divide, so the growth is None.
    """
    values = monthly_revenue.values

    growth = [None]  # first month
    for i in range(1, len(values)):
        previous = values[i - 1]
        current = values[i]
        if previous == 0:
            growth.append(None)
        else:
            growth.append((current - previous) / previous * 100)

    return growth


# ---------------------------------------------------------------------------
# Data used by the examples
# ---------------------------------------------------------------------------

def load_sales_lines():
    """
    Build the table of order lines used for the seller scorecard.

    Same choices as in 02_eda.ipynb: orders purchased in the analysis period,
    without canceled and unavailable orders, and one review score per order
    (the mean of its reviews, because some orders have more than one).
    """
    orders = pd.read_csv(PROCESSED_DIR + "orders.csv")
    order_items = pd.read_csv(PROCESSED_DIR + "order_items.csv")
    order_reviews = pd.read_csv(PROCESSED_DIR + "order_reviews.csv")

    orders["order_purchase_timestamp"] = pd.to_datetime(orders["order_purchase_timestamp"])

    reviews_per_order = order_reviews.groupby("order_id")["review_score"].mean().reset_index()

    lines = order_items.merge(orders, on="order_id", how="left")
    lines = lines.merge(reviews_per_order, on="order_id", how="left")

    in_period = (lines["order_purchase_timestamp"] >= START_DATE) & (lines["order_purchase_timestamp"] < END_DATE)
    sold = (lines["order_status"] != "canceled") & (lines["order_status"] != "unavailable")
    lines = lines[in_period & sold]

    return lines


# ---------------------------------------------------------------------------
# Examples of use
# ---------------------------------------------------------------------------

if __name__ == "__main__":

    print("1. classify_delivery")
    print("--------------------")
    for example in [-10, -7, -3, 0, 1, 7, 12, None]:
        print("delay_days =", example, "->", classify_delivery(example))

    print()
    print("2. freight_ratio")
    print("----------------")
    examples = [(100, 20), (50, 50), (0, 15)]
    for price, freight_value in examples:
        print("price =", price, "freight =", freight_value, "->", freight_ratio(price, freight_value))

    # Load the order lines (used by the next examples)
    lines = load_sales_lines()

    print()
    print("1b. classify_delivery on all the orders of the analysis period")
    print("-------------------------------------------------------------")
    one_row_per_order = lines.drop_duplicates(subset="order_id")
    delivery_classes = []
    for delay in one_row_per_order["delay_days"]:
        delivery_classes.append(classify_delivery(delay))
    classes_table = pd.DataFrame({"delivery_class": delivery_classes})
    print(classes_table["delivery_class"].value_counts())

    print()
    print("3. seller_scorecard")
    print("-------------------")
    scorecard = seller_scorecard(lines)
    print("Sellers:", len(scorecard))
    print(scorecard.head())

    print()
    print("4. seller_tier")
    print("--------------")
    # In these examples the median revenue of the rated sellers is 3890 BRL
    print("revenue 5000, score 4.8, late 2%,  50 orders ->", seller_tier(5000, 4.8, 2, 50, 3890))
    print("revenue 500,  score 4.8, late 2%,  50 orders ->", seller_tier(500, 4.8, 2, 50, 3890))
    print("revenue 5000, score 3.5, late 20%, 50 orders ->", seller_tier(5000, 3.5, 20, 50, 3890))
    print("revenue 120,  score 5.0, late 0%,   1 order  ->", seller_tier(120, 5.0, 0, 1, 3890))
    print("no reviews,                        50 orders ->", seller_tier(5000, None, 0, 50, 3890))

    print()
    print("5. assign_tiers")
    print("---------------")
    scorecard = assign_tiers(scorecard)
    rated_sellers = scorecard[scorecard["orders"] >= MIN_ORDERS]
    print("Median revenue of the sellers with at least", MIN_ORDERS, "orders (BRL):", round(np.median(rated_sellers["revenue"]), 2))
    print(scorecard["tier"].value_counts())
    print()
    print("Values by tier:")
    tier_summary = scorecard.groupby("tier").agg(
        sellers=("seller_id", "count"),
        mean_revenue=("revenue", "mean"),
        median_revenue=("revenue", "median"),
        mean_orders=("orders", "mean"),
        mean_score=("avg_review_score", "mean"),
        mean_late_percent=("late_percent", "mean"),
    )
    print(tier_summary)

    print()
    print("Tiers of the 50 sellers with the highest revenue:")
    top50 = scorecard.sort_values("revenue", ascending=False).head(50)
    print(top50["tier"].value_counts())

    scorecard.to_csv(PROCESSED_DIR + "seller_scorecard.csv", index=False)
    print()
    print("Scorecard saved in:", PROCESSED_DIR + "seller_scorecard.csv")

    print()
    print("6. monthly_growth")
    print("-----------------")
    # The first 7 characters of a date are the year and the month, for example "2017-11"
    lines["purchase_month"] = lines["order_purchase_timestamp"].apply(lambda d: str(d)[:7])
    monthly_revenue = lines.groupby("purchase_month")["price"].sum()
    monthly_table = pd.DataFrame({"revenue": monthly_revenue})
    monthly_table["growth_percent"] = monthly_growth(monthly_revenue)
    print(monthly_table)
