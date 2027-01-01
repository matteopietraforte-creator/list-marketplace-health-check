"""
Streamlit dashboard of the Olist marketplace (January 2017 - August 2018).

Reads data/olist.db (built from the CSV files if it is missing). The numbers
follow the filters of the sidebar; the tab Conclusions is about the whole period.
Run it from the project folder with:
    streamlit run app.py
"""

import matplotlib.pyplot as plt
import seaborn as sns
import streamlit as st

from scripts.business_logic import classify_delivery, seller_scorecard
from scripts.database import DB_PATH, build_database, database_is_ready
from scripts.queries import (
    END_DATE,
    late_by_state,
    load_months,
    load_orders,
    load_sales,
    load_states,
    load_tiers,
    open_connection,
)


# Colours: blue = main data, red = a problem, grey = the other bars
BLUE = "steelblue"
LIGHT_BLUE = "skyblue"
LIGHT_RED = "lightcoral"
RED = "firebrick"
GREY = "lightgray"

CLASSES = ["early", "on time", "late", "very late"]
CLASS_LABELS = ["7+ days early", "On time", "1-7 days late", "More than 7 days late"]
CLASS_COLORS = [BLUE, LIGHT_BLUE, LIGHT_RED, RED]
TIERS = ["Gold", "Silver", "Bronze", "New"]

MIN_DELIVERIES = 100  # to compare the states
MIN_REVIEWS = 30      # in each group of orders
NOT_ENOUGH = "Not enough data for these filters: choose more months or more states."


def bar_chart(names, values, colors, title, y_label, value_format, size=(10, 4)):
    """Bar chart with the value above each bar."""
    fig, ax = plt.subplots(figsize=size)
    bars = ax.bar(names, values, color=colors)
    ax.bar_label(bars, fmt=value_format, padding=3)
    ax.set_ylim(0, max(values) * 1.15)
    ax.set_title(title, fontweight="bold")
    ax.set_ylabel(y_label)
    ax.grid(False)
    sns.despine(ax=ax)
    st.pyplot(fig)
    plt.close(fig)  # free the memory


def end_of_period(months, last_month):
    """First day of the month after last_month (the end date is excluded)."""
    position = months.index(last_month)
    if position == len(months) - 1:
        return END_DATE
    return months[position + 1] + "-01"


def show_metrics(sales, delivered):
    """The four numbers at the top of the page."""
    reviewed = delivered.dropna(subset=["review_score"])
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Sales (million BRL)", f"{sales['price'].sum() / 1000000:.2f}")
    col2.metric("Orders", sales["order_id"].nunique())
    col3.metric("Review score (out of 5)", f"{reviewed['review_score'].mean():.2f}")
    col4.metric("Late deliveries", f"{delivered['is_late'].mean() * 100:.1f}%")
    st.caption("Sales = item prices without freight, canceled and unavailable orders. "
               "Review score and late deliveries: delivered orders.")


def tab_deliveries(delivered, by_state, national_late):
    """Tab: review score by delivery class (H1), late deliveries by state (H2) and by month."""
    st.subheader("Are late deliveries linked to lower scores, and where and when are they more frequent?")

    reviewed = delivered.dropna(subset=["review_score"])
    late = reviewed[reviewed["is_late"] == 1]
    not_late = reviewed[reviewed["is_late"] == 0]
    enough_scores = len(late) >= MIN_REVIEWS and len(not_late) >= MIN_REVIEWS
    enough_states = len(by_state) >= 2
    if not enough_scores or not enough_states:
        st.write("Some charts are not shown: choose more months or more states.")
    if enough_scores:
        late_score = late["review_score"].mean()
        not_late_score = not_late["review_score"].mean()
        st.markdown(f"**H1.** Late orders have a mean score of **{late_score:.2f}**, against "
                    f"**{not_late_score:.2f}** for the orders that are not late (early and on time).")
        labels = []
        scores = []
        colors = []
        for i in range(len(CLASSES)):
            class_orders = reviewed[reviewed["delivery_class"] == CLASSES[i]]
            # A mean of very few orders is not reliable, so the class is not shown
            if len(class_orders) >= MIN_REVIEWS:
                labels.append(CLASS_LABELS[i])
                scores.append(class_orders["review_score"].mean())
                colors.append(CLASS_COLORS[i])
        bar_chart(labels, scores, colors, "Mean review score by delivery time", "Review score (1 to 5)", "%.2f")

    if enough_states:
        highest = by_state.iloc[0]
        lowest = by_state.iloc[-1]
        st.markdown(f"**H2.** Among the {len(by_state)} states with at least {MIN_DELIVERIES} deliveries, the late "
                    f"deliveries go from **{lowest['late_percent']:.1f}%** ({lowest['state']}) to "
                    f"**{highest['late_percent']:.1f}%** ({highest['state']}).")
        colors = []
        for late_percent in by_state["late_percent"]:
            if late_percent > national_late:
                colors.append(RED)
            else:
                colors.append(GREY)
        title = f"Late deliveries by customer state (red: above the national average, {national_late:.1f}%)"
        bar_chart(by_state["state"], by_state["late_percent"], colors, title, "Late deliveries (%)", "%.1f", (13, 4))

    by_month = delivered.groupby("month")["is_late"].agg(["count", "mean"])
    # A share of very few deliveries is not reliable, so the month is not shown
    by_month = by_month[by_month["count"] >= MIN_REVIEWS]["mean"] * 100
    # With fewer than two months there is no line to draw
    if len(by_month) < 2:
        return
    worst = by_month.sort_values(ascending=False)
    st.markdown(f"**When.** The month with the highest share of late deliveries is **{worst.index[0]}** "
                f"(**{worst.iloc[0]:.1f}%**).")
    fig, ax = plt.subplots(figsize=(13, 4))
    ax.plot(by_month.index, by_month.values, color=RED, marker="o")
    ax.tick_params(axis="x", rotation=45)
    ax.set_ylim(0, by_month.max() * 1.15)
    ax.set_title("Late deliveries by month of purchase", fontweight="bold")
    ax.set_ylabel("Late deliveries (%)")
    ax.grid(axis="x", visible=False)
    sns.despine(ax=ax)
    st.pyplot(fig)
    plt.close(fig)
    st.caption("Months with fewer than 30 deliveries are not shown.")


def tab_sellers(sales, tiers, table_size):
    """Tab: sellers and sales by tier, and the table of the sellers with the highest sales (H3)."""
    st.subheader("Do the sellers with the highest sales have better scores?")
    if sales["order_id"].nunique() < MIN_DELIVERIES:
        st.write(NOT_ENOUGH)
        return

    scorecard = seller_scorecard(sales)
    scorecard = scorecard.merge(tiers, on="seller_id", how="left")
    seller_shares = []
    sales_shares = []
    for tier in TIERS:
        tier_sellers = scorecard[scorecard["tier"] == tier]
        seller_shares.append(len(tier_sellers) / len(scorecard) * 100)
        sales_shares.append(tier_sellers["revenue"].sum() / scorecard["revenue"].sum() * 100)
    st.markdown(f"Gold sellers are **{seller_shares[0]:.1f}%** of the sellers and make **{sales_shares[0]:.1f}%** "
                f"of the sales; Bronze sellers make **{sales_shares[2]:.1f}%**.")
    col1, col2 = st.columns(2)
    with col1:
        bar_chart(TIERS, seller_shares, BLUE, "Share of the sellers by tier", "Sellers (%)", "%.1f", (6, 4))
    with col2:
        bar_chart(TIERS, sales_shares, BLUE, "Share of the sales by tier", "Sales (%)", "%.1f", (6, 4))
    st.caption("Gold = high score, few late orders and sales above the median; New = fewer than 10 orders. "
               "The tier is computed on the whole period.")

    table = scorecard.sort_values("revenue", ascending=False).head(table_size)
    gold = len(table[table["tier"] == "Gold"])
    bronze = len(table[table["tier"] == "Bronze"])
    st.markdown(f"**H3.** The {len(table)} sellers with the highest sales include **{gold} Gold** and "
                f"**{bronze} Bronze**. This is only a description: H3 is tested in the tab Conclusions.")
    table = table[["seller_id", "tier", "revenue", "orders", "avg_review_score", "late_percent"]]
    table["seller_id"] = table["seller_id"].apply(lambda s: s[:8])  # 8 characters are enough
    table["revenue"] = round(table["revenue"]).astype(int)
    table.columns = ["Seller", "Tier", "Sales (BRL)", "Orders", "Review score", "Late (%)"]
    table.index = range(1, len(table) + 1)
    st.dataframe(table.style.format({"Review score": "{:.2f}", "Late (%)": "{:.1f}"}))
    st.caption("None = no reviewed or no delivered orders in this selection.")


def tab_conclusions():
    """Tab: outcome of the hypotheses on the whole period, recommendations and limitations."""
    st.subheader("What do the data say?")
    st.markdown(
        "Whole period, January 2017 - August 2018. The thresholds are practical limits chosen for this "
        "project, not statistical tests, and the results are relations, not causes.\n\n"
        "- **H1 - Late orders have lower review scores: supported.** 4.29 for orders that are not late "
        "against 2.27 for late orders, 2.02 points (supported from 1 point).\n"
        "- **H2 - The share of late deliveries changes a lot between states: supported.** From 2.8% (AM) "
        "to 21.5% (AL) among the 24 states with at least 100 deliveries, 18.7 points (supported from 10).\n"
        "- **H3 - Sellers with higher sales do not have better scores: supported.** The correlation between "
        "sales and mean score of the 1,258 sellers with at least 10 orders is -0.03 (supported below 0.1).\n\n"
        "**Recommendations.** Reduce the late deliveries first, especially in the states with the highest "
        "shares; promote the sellers by their score and late orders too, not only by their sales.\n\n"
        "**Limitations.** August 2018 is only partly recorded; states with few orders give less reliable "
        "percentages; the data describe the marketplace in 2017-2018."
    )


def main():
    """Sidebar filters, data of the selection and tabs."""
    connection = open_connection(DB_PATH)
    months = load_months(connection)
    st.sidebar.header("Filters")
    first_month = st.sidebar.selectbox("From month", months, index=0)
    last_month = st.sidebar.selectbox("To month", months, index=len(months) - 1)
    states = st.sidebar.multiselect("Customer states", load_states(connection), help="Empty = all the states.")
    table_size = st.sidebar.slider("Sellers in the table", min_value=5, max_value=30, value=10)
    if first_month > last_month:
        connection.close()
        st.write("The first month is after the last month: please change the months.")
        return

    start_date = first_month + "-01"
    end_date = end_of_period(months, last_month)
    orders = load_orders(connection, start_date, end_date)
    sales = load_sales(connection, start_date, end_date)
    by_state = late_by_state(connection, start_date, end_date, MIN_DELIVERIES)
    tiers = load_tiers(connection)
    connection.close()

    # The national average uses all the states, before the filter on the states
    national_late = orders["is_late"].mean() * 100
    if len(states) > 0:
        orders = orders[orders["state"].isin(states)]
        by_state = by_state[by_state["state"].isin(states)]
    sales = sales.merge(orders[["order_id", "state", "review_score", "is_late"]], on="order_id", how="inner")
    delivered = orders.dropna(subset=["is_late"]).copy()
    delivered["delivery_class"] = delivered["delay_days"].apply(classify_delivery)

    if len(delivered) < MIN_DELIVERIES:
        st.write(NOT_ENOUGH)
        return
    show_metrics(sales, delivered)
    deliveries, sellers, conclusions = st.tabs(["Deliveries", "Sellers", "Conclusions"])
    with deliveries:
        tab_deliveries(delivered, by_state, national_late)
    with sellers:
        tab_sellers(sales, tiers, table_size)
    with conclusions:
        tab_conclusions()


st.set_page_config(page_title="Marketplace Health Check", layout="wide")
sns.set_theme(style="whitegrid")
st.title("Marketplace Health Check")
st.markdown("Orders of the Olist marketplace in Brazil, January 2017 - August 2018.")

# First start (for example on the cloud): build the database from the CSV files
if not database_is_ready():
    try:
        build_database(DB_PATH)
    except Exception:
        print("The database was not built in this run.")  # two users at the same first start
if database_is_ready():
    main()
else:
    st.write("The database is not ready: please reload the page in a few seconds.")
