# Project notes

Notes collected during the project, to be used later in the README.

## File naming convention

- **Numbered files** (`01_cleaning.py`, `02_eda.ipynb`, ...) are steps to be **run in order**:
  each one uses the output of the previous ones.
- **Files without a number** (`business_logic.py`) are **modules**: they contain functions that
  other files import (for example `from business_logic import seller_tier`). A Python file whose
  name starts with a digit cannot be imported with a normal `import`, so modules never have a number.
  `business_logic.py` can also be run directly: its examples regenerate
  `data/processed/seller_scorecard.csv` (run it after `01_cleaning.py`).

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
by sales; Silver means close to the average or better; Bronze means below the average.

**Why the "New" tier.** Half of the sellers have 7 orders or fewer. With so few orders, the mean
score and the late rate depend on one or two orders (one order with 5 stars gives a perfect score),
so they are not a reliable evaluation. Before this tier, small sellers were classified as Silver or
Bronze without evidence. Bronze means "poor", so it would be unfair to use it for sellers we cannot
evaluate yet: they get their own tier, "New", and this check comes first.

**Why the median is computed only on sellers with at least 10 orders.** At first the median was
computed on all the sellers (835 BRL). The "New" sellers are many and very small, so they pulled the
median down: 91% of the rated sellers were above it, and the revenue rule of Gold selected almost
nobody out. Computed only on the rated sellers, the median is 3,890 BRL, so "above the median" really
means "in the bigger half of the sellers we can evaluate". With this rule Gold sellers have the
highest median revenue of the four tiers (about 7,000 BRL).

Result (analysis period): New 1,771 sellers, Silver 730, Bronze 485, Gold 43.

**Known limitation.** The quality thresholds are hard to meet for the biggest sellers: with hundreds
of orders, a few late or badly reviewed orders are almost unavoidable. Only 1 of the 50 sellers with
the highest revenue is Gold (32 are Silver, 17 Bronze). The tiers measure **service quality**, not size.

## Known limitations of the data

### City names

The city names of customers and sellers were cleaned in `scripts/01_cleaning.py`:
lowercase, extra spaces removed, the state written after the city removed
(for example `sao paulo - sp`, `sao paulo/sp`, `sao paulo, sp` → `sao paulo`),
and values that are not cities (an e-mail address or only digits) replaced with `unknown`.

Some seller city names are still not perfect:

- `sp` (from `sp / sp`) and `sbc` (from `sbc/sp`) are abbreviations, not city names;
- `andira-pr` keeps the state, because we do not split on `-` without spaces
  (many real city names contain it, for example `ji-parana` or `xangri-la`);
- `são paulo` (with the accent) and `sao paulo` are still two different values;
- `santa barbara d´oeste` and `santa barbara d'oeste` use two different apostrophes.

**Decision:** these values are left as they are, because the geographic analyses
of the project are done by **state** (`customer_state`, `seller_state`), not by city.
The state columns are clean and complete, so these city names do not affect the results.
