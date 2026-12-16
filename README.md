# Olist Marketplace Health Check

Final project for the Python and SQL course.

**Research question:** How healthy is the Olist marketplace in terms of sales, deliveries, customer satisfaction and sellers? In particular, is a late delivery related to a lower review score?

**Main results** (orders from January 2017 to August 2018):

- **Late deliveries go with low scores.** The mean review score is 4.31 for early orders, 2.72 for orders up to 7 days late and 1.70 for orders more than 7 days late. This is a relation, not a proof of cause.
- **Delays depend on the state.** 6.8% of the delivered orders are late, but the percentage goes from 4.5% in São Paulo (SP) to 21.5% in Alagoas (AL).
- **Sales grew in 2017 and then stayed stable.** The total sales value is 13.45 million BRL. Monthly sales went from 120 thousand BRL in January 2017 to 1.0 million in November 2017, and stayed between 838 and 994 thousand in 2018.
- **Few big sellers have a very good service.** Only 43 of the 3,029 sellers are in the Gold tier and they make 3.1% of the sales, while Bronze sellers make 34.3%.

Sales value (or revenue) means the sum of the item prices, without freight. It is the value sold by the sellers on the marketplace, not Olist's own revenue.

## a) Dataset

**Name:** Brazilian E-Commerce Public Dataset by Olist

**Link:** https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce

The dataset contains about 100,000 real orders made on the Olist marketplace in Brazil between September 2016 and October 2018. It has 9 CSV files: orders, order items, payments, reviews, products, customers, sellers, geolocation, and the translation of the category names into English.

**Where to put the files:** download the dataset from Kaggle, unzip it and put the 9 original CSV files in the folder `data/raw/`, without changing their names. Create the folder if it does not exist: it is not in the repository because the files are large.

The cleaned files are already in `data/processed/`. To see only the app, you do not need the original files: do steps 1 and 8 below.

## b) Execution order

Run all the commands from the main folder of the project. The project was made with Python 3.12.

1. Create the environment and install the packages:
   ```
   python3.12 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
   On Windows, use `py -3.12 -m venv .venv` and `.venv\Scripts\activate` for the first two commands.
2. Clean the original data (it needs the files in `data/raw/`):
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
7. Check that SQL, pandas and the app give the same numbers:
   ```
   python scripts/04_sql_check.py
   ```
8. Start the app:
   ```
   streamlit run app.py
   ```

## c) File descriptions

Files with a number are steps to run in order. The other files in `scripts/` contain functions used by the other files.

| File | Description |
|---|---|
| `scripts/01_cleaning.py` | Cleans the 9 original CSV files and saves the results in `data/processed/`. |
| `scripts/02_eda.ipynb` | Explores the data with pandas and does the matrix operations with NumPy. |
| `scripts/03_plots.ipynb` | Shows the main results with 8 charts and a short comment for each one. |
| `scripts/04_sql_check.py` | Runs the SQL queries and checks that SQL, pandas and the app give the same numbers. |
| `scripts/business_logic.py` | Contains the rules of the project (delivery classes, seller tiers) and creates `seller_scorecard.csv`. |
| `scripts/sql_setup.py` | Creates the tables of the SQLite database and fills them with the cleaned CSV files. |
| `scripts/sql_queries.py` | Contains the SQL queries, including the ones with the filters of the app. |
| `app.py` | Streamlit app with filters, metrics, charts and tables. |

More details about the choices made in the project are in `docs/notes.md`.

## d) Streamlit app

**Online version:** APP_LINK_HERE

**On your computer:** after step 1 of the execution order, run this command from the main folder of the project:

```
streamlit run app.py
```

The app opens in the browser. At the first start it builds the database from the files in `data/processed/`, if it does not exist yet.

The filters in the sidebar are the months, the customer states and the product category. The app has four tabs: Overview, Sales, Delivery & satisfaction, and Sellers.
