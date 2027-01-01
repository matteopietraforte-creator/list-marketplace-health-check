# Olist Marketplace Health Check

Final project for the Python and SQL course.

**Research question:** Is a late delivery related to a lower review score on the Olist marketplace, and do the delays and the quality of the sellers change across the marketplace?

**Hypotheses** (orders from January 2017 to August 2018):

- **H1:** Late orders have lower review scores.
- **H2:** The share of late deliveries changes a lot between states.
- **H3:** Sellers with higher sales do not have better review scores.

**Main results**

- Sales are 13,449,529.68 BRL from 97,905 orders. 96,204 orders were delivered and 6,532 of them were late (6.8%). The mean review score is 4.16.
- H1: mean score 4.29 for orders that are not late and 2.27 for late orders (2.02 points). **Supported.**
- H2: from 2.8% late deliveries in Amazonas (AM) to 21.5% in Alagoas (AL), among the 24 states with at least 100 deliveries (18.7 points). **Supported.**
- H3: correlation between sales and mean score r = -0.03 (1,258 sellers with at least 10 orders). **Supported.**
- Seller tiers: New 1,771, Silver 730, Bronze 485, Gold 43.

The thresholds (H1 at least 1 point, H2 at least 10 points, H3 r below 0.1) are practical choices, not statistical tests. Sales means the sum of the item prices, without freight.

## Dataset

Brazilian E-Commerce Public Dataset by Olist: https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce

GitHub repository: https://github.com/matteopietraforte-creator/list-marketplace-health-check

There are two cases:

- **With the cloned repository:** the cleaned files are already in `data/processed/`, so step 2 (cleaning) can be skipped.
- **With only the code** (README.md, requirements.txt, app.py and `scripts/`): create the folder `data/raw/`, put in it the CSV files downloaded from Kaggle, without changing their names, and do all the steps.

## Execution order

Run the commands from the main folder of the project (Python 3.12).

1. Create the environment:
   ```
   python3.12 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. `python scripts/cleaning.py` cleans the original files.
3. `python scripts/business_logic.py` creates `seller_scorecard.csv` with the tier of each seller.
4. `python scripts/database.py` builds the SQLite database `data/olist.db` (delete it first to build it again).
5. Open `scripts/analysis.ipynb`, choose the `.venv` environment and click "Run All".
6. `streamlit run app.py` starts the app.

## Files

| File | Description |
|---|---|
| `scripts/cleaning.py` | Cleans the original CSV files and saves only the columns used in `data/processed/`. |
| `scripts/business_logic.py` | Rules of the project: delivery classes, seller scorecard and tiers. |
| `scripts/database.py` | Creates the SQLite tables with primary and foreign keys and fills them. |
| `scripts/queries.py` | SQL queries of the analysis and of the app. |
| `scripts/analysis.ipynb` | Statistics, outliers, NumPy operations, SQL queries, 7 charts, a correlation heatmap and the test of the hypotheses. |
| `app.py` | Streamlit app with filters, metrics, charts and conclusions. |

## Streamlit app

Online: https://olist-marketplace-health-check.streamlit.app

On your computer: with the cloned repository, do step 1 and run `streamlit run app.py`. With only the code files, do all the steps first. The app builds the database if it does not exist. The sidebar has the first and last month, the customer states and a slider for the number of sellers in the table. The tabs are Deliveries (H1, H2), Sellers (H3) and Conclusions.

## Conclusions and limitations

Among the variables analysed, late deliveries have the strongest relation with low review scores. The share of late deliveries is much higher in some states, mostly in the North-East. The sellers with the highest sales do not have better scores (none of the top 10 is Gold). For sellers, the score is related to late orders (r = -0.51) and not to sales.

Recommendations:

- Reduce the late deliveries first, especially the long ones.
- Review the estimated delivery dates in the states with the highest shares (AL, MA) and in RJ, which has a high share and many orders.
- Promote sellers by their score and late orders, not only by their sales.

Limitations: the results show relations, not causes. The last days of August 2018 are only partly recorded, states with few orders give less reliable percentages, and the data describe the marketplace in 2017 and 2018.
