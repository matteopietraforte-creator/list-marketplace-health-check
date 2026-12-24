# Olist Marketplace Health Check

Final project for the Python and SQL course.

GitHub repository: https://github.com/matteopietraforte-creator/list-marketplace-health-check

**Research question:** How healthy is the Olist marketplace in terms of sales, deliveries, customer satisfaction and sellers? In particular, is a late delivery related to a lower review score?

**Hypotheses** (tested with numbers in `scripts/03_plots.ipynb`; the outcomes are in section e):

- **H1:** Late orders have lower review scores.
- **H2:** The share of late deliveries changes a lot between states.
- **H3:** The price is not related to the review score.
- **H4:** Sellers with higher sales do not have better review scores.

**Main results** (orders from January 2017 to August 2018):

- **Late deliveries go with low scores.** The mean review score is 4.29 for orders that are not late (early and on time together) and 2.27 for all late orders. It goes from 4.31 for early orders to 2.72 for orders up to 7 days late and 1.70 for orders more than 7 days late. This is a relation, not a proof of cause.
- **Delays depend on the state.** 6.8% of the delivered orders are late, but the percentage goes from 2.8% in Amazonas (AM) to 21.5% in Alagoas (AL); São Paulo (SP), the biggest state by orders, has 4.5%.
- **Sales grew in 2017 and then stayed stable.** The total sales value is 13.45 million BRL. Monthly sales went from 120 thousand BRL in January 2017 to 1.0 million in November 2017, and stayed between 838 and 994 thousand in 2018.
- **Few sellers reach the Gold tier.** Only 43 of the 3,029 sellers are Gold and they make 3.1% of the sales, while Bronze sellers make 34.3%. To be Gold a seller needs three things together: a good review score (at least 4.5), few late orders (at most 5%) and sales above the median. Many sellers with high sales do not respect the limit on the score or the limit on the delays.

Sales value (or revenue) means the sum of the item prices, without freight. It is the value sold by the sellers on the marketplace, not Olist's own revenue.

## a) Dataset

**Name:** Brazilian E-Commerce Public Dataset by Olist

**Link:** https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce

The dataset contains about 100,000 real orders made on the Olist marketplace in Brazil between September 2016 and October 2018. It has 9 CSV files: orders, order items, payments, reviews, products, customers, sellers, geolocation, and the translation of the category names into English.

The payments file is not used, because the analysis does not need it. The geolocation file is not used either, because the analysis works by state (`customer_state`, `seller_state`).

**Where to put the original files:** download the dataset from Kaggle, unzip it and put the CSV files in the folder `data/raw/` of the project, without changing their names. Create this folder if it does not exist: the original files are not in the GitHub repository because they are large.

**Cleaned files:** they are in the folder `data/processed/` of the GitHub repository. If you clone the repository, you can run the project without the original files and without doing the cleaning again (skip step 2 below).

## b) Execution order

The project was made with Python 3.12. Run all the commands from the main folder of the project.

The easiest way is to clone the GitHub repository, which also contains the cleaned data:

```
git clone https://github.com/matteopietraforte-creator/list-marketplace-health-check.git
cd list-marketplace-health-check
```

If you have only the code (README.md, requirements.txt, app.py and `scripts/`), the folder `data/` is missing: create the folders `data/raw/` and `data/processed/`, put the original files in `data/raw/` and do all the steps, including step 2.

1. Create the environment and install the packages:
   ```
   python3.12 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
   On Windows, use `py -3.12 -m venv .venv` and `.venv\Scripts\activate` for the first two commands.
2. Clean the original data. It needs the original files in `data/raw/`; skip this step if you use the cleaned files of the GitHub repository:
   ```
   python scripts/01_cleaning.py
   ```
3. Open `scripts/02_eda.ipynb` (for example in VS Code), choose the `.venv` environment and click "Run All".
4. Compute the numbers and the tier of each seller:
   ```
   python scripts/business_logic.py
   ```
5. Open `scripts/03_plots.ipynb` and click "Run All". It needs the file created in step 4.
6. Build the SQLite database `data/olist.db`:
   ```
   python scripts/sql_setup.py
   ```
   If the database already exists, the script does not change it. To build it again, delete `data/olist.db` first.
7. Run the main SQL queries and check that SQL and pandas give the same total sales:
   ```
   python scripts/04_sql_analysis.py
   ```
8. Start the app:
   ```
   streamlit run app.py
   ```

## c) File descriptions

Files with a number are steps to run in order. The other files in `scripts/` contain functions used by the other files.

| File | Description |
|---|---|
| `scripts/01_cleaning.py` | Cleans the original CSV files and saves the results in `data/processed/`. |
| `scripts/02_eda.ipynb` | Explores the data with pandas, studies the distributions and the outliers, and does the matrix operations with NumPy (sums along an axis, broadcasting, correlation, dot product). |
| `scripts/03_plots.ipynb` | Shows the main results with 9 charts and a short comment for each one, then tests the hypotheses and gives the conclusions. |
| `scripts/04_sql_analysis.py` | Builds the database if it does not exist, runs the main SQL queries and checks that SQL and pandas give the same total sales. |
| `scripts/business_logic.py` | Contains the rules of the project (delivery classes, seller tiers) and creates `seller_scorecard.csv`. |
| `scripts/chart_style.py` | Contains the style of the charts (theme, colours, sizes, titles), used by the app and by `03_plots.ipynb`. |
| `scripts/sql_setup.py` | Creates the tables of the SQLite database and fills them with the cleaned CSV files. |
| `scripts/sql_queries.py` | Contains the SQL queries, including the ones with the filters of the app. |
| `app.py` | Streamlit app with filters, metrics, charts, a table and the conclusions. |

More details about the choices made in the project are in the file `docs/notes.md` of the GitHub repository.

## d) Streamlit app

**Online version:** https://olist-marketplace-health-check.streamlit.app

The first load can take up to a minute, because the app builds the database; if the app is sleeping, click the button to wake it up.

**On your computer:** clone the GitHub repository, do step 1 of the execution order and run this command from the main folder of the project:

```
streamlit run app.py
```

The app opens in the browser. At the first start it builds the database from the cleaned files in `data/processed/`, if it does not exist yet. These files are in the GitHub repository; if you have only the code, do steps 2 and 4 first to create them.

The filters in the sidebar are the months, the customer states and the product category; two sliders choose the number of categories in the sales chart (3 to 10, default 8) and of sellers in the table (5 to 30, default 10). The app has five tabs: Overview, Sales, Delivery, Sellers and Conclusions. The first four start with a question and its answer, which changes with the filters; Overview, Delivery and Sellers also show the hypothesis they are about (H1, H2 and H4). The tab Conclusions shows the outcome of the four hypotheses, the recommendations and the limitations, for the whole period: it does not change with the filters.

## e) Conclusions and limitations

The outcome of each hypothesis uses practical thresholds chosen for this project, not statistical tests (details in `scripts/03_plots.ipynb`). Data: January 2017 – August 2018.

| | Hypothesis | Measure | Result | Outcome |
|---|---|---|---|---|
| H1 | Late orders have lower review scores. | mean score, not late − late orders (not late = early and on time together; supported from 1 point) | 4.29 − 2.27 = 2.02 points | **Supported** |
| H2 | The share of late deliveries changes a lot between states. | highest − lowest share of late deliveries, states with at least 100 deliveries (supported from 10 points) | 21.5% (AL) − 2.8% (AM) = 18.7 points | **Supported** |
| H3 | The price is not related to the review score. | correlation between order price and score (supported below 0.1 in absolute value) | r = −0.035 | **Supported** |
| H4 | Sellers with higher sales do not have better review scores. | correlation between sales and mean score, sellers with at least 10 orders (supported below 0.1) | r = −0.03 | **Supported** |

Details: the score goes from 4.31 for orders 7 or more days early to 1.70 for orders more than 7 days late; from the cheapest to the most expensive quarter of the orders the mean score goes down only a little (from 4.22 to 4.07); none of the 10 sellers with the highest sales is Gold, but Gold sellers are only 43 of the 1,258 rated sellers.

**Recommendations**

- **Delivery first (H1).** Late orders have a score about 2 points lower: reducing the late deliveries, especially the long ones, is the first thing to work on, because it has the strongest relation with the score among the variables analysed.
- **Two levels for the states (H2).** The North-East has the highest shares of late deliveries (AL 21.5%, MA 17.5%), so its estimated delivery dates should be reviewed. But SP and RJ together have 3,312 of the 6,532 late orders (50.7%): RJ should come first, because it has both a high share (12.1%) and many orders.
- **Price (H3).** The price has only a very weak linear relation with the score, so delivery is a better place to act.
- **Quality, not only volume (H4).** High sales do not mean a better service, so sellers should be promoted by their score and late orders too. The Bronze sellers make 34.3% of the sales: helping the big ones to reduce their late orders would improve the service on a large part of the sales.

**Limitations**

- Correlation is not causation: the results show relations, not causes.
- August 2018 is incomplete: its last days are only partly recorded.
- States with few orders (for example RR, 40 deliveries) give percentages that are not reliable.
- The data are from 2017–2018, so they describe the marketplace in those years, not today.
