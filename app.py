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
# Charts
# ------------------------------------------------------------

def show_bar_chart(names, values, title, x_label, y_label, rotation=0):
    """Draw a bar chart and show it in the app."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar(names, values, color="skyblue", edgecolor="black")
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

    fig, ax = plt.subplots(figsize=(12, 4))
    ax.plot(month_sales.index, month_sales.values / 1000)
    ax.set_title("Sales value by month")
    ax.set_xlabel("Month of purchase")
    ax.set_ylabel("Sales value (thousand BRL)")
    ax.tick_params(axis="x", rotation=90)
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)  # close the figure to free memory


def show_score_by_delivery(reviewed):
    """Boxplot of the review score for each delivery class."""
    reviewed = reviewed.copy()
    reviewed["delivery_class"] = reviewed["delay_days"].apply(classify_delivery)

    # Sorted by delay, so the boxes go from "early" to "very late"
    reviewed = reviewed.sort_values("delay_days")

    fig, ax = plt.subplots(figsize=(8, 5))
    sns.boxplot(data=reviewed, x="delivery_class", y="review_score", ax=ax)
    ax.set_title("Review score by delivery class")
    ax.set_xlabel("Delivery class")
    ax.set_ylabel("Review score (1 to 5)")
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)  # close the figure to free memory


# ------------------------------------------------------------
# Tabs
# ------------------------------------------------------------

def panel_overview(orders, sales):
    """Tab: main numbers and monthly sales."""
    st.subheader("Overview")

    delivered = orders.dropna(subset=["is_late"])
    reviewed = orders.dropna(subset=["review_score"])

    # A mean cannot be computed without orders
    average_score = "n/a"
    if len(reviewed) > 0:
        average_score = round(reviewed["review_score"].mean(), 2)

    late_percent = "n/a"
    if len(delivered) > 0:
        late_percent = round(delivered["is_late"].mean() * 100, 1)

    col1, col2 = st.columns(2)
    with col1:
        st.metric("Sales value (BRL, freight excluded)", round(sales["price"].sum(), 2))
        st.metric("Average review score (reviewed orders)", average_score)
    with col2:
        st.metric("Orders (canceled and unavailable excluded)", sales["order_id"].nunique())
        st.metric("Late deliveries (% of delivered orders)", late_percent)

    st.markdown(
        "The average review score includes **all the reviewed orders, also the ones that were "
        "not delivered**, so it is different from the scores in the tab *Delivery & satisfaction*, "
        "which use only delivered orders. The sales value is the value sold by the sellers on the "
        "marketplace, not Olist's own revenue."
    )

    if len(sales) == 0:
        st.write(NO_DATA)
        return

    show_monthly_sales(sales)
    if "2018-08" in list(sales["month"]):
        st.markdown("The last days of August 2018 are only partly recorded in the data.")


def panel_sales(sales, sales_all_categories):
    """Tab: sales by category and by state."""
    st.subheader("Sales")
    st.markdown("Sales value = sum of the product prices (freight, canceled and unavailable orders excluded).")

    col1, col2 = st.columns(2)

    with col1:
        top_n = st.slider("Number of categories", min_value=3, max_value=20, value=10)
        if len(sales_all_categories) == 0:
            st.write(NO_DATA)
        else:
            category_sales = sales_all_categories.groupby("category")["price"].sum()
            category_sales = category_sales.sort_values(ascending=False).head(top_n)
            show_bar_chart(
                category_sales.index,
                category_sales.values / 1000,
                "Top categories by sales value",
                "Product category",
                "Sales value (thousand BRL)",
                rotation=90,
            )
        st.markdown("This chart follows the filters on months and states, **not** the filter on the category.")

    with col2:
        if len(sales) == 0:
            st.write(NO_DATA)
        else:
            state_sales = sales.groupby("state")["price"].sum()
            state_sales = state_sales.sort_values(ascending=False)
            show_bar_chart(
                state_sales.index,
                state_sales.values / 1000,
                "Sales value by customer state",
                "Customer state",
                "Sales value (thousand BRL)",
                rotation=90,
            )


def panel_delivery(orders):
    """Tab: late deliveries and review score, on delivered orders."""
    st.subheader("Delivery & satisfaction")
    st.markdown(
        "This tab uses only **delivered orders**. If a category is chosen, it uses the orders "
        "with at least one product of that category."
    )

    delivered = orders.dropna(subset=["is_late"])
    if len(delivered) == 0:
        st.write(NO_DATA)
        return

    col1, col2 = st.columns(2)

    with col1:
        # is_late is 1 or 0, so its mean is the share of late orders
        late_by_state = delivered.groupby("state")["is_late"].mean() * 100
        late_by_state = late_by_state.sort_values(ascending=False)
        show_bar_chart(
            late_by_state.index,
            late_by_state.values,
            "Late deliveries by customer state",
            "Customer state",
            "Late deliveries (% of delivered orders)",
            rotation=90,
        )
        st.markdown(
            "Delivered orders: **" + str(len(delivered)) + "**, late: **"
            + str(round(delivered["is_late"].mean() * 100, 1)) + "%**. "
            "The percentages of states with few orders are less reliable."
        )

    with col2:
        reviewed = delivered.dropna(subset=["review_score"])
        if len(reviewed) == 0:
            st.write(NO_DATA)
        else:
            show_score_by_delivery(reviewed)
            st.markdown(
                "Average review score of the delivered orders: **"
                + str(round(reviewed["review_score"].mean(), 2)) + "**. "
                "Early = 7 or more days before the estimated date, on time = up to the estimated "
                "date, late = 1 to 7 days after, very late = more than 7 days after."
            )


def panel_sellers(sales, sellers):
    """Tab: sellers by tier and table of the best sellers."""
    st.subheader("Sellers")
    st.markdown(
        "The **tier** is computed on the whole period (January 2017 - August 2018) and does not "
        "change with the filters. The other numbers follow the filters and exclude canceled and "
        "unavailable orders; the average review score includes all the reviewed orders, also the "
        "ones not delivered."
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
        table["revenue"] = round(table["revenue"], 2)
        table["avg_review_score"] = round(table["avg_review_score"], 2)
        table["late_percent"] = round(table["late_percent"], 1)
        table = table.rename(columns={
            "seller_id": "Seller",
            "city": "City",
            "state": "State",
            "tier": "Tier (whole period)",
            "revenue": "Sales value (BRL)",
            "orders": "Orders",
            "avg_review_score": "Average review score (reviewed orders)",
            "late_percent": "Late deliveries (% of delivered orders)",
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

    # Data for the tabs
    orders, sales = load_selection(connection, start_date, end_date, category, states)
    sellers = load_sellers(connection)

    # The chart of the top categories does not use the filter on the category
    sales_all_categories = sales
    if category is not None:
        all_orders, sales_all_categories = load_selection(connection, start_date, end_date, None, states)

    connection.close()

    tab_overview, tab_sales, tab_delivery, tab_sellers = st.tabs(
        ["Overview", "Sales", "Delivery & satisfaction", "Sellers"]
    )

    with tab_overview:
        panel_overview(orders, sales)

    with tab_sales:
        panel_sales(sales, sales_all_categories)

    with tab_delivery:
        panel_delivery(orders)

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
