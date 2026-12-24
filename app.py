"""
Streamlit dashboard.

Reads data/olist.db (built from the CSV files if missing) and shows metrics,
charts and a table that follow the filters of the sidebar. Every tab starts
with a question and its answer; the Conclusions tab does not change with the filters.

Run it from the project folder with:
    streamlit run app.py
"""

import matplotlib.pyplot as plt
import streamlit as st

from scripts.business_logic import classify_delivery, seller_scorecard
from scripts.chart_style import (
    BLUE,
    DELIVERY_CLASSES,
    DELIVERY_COLORS,
    DELIVERY_LABELS,
    GREY,
    HALF,
    RED,
    WIDE,
    add_values,
    finish_chart,
    horizontal_grid,
    set_height,
    set_style,
    two_lines,
)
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

# Minimum number of orders to show a number
MIN_ORDERS = 100   # to compare states or categories
MIN_REVIEWS = 30   # for each delivery class, or for each month

# Number of bars and of rows
TOP_STATES = 9
TOP_SELLERS = 10   # for the answer of H4; the table uses the slider

NO_DATA = "No data for these filters."

# Hypotheses of the project (tested in scripts/03_plots.ipynb)
HYPOTHESES = {
    "H1": "Late orders have lower review scores.",
    "H2": "The share of late deliveries changes a lot between states.",
    "H3": "The price is not related to the review score.",
    "H4": "Sellers with higher sales do not have better review scores.",
}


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
        ready = False  # the table does not exist yet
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


def get_delivered(orders):
    """Delivered orders, with their delivery class and their month."""
    delivered = orders.dropna(subset=["is_late"]).copy()
    delivered["delivery_class"] = delivered["delay_days"].apply(classify_delivery)
    delivered["month"] = delivered["purchase_timestamp"].apply(lambda d: str(d)[:7])
    return delivered


def late_by_state_table(delivered):
    """% of late deliveries of the states with at least MIN_ORDERS deliveries."""
    table = delivered.groupby("state").agg(
        deliveries=("order_id", "count"),
        late_share=("is_late", "mean"),
    )
    table["late_percent"] = table["late_share"] * 100
    table = table[table["deliveries"] >= MIN_ORDERS]
    return table.sort_values("late_percent", ascending=False)


def late_by_month_table(delivered):
    """% of late deliveries by month; empty with one month only or a month with < MIN_REVIEWS deliveries."""
    table = delivered.groupby("month").agg(
        deliveries=("order_id", "count"),
        late_share=("is_late", "mean"),
    )
    table["late_percent"] = table["late_share"] * 100
    if len(table) < 2 or table["deliveries"].min() < MIN_REVIEWS:
        return table.head(0)
    return table


# ------------------------------------------------------------
# Answers: sentences that change with the filters
# ------------------------------------------------------------

def answer_overview(delivered):
    """H1 in the selection: mean score of late orders against orders that are not late (is_late)."""
    reviewed = delivered.dropna(subset=["review_score"])
    late = reviewed[reviewed["is_late"] == 1]
    not_late = reviewed[reviewed["is_late"] == 0]

    if len(late) < MIN_REVIEWS or len(not_late) < MIN_REVIEWS:
        return (
            f"**Not enough data.** The answer needs at least {MIN_REVIEWS} reviewed orders that arrived "
            f"late and {MIN_REVIEWS} that were not late."
        )

    late_score = late["review_score"].mean()
    not_late_score = not_late["review_score"].mean()
    # Same threshold as H1: a difference of at least 1 point
    if not_late_score - late_score >= 1:
        answer = "**Yes.**"
    else:
        answer = "**Not clearly in this selection.**"
    return (
        f"{answer} Late orders have an average review score of **{late_score:.2f}** out of 5, "
        f"against **{not_late_score:.2f}** for orders that are not late (early and on time together)."
    )


def answer_categories(sales_all_categories, category):
    """Share of sales of the chosen category, or of the first one."""
    if sales_all_categories["order_id"].nunique() < MIN_ORDERS:
        return f"**Not enough data** to compare the categories (at least {MIN_ORDERS} orders are needed)."

    total = sales_all_categories["price"].sum()

    if category is not None:
        category_lines = sales_all_categories[sales_all_categories["category"] == category]
        share = category_lines["price"].sum() / total * 100
        return f"**{category}** makes **{share:.1f}%** of the sales of all the categories."

    category_sales = sales_all_categories.groupby("category")["price"].sum()
    category_sales = category_sales.sort_values(ascending=False)
    share = category_sales.values[0] / total * 100
    return f"**{category_sales.index[0]}** is the first category, with **{share:.1f}%** of the sales."


def answer_states(sales, category):
    """Share of sales of the first state (empty text if there is nothing to compare)."""
    state_sales = sales.groupby("state")["price"].sum()
    state_sales = state_sales.sort_values(ascending=False)
    if len(state_sales) < 2 or sales["order_id"].nunique() < MIN_ORDERS:
        return ""

    share = state_sales.values[0] / state_sales.sum() * 100
    if category is None:
        return f"Customers in **{state_sales.index[0]}** make **{share:.1f}%** of the sales."
    return f"Customers in **{state_sales.index[0]}** make **{share:.1f}%** of the sales of this category."


def answer_late_state(late_by_state, national_late):
    """State with the highest percentage of late deliveries."""
    if len(late_by_state) == 0:
        return f"**Not enough data:** no state has at least {MIN_ORDERS} deliveries in this selection."

    state = late_by_state.index[0]
    late_percent = late_by_state["late_percent"].values[0]
    if len(late_by_state) == 1:
        return f"In **{state}**, **{late_percent:.1f}%** of the deliveries are late (national average {national_late:.1f}%)."
    else:
        return f"**{state}** has the highest percentage of late deliveries (**{late_percent:.1f}%**, national average {national_late:.1f}%)."


def answer_late_month(late_by_month):
    """Month with the highest percentage of late deliveries (empty text if there are too few data)."""
    if len(late_by_month) == 0:
        return ""
    worst = late_by_month.sort_values("late_percent", ascending=False)
    return f"The worst month is **{worst.index[0]}** (**{worst['late_percent'].values[0]:.1f}%**)."


def answer_sellers(scorecard):
    """Tiers of the sellers with the highest sales."""
    if len(scorecard) < TOP_SELLERS:
        return f"**Not enough data:** fewer than {TOP_SELLERS} sellers have a sale in this selection."

    top = scorecard.sort_values("revenue", ascending=False).head(TOP_SELLERS)
    gold = len(top[top["tier"] == "Gold"])
    bronze = len(top[top["tier"] == "Bronze"])
    return (
        f"The {TOP_SELLERS} sellers with the highest sales include **{gold} Gold** and **{bronze} Bronze**. "
        "This is only a description: H4 is tested in the tab Conclusions."
    )


# ------------------------------------------------------------
# Charts
# ------------------------------------------------------------

def show_bar_chart(names, values, colors, title, y_label, value_format, size=WIDE):
    """Bar chart with the value above each bar."""
    fig, ax = plt.subplots(figsize=size)
    bars = ax.bar(names, values, color=colors)
    add_values(ax, bars, value_format)
    set_height(ax, values)
    finish_chart(fig, ax, title, "", y_label)
    st.pyplot(fig)
    plt.close(fig)  # free the memory


def show_sales_bars(names, values, colors, title):
    """Bar chart of sales, with whole numbers: thousand BRL, or BRL if the sales are small."""
    if max(values) >= 100000:
        unit = 1000
        y_label = "Sales (thousand BRL)"
    else:
        unit = 1
        y_label = "Sales (BRL)"

    rounded_values = []
    for value in values:
        rounded_values.append(round(value / unit))
    show_bar_chart(names, rounded_values, colors, title, y_label, "%d")


def show_month_chart(months, values, color, title, y_label):
    """Line chart with one point for each month."""
    fig, ax = plt.subplots(figsize=WIDE)
    ax.plot(two_lines(months, "-"), values, color=color)
    set_height(ax, values)
    horizontal_grid(ax)
    finish_chart(fig, ax, title, "", y_label)
    st.pyplot(fig)
    plt.close(fig)


def show_score_chart(delivered):
    """Main chart of the app: mean review score for each delivery class."""
    reviewed = delivered.dropna(subset=["review_score"])

    labels = []
    scores = []
    colors = []
    for i in range(len(DELIVERY_CLASSES)):
        class_orders = reviewed[reviewed["delivery_class"] == DELIVERY_CLASSES[i]]
        if len(class_orders) >= MIN_REVIEWS:
            labels.append(DELIVERY_LABELS[i])
            scores.append(class_orders["review_score"].mean())
            colors.append(DELIVERY_COLORS[i])

    # One bar alone has nothing to be compared with
    if len(scores) < 2:
        st.write(f"The chart needs at least two groups with {MIN_REVIEWS} reviewed orders.")
        return

    fig, ax = plt.subplots(figsize=WIDE)
    bars = ax.bar(labels, scores, color=colors)
    ax.set_ylim(0, 5)
    add_values(ax, bars, "%.2f")
    finish_chart(fig, ax, "Average review score by delivery time", "", "Review score (1 to 5)")
    st.pyplot(fig)
    plt.close(fig)

    if len(scores) < len(DELIVERY_CLASSES):
        st.markdown(f"Groups with fewer than {MIN_REVIEWS} reviewed orders are not shown.")


def show_sales_metric(value):
    """Sales in millions, thousands or BRL: the unit is in the label."""
    if value >= 1000000:
        st.metric("Sales (million BRL)", f"{value / 1000000:.2f}")
    elif value >= 1000:
        st.metric("Sales (thousand BRL)", f"{value / 1000:.1f}")
    else:
        st.metric("Sales (BRL)", f"{value:.0f}")


# ------------------------------------------------------------
# Tabs
# ------------------------------------------------------------

def panel_overview(delivered, sales):
    """Tab: key result, main numbers and sales by month."""
    st.subheader("Are late deliveries linked to unhappy customers?")
    st.markdown(f"*Hypothesis H1: {HYPOTHESES['H1']}*")
    st.markdown(answer_overview(delivered))
    show_score_chart(delivered)

    reviewed = delivered.dropna(subset=["review_score"])

    # No orders: no mean
    score_text = "n/a"
    if len(reviewed) > 0:
        score_text = f"{reviewed['review_score'].mean():.2f}"

    late_text = "n/a"
    if len(delivered) > 0:
        late_text = f"{delivered['is_late'].mean() * 100:.1f}%"

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        show_sales_metric(sales["price"].sum())
    with col2:
        st.metric("Orders", sales["order_id"].nunique())
    with col3:
        st.metric("Review score (out of 5)", score_text)
    with col4:
        st.metric("Late deliveries", late_text)
    st.markdown(
        "Sales = item prices, without freight and canceled orders (not Olist's own revenue). "
        "Review score and late deliveries: delivered orders only. Months without sales are not shown in the chart."
    )

    month_sales = sales.groupby("month")["price"].sum()
    if len(month_sales) < 2:
        st.write("Choose at least two months with sales to see the sales by month.")
        return
    show_month_chart(month_sales.index, month_sales.values / 1000, BLUE, "Sales by month", "Sales (thousand BRL)")
    if "2018-08" in list(month_sales.index):
        st.markdown("The last days of August 2018 are only partly recorded in the data.")


def panel_sales(sales, sales_all_categories, category, top_categories):
    """Tab: sales by category (top_categories bars) and by customer state."""
    st.subheader("What sells the most, and where?")
    if len(sales_all_categories) == 0:
        st.write(NO_DATA)
        return
    st.markdown(answer_categories(sales_all_categories, category) + " " + answer_states(sales, category))

    # Categories: the chosen one (or the first) is blue, the others are grey
    category_sales = sales_all_categories.groupby("category")["price"].sum()
    category_sales = category_sales.sort_values(ascending=False).head(top_categories)

    highlighted = category
    if category is None:
        highlighted = category_sales.index[0]

    colors = []
    for name in category_sales.index:
        if name == highlighted:
            colors.append(BLUE)
        else:
            colors.append(GREY)

    show_sales_bars(
        two_lines(category_sales.index, "_"),
        category_sales.values,
        colors,
        "Sales of the top categories",
    )
    if category is not None:
        if category in list(category_sales.index):
            st.markdown("Blue: the chosen category. The other categories are shown for comparison.")
        else:
            st.markdown(f"**{category}** is not in the top {top_categories}, so no bar is blue.")

    # States: the first ones, then the sum of all the others
    state_sales = sales.groupby("state")["price"].sum()
    state_sales = state_sales.sort_values(ascending=False)
    if len(state_sales) < 2:
        st.write("Choose at least two states with sales to compare them.")
        return

    names = list(state_sales.index[:TOP_STATES])
    values = list(state_sales.values[:TOP_STATES])
    if len(state_sales) > TOP_STATES:
        names.append("Others")
        values.append(state_sales.values[TOP_STATES:].sum())

    colors = [BLUE]  # the first state is blue
    for i in range(1, len(names)):
        colors.append(GREY)

    show_sales_bars(names, values, colors, "Sales by customer state")


def panel_delivery(delivered, national_late, category):
    """Tab: late deliveries by state and by month."""
    st.subheader("Where and when are deliveries late?")
    st.markdown(f"*Hypothesis H2: {HYPOTHESES['H2']}*")
    if len(delivered) == 0:
        st.write(NO_DATA)
        return

    late_by_state = late_by_state_table(delivered)
    late_by_month = late_by_month_table(delivered)
    st.markdown(answer_late_state(late_by_state, national_late) + " " + answer_late_month(late_by_month))
    if category is not None:
        st.markdown("Only the orders with at least one product of the chosen category.")

    # States above the national average are red, the others are grey
    if len(late_by_state) >= 2:
        colors = []
        for late_percent in late_by_state["late_percent"].values:
            if late_percent > national_late:
                colors.append(RED)
            else:
                colors.append(GREY)
        show_bar_chart(
            late_by_state.index,
            late_by_state["late_percent"].values,
            colors,
            f"Late deliveries by customer state (national average: {national_late:.1f}%)",
            "Late deliveries (%)",
            "%.1f",
        )
        st.markdown(
            f"Red: above the national average. States with fewer than {MIN_ORDERS} deliveries are not shown."
        )
    else:
        st.write(f"The chart by state needs at least two states with {MIN_ORDERS} deliveries.")

    if len(late_by_month) > 0:
        show_month_chart(
            late_by_month.index,
            late_by_month["late_percent"].values,
            RED,
            "Late deliveries by month",
            "Late deliveries (%)",
        )
    else:
        st.write(f"The chart by month needs at least two months, with {MIN_REVIEWS} deliveries in each one.")


def panel_sellers(sales, sellers, top_sellers):
    """Tab: sellers by tier and table of the top_sellers sellers with the highest sales."""
    st.subheader("Are the big sellers also the good ones?")
    st.markdown(f"*Hypothesis H4: {HYPOTHESES['H4']}*")
    if len(sales) == 0:
        st.write(NO_DATA)
        return

    # Numbers of each seller in the selection, plus its tier
    scorecard = seller_scorecard(sales)
    scorecard = scorecard.merge(sellers, on="seller_id", how="left")
    st.markdown(answer_sellers(scorecard))

    # Share of the sellers and share of the sales of each tier
    seller_shares = []
    sales_shares = []
    for tier in TIERS:
        tier_sellers = scorecard[scorecard["tier"] == tier]
        seller_shares.append(len(tier_sellers) / len(scorecard) * 100)
        sales_shares.append(tier_sellers["revenue"].sum() / scorecard["revenue"].sum() * 100)

    col1, col2 = st.columns(2)
    with col1:
        show_bar_chart(TIERS, seller_shares, BLUE, "Share of the sellers by tier", "Sellers (%)", "%.1f", HALF)
    with col2:
        show_bar_chart(TIERS, sales_shares, BLUE, "Share of the sales by tier", "Sales (%)", "%.1f", HALF)
    st.markdown(
        "Gold = high score, few late orders and sales above the median; New = fewer than 10 orders. "
        "Tiers are computed on the whole period."
    )

    # The label does not contain the number: if it changed, the slider would reset the chosen tier
    st.markdown(f"Table: the top {top_sellers} sellers by sales.")
    tier_choice = st.selectbox("Choose a tier", ["All"] + TIERS)
    table = scorecard
    if tier_choice != "All":
        table = table[table["tier"] == tier_choice]
    if len(table) == 0:
        st.write(NO_DATA)
        return

    table = table.sort_values("revenue", ascending=False).head(top_sellers)
    table = table[["seller_id", "tier", "revenue", "orders", "avg_review_score", "late_percent"]]
    # 8 characters are enough: they are different for every seller
    table["seller_id"] = table["seller_id"].apply(lambda s: s[:8])
    table["revenue"] = round(table["revenue"], 0).astype(int)
    table["avg_review_score"] = round(table["avg_review_score"], 2)
    table["late_percent"] = round(table["late_percent"], 1)
    table = table.rename(columns={
        "seller_id": "Seller",
        "tier": "Tier",
        "revenue": "Sales (BRL)",
        "orders": "Orders",
        "avg_review_score": "Review score",
        "late_percent": "Late (%)",
    })
    table.index = range(1, len(table) + 1)  # position of the seller: 1, 2, 3...
    # style.format: always 2 decimals for the score (5.00, not 5), 1 for the percentage
    st.dataframe(table.style.format({"Review score": "{:.2f}", "Late (%)": "{:.1f}"}))
    st.markdown("None = no reviewed or no delivered orders in this selection.")


def panel_conclusions():
    """Tab: outcome of the hypotheses, recommendations, limitations (numbers of 03_plots.ipynb)."""
    st.subheader("What do the data say about the hypotheses?")
    st.markdown(
        "These results are for January 2017 - August 2018 and do not change with the filters. "
        "The outcomes use practical thresholds chosen for this project, not statistical tests."
    )

    st.markdown(
        f"**H1 - {HYPOTHESES['H1']} Supported.** Orders that are not late (early and on time together) have "
        "a mean review score of 4.29, all late orders 2.27: a difference of 2.02 points (supported from 1 point). "
        "The score goes from 4.31 for orders 7 or more days early to 1.70 for orders more than 7 days late.  \n"
        "*Recommendation:* reduce the late deliveries, especially the long ones: it is the first thing to work on, "
        "because it has the strongest relation with the score among the variables analysed."
    )
    st.markdown(
        f"**H2 - {HYPOTHESES['H2']} Supported.** Among the 24 states with at least 100 deliveries, "
        "the share of late deliveries goes from 2.8% (AM) to 21.5% (AL): 18.7 points (supported from 10).  \n"
        "*Recommendation:* review the estimated delivery dates in the North-East (AL 21.5%, MA 17.5%). "
        "But SP and RJ together have 3,312 of the 6,532 late orders (50.7%): act first on RJ, which has both "
        "a high share (12.1%) and many orders."
    )
    st.markdown(
        f"**H3 - {HYPOTHESES['H3']} Supported.** The correlation between the price of an order and its "
        "score is -0.035 (supported below 0.1 in absolute value). From the cheapest to the most expensive "
        "quarter of the orders, the mean score goes down only a little, from 4.22 to 4.07.  \n"
        "*Recommendation:* the price has only a very weak linear relation with the score, so delivery is a "
        "better place to act."
    )
    st.markdown(
        f"**H4 - {HYPOTHESES['H4']} Supported.** The correlation between the sales and the mean score "
        "of the 1,258 sellers with at least 10 orders is -0.03 (supported below 0.1). None of the 10 sellers "
        "with the highest sales is Gold, but the Gold sellers are only 43 of these 1,258.  \n"
        "*Recommendation:* promote sellers by their score and late orders too, not only by their sales. "
        "The Bronze sellers make 34.3% of the sales: help the big ones to reduce their late orders."
    )

    st.markdown("**Limitations**")
    st.markdown(
        "- Correlation is not causation: the results show relations, not causes.\n"
        "- August 2018 is incomplete: its last days are only partly recorded.\n"
        "- States with few orders (for example RR, 40 deliveries) give percentages that are not reliable.\n"
        "- The data are from 2017-2018, so they describe the marketplace in those years, not today."
    )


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
    top_categories = st.sidebar.slider("Categories in the chart", min_value=3, max_value=10, value=8)
    top_sellers = st.sidebar.slider("Sellers in the table", min_value=5, max_value=30, value=10)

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

    delivered = get_delivered(orders)

    tab_overview, tab_sales, tab_delivery, tab_sellers, tab_conclusions = st.tabs(
        ["Overview", "Sales", "Delivery", "Sellers", "Conclusions"]
    )

    with tab_overview:
        panel_overview(delivered, sales)

    with tab_sales:
        panel_sales(sales, sales_all_categories, category, top_categories)

    with tab_delivery:
        panel_delivery(delivered, national_late, category)

    with tab_sellers:
        panel_sellers(sales, sellers, top_sellers)

    with tab_conclusions:
        panel_conclusions()


st.set_page_config(page_title="Marketplace Health Check", layout="wide")

set_style()

st.title("Marketplace Health Check")
st.markdown("Orders of the Olist marketplace in Brazil, January 2017 - August 2018.")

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
