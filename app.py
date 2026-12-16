"""
Step 7 - Streamlit dashboard.

The app reads the data from the SQLite database (data/olist.db) and shows
metrics, charts and tables that change with the filters of the sidebar.
If the database does not exist yet, the app builds it from the CSV files.

Run it from the project folder with:
    streamlit run app.py
"""

import matplotlib.pyplot as plt
import seaborn as sns
import streamlit as st

from scripts.business_logic import classify_delivery, seller_scorecard
from scripts.sql_queries import (
    END_DATE,
    load_categories,
    load_selection,
    load_sellers,
    load_states,
    open_connection,
    run_query,
)
from scripts.sql_setup import DB_PATH, build_database


# Months of the analysis period (January 2017 - August 2018)
MONTHS = [
    "2017-01", "2017-02", "2017-03", "2017-04", "2017-05", "2017-06",
    "2017-07", "2017-08", "2017-09", "2017-10", "2017-11", "2017-12",
    "2018-01", "2018-02", "2018-03", "2018-04", "2018-05", "2018-06",
    "2018-07", "2018-08",
]

# Logical order of the tiers, from the best to the sellers not rated yet
TIERS = ["Gold", "Silver", "Bronze", "New"]

# Colours of the charts: blue = main data or chosen category,
# red = problem, grey = the other bars (comparison)
BLUE = "steelblue"
RED = "firebrick"
GREY = "lightgray"

# Minimum number of orders to write a number in the key findings
MIN_ORDERS = 100   # to compare states or categories
MIN_REVIEWS = 30   # for each delivery class

NO_DATA = "No data for these filters."


# ------------------------------------------------------------
# Database
# ------------------------------------------------------------

def database_is_ready():
    """Return True if the database exists and has data."""
    connection = open_connection(DB_PATH)
    try:
        result = run_query(connection, "SELECT COUNT(*) FROM seller_scorecard", [], ["sellers"])
        ready = result["sellers"].sum() > 0
    except Exception:
        # The query fails if the table does not exist
        ready = False
    connection.close()
    return ready


# ------------------------------------------------------------
# Helper functions
# ------------------------------------------------------------

def filter_states(df, states):
    """Keep only the rows of the chosen states (empty list = all the states)."""
    if len(states) == 0:
        return df
    return df[df["state"].isin(states)]


def format_sales(value):
    """Write a sales value in millions, thousands or BRL, for example "13.45 million BRL"."""
    if value >= 1000000:
        return f"{round(value / 1000000, 2)} million BRL"
    elif value >= 1000:
        return f"{round(value / 1000, 1)} thousand BRL"
    else:
        return f"{round(value, 2)} BRL"


# ------------------------------------------------------------
# Key findings: sentences that change with the filters
# ------------------------------------------------------------

def finding_score(orders):
    """Compare the mean review score of early and very late orders."""
    reviewed = orders.dropna(subset=["is_late", "review_score"]).copy()
    reviewed["delivery_class"] = reviewed["delay_days"].apply(classify_delivery)
    early = reviewed[reviewed["delivery_class"] == "early"]
    very_late = reviewed[reviewed["delivery_class"] == "very late"]

    if len(early) < MIN_REVIEWS or len(very_late) < MIN_REVIEWS:
        return (
            "Not enough reviews to compare early and very late orders "
            f"(at least {MIN_REVIEWS} for each class are needed)."
        )

    early_score = round(early["review_score"].mean(), 2)
    very_late_score = round(very_late["review_score"].mean(), 2)
    if very_late_score < early_score:
        return (
            "Very late orders have a lower review score than early orders: "
            f"**{very_late_score}** vs **{early_score}**."
        )
    else:
        return (
            "Very late orders do not have a lower review score than early orders: "
            f"**{very_late_score}** vs **{early_score}**."
        )


def finding_late_state(orders, national_late):
    """State with the most late deliveries, among the states with enough orders."""
    delivered = orders.dropna(subset=["is_late"])
    late_by_state = delivered.groupby("state").agg(
        delivered_orders=("order_id", "count"),
        late_share=("is_late", "mean"),
    )
    late_by_state = late_by_state[late_by_state["delivered_orders"] >= MIN_ORDERS]

    if len(late_by_state) == 0:
        return f"No state has at least {MIN_ORDERS} delivered orders in this selection."

    # The first row is the state with the highest share of late orders
    late_by_state = late_by_state.sort_values("late_share", ascending=False).reset_index()
    state = late_by_state["state"].values[0]
    late_percent = round(late_by_state["late_share"].values[0] * 100, 1)
    comparison = f"(national average: {round(national_late, 1)}%)"

    if len(late_by_state) == 1:
        return f"**{state}**: **{late_percent}%** of the deliveries are late {comparison}."
    else:
        return (
            f"Among the states with at least {MIN_ORDERS} delivered orders, **{state}** has the most "
            f"late deliveries: **{late_percent}%** {comparison}."
        )


def finding_category(sales_all_categories, category):
    """Share of sales of the chosen category, or of the first one."""
    if sales_all_categories["order_id"].nunique() < MIN_ORDERS:
        return f"Not enough orders to compare the categories (at least {MIN_ORDERS} are needed)."

    total = sales_all_categories["price"].sum()

    if category is not None:
        category_lines = sales_all_categories[sales_all_categories["category"] == category]
        share = round(category_lines["price"].sum() / total * 100, 1)
        return f"**{category}** makes **{share}%** of the sales of all the categories."

    category_sales = sales_all_categories.groupby("category")["price"].sum()
    category_sales = category_sales.sort_values(ascending=False)
    share = round(category_sales.values[0] / total * 100, 1)
    return f"**{category_sales.index[0]}** is the category with the highest sales: **{share}%** of the total."


# ------------------------------------------------------------
# Charts
# ------------------------------------------------------------

def show_bar_chart(names, values, colors, title, x_label, y_label, rotation=0):
    """Draw a bar chart and show it in the app (colors: one colour, or a list with one for each bar)."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar(names, values, color=colors)
    ax.set_title(title)
    ax.set_xlabel(x_label)
    ax.set_ylabel(y_label)
    ax.tick_params(axis="x", rotation=rotation)
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)  # close the figure to free memory


def show_monthly_sales(sales):
    """Line chart of the sales value by month."""
    month_sales = sales.groupby("month")["price"].sum()

    # With only one month there is no line to draw
    if len(month_sales) == 1:
        st.write("Choose at least two months to see the monthly chart.")
        return

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(month_sales.index, month_sales.values / 1000, color=BLUE)
    ax.set_title("Sales value by month")
    ax.set_xlabel("Month of purchase")
    ax.set_ylabel("Sales value (thousand BRL)")
    ax.tick_params(axis="x", rotation=90)
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)  # close the figure to free memory


def show_top_categories(sales_all_categories, category, top_n):
    """Bar chart of the top categories: the chosen one (or the first) is blue."""
    category_sales = sales_all_categories.groupby("category")["price"].sum()
    category_sales = category_sales.sort_values(ascending=False).head(top_n)

    highlighted = category
    if category is None:
        highlighted = category_sales.index[0]

    colors = []
    for name in category_sales.index:
        if name == highlighted:
            colors.append(BLUE)
        else:
            colors.append(GREY)

    show_bar_chart(
        category_sales.index,
        category_sales.values / 1000,
        colors,
        "Top categories by sales value",
        "Product category",
        "Sales value (thousand BRL)",
        rotation=90,
    )

    if category is None:
        st.markdown("Blue: the category with the highest sales.")
    elif category in list(category_sales.index):
        st.markdown("Blue: the chosen category. The other categories are shown for comparison.")
    else:
        st.markdown(f"**{category}** is not in the top {top_n}, so no bar is blue.")


def show_late_by_state(delivered, national_late):
    """Bar chart of the late deliveries: the states above the national average are red."""
    # is_late is 1 or 0, so its mean is the share of late orders
    late_by_state = delivered.groupby("state")["is_late"].mean() * 100
    late_by_state = late_by_state.sort_values(ascending=False)

    colors = []
    for late_percent in late_by_state.values:
        if late_percent > national_late:
            colors.append(RED)
        else:
            colors.append(GREY)

    show_bar_chart(
        late_by_state.index,
        late_by_state.values,
        colors,
        f"Late deliveries by state (national average: {round(national_late, 1)}%)",
        "Customer state",
        "Late deliveries (% of delivered orders)",
        rotation=90,
    )


def show_score_by_delivery(reviewed):
    """Boxplot of the review score for each delivery class."""
    reviewed = reviewed.copy()
    reviewed["delivery_class"] = reviewed["delay_days"].apply(classify_delivery)

    # Sorted by delay, so the boxes go from "early" to "very late"
    reviewed = reviewed.sort_values("delay_days")

    fig, ax = plt.subplots(figsize=(8, 5))
    sns.boxplot(data=reviewed, x="delivery_class", y="review_score", color="skyblue", ax=ax)
    ax.set_title("Review score by delivery class")
    ax.set_xlabel("Delivery class")
    ax.set_ylabel("Review score (1 to 5)")
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)  # close the figure to free memory


# ------------------------------------------------------------
# Tabs
# ------------------------------------------------------------

def panel_overview(orders, sales, sales_all_categories, category, national_late):
    """Tab: key findings, main numbers and monthly sales."""
    st.subheader("Key findings")
    st.markdown("- " + finding_score(orders))
    st.markdown("- " + finding_late_state(orders, national_late))
    st.markdown("- " + finding_category(sales_all_categories, category))

    delivered = orders.dropna(subset=["is_late"])
    reviewed = orders.dropna(subset=["review_score"])

    # A mean cannot be computed without orders
    score_text = "n/a"
    if len(reviewed) > 0:
        score_text = f"{round(reviewed['review_score'].mean(), 2)} / 5"

    late_text = "n/a"
    if len(delivered) > 0:
        late_text = f"{round(delivered['is_late'].mean() * 100, 1)}%"

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Main numbers")
        st.metric("Sales value (BRL, freight excluded)", format_sales(sales["price"].sum()))
        st.metric("Orders (canceled and unavailable excluded)", sales["order_id"].nunique())
        st.metric("Average review score (reviewed orders)", score_text)
        st.metric("Late deliveries (% of delivered orders)", late_text)

    with col2:
        st.subheader("Trend")
        if len(sales) == 0:
            st.write(NO_DATA)
        else:
            show_monthly_sales(sales)
            if "2018-08" in list(sales["month"]):
                st.markdown("The last days of August 2018 are only partly recorded in the data.")

    st.markdown(
        "The review score includes also the orders that were not delivered, so it differs from the tab "
        "*Delivery & satisfaction*. The sales value is the value sold by the sellers, not Olist's own revenue."
    )


def panel_sales(sales, sales_all_categories, category):
    """Tab: sales by category and by state."""
    st.subheader("Sales")
    st.markdown("Sum of the product prices, without freight and without canceled and unavailable orders.")

    col1, col2 = st.columns(2)

    with col1:
        top_n = st.slider("Number of categories", min_value=3, max_value=20, value=10)
        if len(sales_all_categories) == 0:
            st.write(NO_DATA)
        else:
            show_top_categories(sales_all_categories, category, top_n)

    with col2:
        if len(sales) == 0:
            st.write(NO_DATA)
        else:
            state_sales = sales.groupby("state")["price"].sum()
            state_sales = state_sales.sort_values(ascending=False)
            show_bar_chart(
                state_sales.index,
                state_sales.values / 1000,
                BLUE,
                "Sales value by customer state",
                "Customer state",
                "Sales value (thousand BRL)",
                rotation=90,
            )


def panel_delivery(orders, national_late):
    """Tab: late deliveries and review score, on delivered orders."""
    st.subheader("Delivery & satisfaction")
    st.markdown("Only **delivered orders**. With a category: orders with at least one product of that category.")

    delivered = orders.dropna(subset=["is_late"])
    if len(delivered) == 0:
        st.write(NO_DATA)
        return

    col1, col2 = st.columns(2)

    with col1:
        show_late_by_state(delivered, national_late)
        late_percent = round(delivered["is_late"].mean() * 100, 1)
        st.markdown(
            f"Red: above the national average. In this selection **{late_percent}%** of "
            f"**{len(delivered)}** deliveries are late; states with few orders are less reliable."
        )

    with col2:
        reviewed = delivered.dropna(subset=["review_score"])
        if len(reviewed) == 0:
            st.write(NO_DATA)
        else:
            show_score_by_delivery(reviewed)
            score = round(reviewed["review_score"].mean(), 2)
            st.markdown(
                f"Average score of the delivered orders: **{score}**. Early = at least 7 days before the "
                "estimated date, late = 1 to 7 days after it, very late = more than 7 days after it."
            )


def panel_sellers(sales, sellers):
    """Tab: sellers by tier and table of the best sellers."""
    st.subheader("Sellers")
    st.markdown(
        "The **tier** is computed on the whole period and does not change with the filters. In the table, "
        "the score is the mean of the reviewed orders and late is the % of the delivered orders."
    )

    if len(sales) == 0:
        st.write(NO_DATA)
        return

    # Numbers of each seller in the selection, plus tier, city and state
    scorecard = seller_scorecard(sales)
    scorecard = scorecard.merge(sellers, on="seller_id", how="left")

    col1, col2 = st.columns(2)

    with col1:
        seller_counts = []
        for tier in TIERS:
            seller_counts.append(len(scorecard[scorecard["tier"] == tier]))
        show_bar_chart(
            TIERS,
            seller_counts,
            BLUE,
            "Sellers with at least one sale, by tier",
            "Seller tier",
            "Number of sellers",
        )

    with col2:
        tier_choice = st.selectbox("Tier", ["All"] + TIERS)
        n_sellers = st.slider("Number of sellers in the table", min_value=5, max_value=50, value=20)

    # Table under the two columns, so that it uses the full width
    table = scorecard
    if tier_choice != "All":
        table = table[table["tier"] == tier_choice]

    if len(table) == 0:
        st.write(NO_DATA)
    else:
        table = table.sort_values("revenue", ascending=False).head(n_sellers)
        table = table[["seller_id", "tier", "revenue", "orders", "avg_review_score", "late_percent", "city", "state"]]
        # The first 8 characters are enough: they are different for every seller
        table["seller_id"] = table["seller_id"].apply(lambda s: s[:8])
        table["revenue"] = round(table["revenue"], 2)
        table["avg_review_score"] = round(table["avg_review_score"], 2)
        table["late_percent"] = round(table["late_percent"], 1)
        table = table.rename(columns={
            "seller_id": "Seller",
            "tier": "Tier",
            "revenue": "Sales value (BRL)",
            "orders": "Orders",
            "avg_review_score": "Review score",
            "late_percent": "Late (%)",
            "city": "City",
            "state": "State",
        })
        table = table.reset_index(drop=True)
        st.dataframe(table)


# ------------------------------------------------------------
# Main logic
# ------------------------------------------------------------

def main():
    """Filters of the sidebar and tabs."""
    connection = open_connection(DB_PATH)

    # Sidebar: filters used by all the tabs
    st.sidebar.header("Filters")
    first_month = st.sidebar.selectbox("From month", MONTHS, index=0)
    last_month = st.sidebar.selectbox("To month", MONTHS, index=len(MONTHS) - 1)
    states = st.sidebar.multiselect(
        "Customer states",
        load_states(connection),
        help="Leave empty to include all the states.",
    )
    category_choice = st.sidebar.selectbox("Product category", ["All"] + load_categories(connection))

    # The months are text like "2017-11", so they can be compared
    if first_month > last_month:
        st.write("The first month is after the last month: please change the months in the sidebar.")
        connection.close()
        return

    # The period ends on the first day of the month after last_month (excluded)
    start_date = first_month + "-01"
    position = MONTHS.index(last_month)
    if position == len(MONTHS) - 1:
        end_date = END_DATE
    else:
        end_date = MONTHS[position + 1] + "-01"

    category = None
    if category_choice != "All":
        category = category_choice

    # Data of all the states: used only for the national average
    national_orders, national_sales = load_selection(connection, start_date, end_date, category)
    national_late = national_orders["is_late"].mean() * 100

    # Data of the chosen states: used for everything else
    orders = filter_states(national_orders, states)
    sales = filter_states(national_sales, states)

    # To compare the categories we need the sales of all of them
    sales_all_categories = sales
    if category is not None:
        other_orders, other_sales = load_selection(connection, start_date, end_date, None)
        sales_all_categories = filter_states(other_sales, states)

    sellers = load_sellers(connection)
    connection.close()

    tab_overview, tab_sales, tab_delivery, tab_sellers = st.tabs(
        ["Overview", "Sales", "Delivery & satisfaction", "Sellers"]
    )

    with tab_overview:
        panel_overview(orders, sales, sales_all_categories, category, national_late)

    with tab_sales:
        panel_sales(sales, sales_all_categories, category)

    with tab_delivery:
        panel_delivery(orders, national_late)

    with tab_sellers:
        panel_sellers(sales, sellers)


st.set_page_config(page_title="Marketplace Health Check", layout="wide")

st.title("Marketplace Health Check")
st.markdown("Sales, deliveries, customer satisfaction and sellers of the Olist marketplace (Brazil).")

# First start (for example on the cloud): build the database from the CSV files
if not database_is_ready():
    try:
        build_database(DB_PATH)
    except Exception:
        # It can happen if two users open the app together at the first start
        print("The database was not built in this run.")

if database_is_ready():
    main()
else:
    st.write("The database is not ready. Please reload the page in a few seconds.")
