# Project notes

Notes collected during the project, to be used later in the README.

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
