# Project notes

Notes on the choices made in the project.

## File naming convention

- **Numbered files** (`01_cleaning.py`, `02_eda.ipynb`, ...) are steps to be **run in order**:
  each one uses the output of the previous ones.
- **Files without a number** (`business_logic.py`, `chart_style.py`, `sql_setup.py`, `sql_queries.py`) are **modules**:
  they contain functions that other files import (for example `from business_logic import seller_tier`).
  A Python file whose name starts with a digit cannot be imported with a normal `import`, so modules
  never have a number. `business_logic.py` can also be run directly: it regenerates
  `data/processed/seller_scorecard.csv` (run it after `01_cleaning.py`).
- All the scripts are run **from the project folder** (for example `python scripts/01_cleaning.py`),
  because the paths are written as simple text relative to it (`data/processed/...`).
  The notebooks are in `scripts/`, so they use `../data/processed/`.

## Order of execution

1. `python scripts/01_cleaning.py` – raw CSV files → cleaned CSV files
2. `scripts/02_eda.ipynb` – exploratory analysis and matrix operations (Run All)
3. `python scripts/business_logic.py` – seller scorecard and tiers → `seller_scorecard.csv`
4. `scripts/03_plots.ipynb` – the 9 charts of the project and the conclusions (Run All). It reads only the CSV files, not the
   database, and needs `seller_scorecard.csv`, so it must be run after `business_logic.py`
5. `python scripts/04_sql_analysis.py` – builds `data/olist.db` if it does not exist, prints the results of
   the main SQL queries and checks that SQL and pandas give the same total sales
6. `streamlit run app.py` – the dashboard

## Distributions and outliers (`02_eda.ipynb`, Section 8)

- One function, `spread_summary`, is used in a loop on `delivery_days` (one row per delivered order), `price`
  and `freight_value` (one row per order line of the sales), after `dropna`.
- It computes the quartiles with `np.percentile`, the IQR, the outliers outside Q1 − 1.5 × IQR and
  Q3 + 1.5 × IQR, the values with |z| > 3, the skewness (mean of z³) and the kurtosis (mean of z⁴ − 3).
- `x` is a NumPy array, so `x.std()` divides by n (pandas `.std()` divides by n − 1). The same standard
  deviation is used for z, the skewness and the kurtosis.
- The three variables are skewed to the right with heavy tails. The IQR rule finds more outliers than
  |z| > 3, because the tail makes the standard deviation large. For `delivery_days`, |z| > 3 means more than
  40.7 days: these are the 1,594 long deliveries (more than 40 days) not shown in chart 3.
- **Decision:** the outliers are kept, because they are plausible values (expensive or heavy products, long
  deliveries), not evident errors; removing the long deliveries would remove the orders that matter most for the
  review score. Medians are reported next to means.

## Hypotheses and conclusions (`03_plots.ipynb`)

- Four hypotheses, each measured with one number. The thresholds are practical limits chosen for this
  project, not statistical tests:
  - H1, late orders have lower scores: mean score of on-time minus late orders (`is_late`); supported from
    1 point. The comparison early / more than 7 days late (4.31 against 1.70) is a detail;
  - H2, the share of late deliveries changes a lot between states: highest minus lowest share, only states
    with at least 100 deliveries (24 states); supported from 10 points;
  - H3, the price is not related to the score: `np.corrcoef` between the price of a delivered order (sum of
    its lines) and its score, one row per order because the review is given to the order; supported if |r|
    is below 0.1;
  - H4, sellers with higher sales do not have better scores: `np.corrcoef` between sales and mean score of
    the sellers with at least 10 orders; supported if r is below 0.1. The number of Gold
    sellers among the top 10 is only a description, because Gold sellers are few (43 of 1,258).
- Below the threshold the outcome is "not supported": there are only two outcomes.
- The outcomes are computed in the notebook (`outcome_at_least`, `outcome_below`) and written as text in
  the README and in the tab Conclusions of the app: if the data change, the text must be checked again.
- Chart 8 uses a random sample of 2,000 order lines (`np.random.seed(42)` and `.sample`) and transparent
  points (`alpha`), because 109,880 points would cover each other. Chart 9 uses `common_norm=False`, so
  each group has its own density curve: the late orders are only 6.8% and their curve would be almost flat.

## SQLite database (`scripts/sql_setup.py`, `scripts/sql_queries.py`)

- 7 tables with `PRIMARY KEY` and `FOREIGN KEY`. The foreign keys declare the links between the
  tables; `build_database` turns on their check with `PRAGMA foreign_keys = ON`, so SQLite refuses a row
  that points to a missing key.
- `order_items` and `order_reviews` have no column that is unique by itself, so they
  have an extra `id INTEGER PRIMARY KEY`, with the numbers 1 to n created in pandas before the insert.
- The `order_payments` and `geolocation` files of the dataset are not used: the analysis does not need the
  payments and works by state (`customer_state`, `seller_state`).
- **Rebuilding the database:** `build_database` creates the tables that do not exist yet, then counts
  the rows: if there are some, nothing is done; if the tables are empty, it fills them. All the rows are
  saved together at the end (`commit`), so an interrupted build leaves empty tables, never half-filled
  ones, and the next run completes it. After changing the
  CSV files (for example after running `01_cleaning.py` or `business_logic.py` again), **delete
  `data/olist.db`** and run `04_sql_analysis.py` again; otherwise the queries read the old data.
- Queries join **at most 3 tables**. Every table has a short alias (`orders AS o`, `order_items AS oi`, ...)
  and the computed columns have a name with `AS` (`SUM(oi.price) AS revenue`), used again in `ORDER BY`.
  Sales exclude `NOT IN ('canceled', 'unavailable')`. In `sales_by_month` the month is computed in SQL with
  `strftime('%Y-%m', ...)` and `GROUP BY month`; `sales_by_category` keeps the top N with `LIMIT`;
  `top_sellers` keeps the sellers with at least 10 orders with `HAVING COUNT(DISTINCT oi.order_id) >= ?`,
  then the first N with `LIMIT`. In `top_sellers` the city and state of the sellers are added with
  `pd.merge` after the query, from the `sellers` table. In the app (`load_selection`) the month is still
  computed in pandas, because the app needs the single orders, not the totals.
- In `satisfaction_by_state`, the late rate counts every order once (orders + customers), while the
  mean review score counts every review once (an order with two reviews counts twice). In the EDA
  notebook (Section 6, late vs on-time orders) the score of an order is the mean of its reviews
  instead, because there we compare orders.

## Dashboard (`app.py`)

- Run it from the project folder with `streamlit run app.py`. It needs only the CSV files of
  `data/processed/`: if `data/olist.db` is missing or empty, the app builds it at the first start.
- The data come from the database with `load_selection` (`scripts/sql_queries.py`). The filters on the
  months and on the category are in SQL (`?`); the filter on the states is in pandas (`filter_states` in
  `app.py`, with `isin`), because sales by state and category need 4 tables and we use at most 3 in one
  query.
- **National average of late deliveries:** it uses all the states, for the same months and category. It is
  only a comparison, in the chart of the late deliveries and in the key findings: all the other numbers
  follow the chosen states.
- **Key findings:** the sentences change with the filters. They need at least 100 orders to compare states
  and categories (for the share of late deliveries, one order then changes the percentage by at most 1
  point); with fewer data the sentence says so. The answer of Overview uses the same comparison as H1
  (late against not late orders, at least 30 reviewed orders in each group) and says "Yes" only with a
  difference of at least 1 point. The answer of Sellers is only a description: H4 is tested in the tab
  Conclusions. The chart of the delivery classes needs 30 reviewed orders in each class, a lower limit
  because very late orders are few: in 13 of the 20 months they are fewer than 100.
- **Colours:** blue = main data or chosen category, red = problem (states above the national average of
  late deliveries), grey = the other bars, for comparison. The boxplot uses a light blue, so that the line
  of the median is visible.
- The queries a–e have a fixed period, so the app does not use them: `04_sql_analysis.py` prints their
  results.
- **Tab Conclusions:** the outcome of the hypotheses, the recommendations and the limitations, written as
  text with the numbers of `03_plots.ipynb` for the whole period: it does not change with the filters, so the
  outcomes are the same as in the notebook and in the README.
- **Path of the user:** every tab starts with a question, then its answer (a sentence that changes with the
  filters), then the charts. The tab Overview starts with the key result of the project: the mean review
  score by delivery time.
- **What the numbers mean:**
  - sales and orders exclude canceled and unavailable orders, and the freight;
  - the review score and the late deliveries are about the **delivered** orders, in the numbers of the tab
    Overview too, so they can be compared with the main chart (mean score 4.16 without filters). In the
    table of the sellers, the score is the mean of all the reviewed orders of the seller;
  - if a category is chosen, deliveries and scores are about the orders with at least one product of
    that category;
  - the chart of the top categories does not follow the category filter (it would have only one bar);
  - two sliders choose the number of bars of that chart (default 8) and of rows of the seller table
    (default 10). The answer at the top of the tab Sellers always uses the top 10 sellers, as in H4. The
    label of the tier menu does not contain the number, otherwise moving the slider would reset the tier;
  - the tier of a seller is computed on the whole period and does not change with the filters: in a
    single month almost every seller would have fewer than 10 orders and would be "New".
- **National average of late deliveries:** it uses all the states, for the same months and category. It is
  only a comparison, in the tab Delivery: all the other numbers follow the chosen states.
- **Minimum number of orders:** states and categories are compared only with at least 100 orders (for the share
  of late deliveries, one order then changes the percentage by at most 1 point), so the states with fewer than 100 deliveries are not in the
  chart of the late deliveries. Delivery classes and months need at least 30 orders. The limit for the
  classes is lower because very late orders are few: in 13 of the 20 months they are fewer than 100. With
  fewer data the app says so, instead of showing a number that is not reliable.

## Style of the charts (`scripts/chart_style.py`)

- The app and `03_plots.ipynb` use the same module, so the theme, the colours, the sizes and the titles are
  written only once.
- **Colours:** blue = main data or chosen category, red = problem (states above the national average of
  late deliveries), grey = the other bars, for comparison. The four delivery classes go from blue (early)
  to red (very late).
- **Sizes:** (12, 4) for a chart on the full width and (6, 4) for a chart on half of it, so the text has the
  same size in both. The heatmap of the correlation matrix is bigger because it has many cells.
- `.streamlit/config.toml` sets the blue as main colour of the app. Streamlit uses red, which in our charts
  means "problem".

## Seller tiers (`scripts/business_logic.py`)

Every seller gets one of four tiers. The rules are checked in this order, and the first one
that is true decides the tier:

| Tier | Rule |
|---|---|
| **New** | fewer than 10 orders |
| **Bronze** | mean review score or late rate missing (no reviews or no delivered orders) |
| **Gold** | revenue above the median of the sellers with at least 10 orders (3,890 BRL), mean review score ≥ 4.5 and late orders ≤ 5% |
| **Silver** | mean review score ≥ 4.0 and late orders ≤ 10% |
| **Bronze** | all the other sellers |

The thresholds are set against the platform average in the analysis period
(January 2017 – August 2018): mean review score about 4.1 per order and about 7% of late orders.
Gold means clearly better than the average on both quality and delivery, and in the bigger half
by sales; Silver means close to the average or better; Bronze means that the seller does not meet the Silver
rules, or has no data.

**Why the "New" tier.** Half of the sellers have 7 orders or fewer. With so few orders, the mean
score and the late rate depend on one or two orders (one order with 5 stars gives a perfect score),
so they are not a reliable evaluation. Before this tier, small sellers were classified as Silver or
Bronze without evidence. Bronze means "does not meet the Silver rules", so it would be unfair to use it
for sellers we cannot evaluate yet: they get their own tier, "New", and this check comes first.

**Why the median is computed only on sellers with at least 10 orders.** At first the median was
computed on all the sellers (835 BRL). The "New" sellers are many and very small, so they pulled the
median down: 91% of the rated sellers were above it, and the revenue rule of Gold selected almost
nobody out. Computed only on the rated sellers, the median is 3,890 BRL, so "above the median" really
means "in the bigger half of the sellers we can evaluate". With this rule Gold sellers have the
highest median revenue of the four tiers (about 7,000 BRL).

Result (analysis period): New 1,771 sellers, Silver 730, Bronze 485, Gold 43.

**Known limitation.** The quality thresholds are hard to meet for the biggest sellers: with hundreds
of orders, a few late or badly reviewed orders are almost unavoidable. Only 1 of the 50 sellers with
the highest revenue is Gold (32 are Silver, 17 Bronze). The tiers combine **service quality** and size: Gold also needs sales above the median, and New means
fewer than 10 orders.

## Known limitations of the data

### City names

The city names of customers and sellers are saved as in the original files. Some seller city
names are not clean: for example `sao paulo / sao paulo`, `cariacica / es` (with the state) or
`04482255` (only digits).

**Decision:** these values are not cleaned, because the geographic analyses of the project are
done by **state** (`customer_state`, `seller_state`), not by city. The state columns are clean and
complete, so the city names do not affect the results.
