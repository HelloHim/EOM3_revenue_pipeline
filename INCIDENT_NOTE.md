# Incident note: store revenue pipeline

**Your name:** Elohim
**Date:** 3 December 2026

## Summary

The store revenue report was wrong in six different ways. Figures doubled on every rerun, no targets showed up, April lost its last day and payments for unreturned rentals were dropped. The dashboard stopped at March too. All six faults are fixed now, and the report shows 6 rows, each with a target, totalling £60,797.86 from 14,414 payments, which matches the till system. Running the pipeline again gives the same result.

## Faults found

### Fault 1

- **Symptom:** Operations said every figure doubled after the 07:30 rerun.
- **Root cause:** `load_table` in `pipeline/load.py` wrote with `if_exists="append"`, so every run added its rows on top of the rows from the run before.
- **Fix:** Changed it to `if_exists="replace"`, so each run swaps the table for a fresh copy.
- **Prevention:** Keep loads safe to rerun, and keep the totals check at the end of the pipeline, because it shows False as soon as the table is doubled. A test that loads the same report twice and checks the totals would catch it too.

### Fault 2

- **Symptom:** Finance said the report didn't show a single target.
- **Root cause:** `clean_targets` in `pipeline/transform.py` used `pd.to_datetime` without a format. Finance writes dates day first, so pandas read 01/03/2007 as 3 January. The February, March and April targets never matched any month in the report.
- **Fix:** Added `format="%d/%m/%Y"` so the dates are read day first.
- **Prevention:** `test_clean_targets_reads_dates_day_first` checks that 01/03/2007 becomes March. Always give the date format, so a different layout in the file fails loudly instead of quietly giving wrong dates. A check that every report row has a target would also have caught it.

### Fault 3

- **Symptom:** Finance said the report didn't show a single target (the same message as fault 2). Fault 2 hid this one: once the dates were fixed, the rows for `store 2` and `STORE-02` still had no target.
- **Root cause:** The pattern `Store (\d)` in `clean_targets` is case sensitive and needs a space. Finance also typed `store 2` and `STORE-02`, so those rows got no store number and matched nothing.
- **Fix:** The code now takes the digits out of the store name with `(\d+)`, so `Store 2`, `store 2` and `STORE-02` all give store 2.
- **Prevention:** `test_clean_targets_reads_every_store_format` tests all three spellings. A check that no store_id is empty after cleaning would catch a new spelling straight away.

### Fault 4

- **Symptom:** Finance said they resubmitted store 2's April target on 10 April and the later one should replace the earlier one. Once targets matched, store 2 April appeared twice, with 13,500 and 14,500, and the totals were inflated.
- **Root cause:** `clean_targets` never used the `submitted` column, so both April rows for store 2 stayed in. The merge then matched revenue to both of them and duplicated the row.
- **Fix:** `clean_targets` now sorts by `submitted` and keeps only the latest row for each store and month.
- **Prevention:** `test_clean_targets_keeps_only_the_latest_submission` checks that the later target wins. A check that the report has exactly one row per store and month (6 rows here) would catch any duplicate.

### Fault 5

- **Symptom:** The Store 1 manager said April was about £3,000 below what their tills recorded.
- **Root cause:** `PAYMENTS_SQL` in `pipeline/extract.py` used `payment_date <= :end`, with `:end` set to `2007-04-30`. A date on its own means midnight at the start of the day, so every payment made during 30 April was left out. The offline CSV branch had the same mistake.
- **Fix:** The query now stops before the start of the day after the end date (`payment_date < :day_after_end`), and the CSV branch does the same.
- **Prevention:** A test with a payment late on the last day of the period would catch it, and so does the totals check against the source. And an end date should always mean the whole day, never midnight.

### Fault 6

- **Symptom:** Customer services said the report showed no payments for unreturned rentals in any month, although a film rented from store 2 in March never came back.
- **Root cause:** `clean_payments` in `pipeline/transform.py` called `dropna()`, which removes any row with an empty column. An unreturned rental has no return date, so its payment was removed before it could be counted.
- **Fix:** It now uses `dropna(subset=["payment_id", "amount", "payment_date", "store_id"])`, so an empty return date no longer removes a payment.
- **Prevention:** `test_clean_payments_keeps_unreturned_rentals` checks that a payment with no return date is kept and flagged. Only drop rows for columns that must have a value, and say which ones.

### Stretch fault

- **Symptom:** The Store 2 manager said the dashboard still stopped at March.
- **Root cause:** `app.py` read a saved file, `data/snapshot/store_monthly_revenue.csv`, which stops at March, instead of the table the pipeline loads.
- **Fix:** `app.py` now reads the loaded table from the database.
- **Prevention:** A dashboard should read the table the pipeline loads, not a copy of it. After each run, check that the latest month on the dashboard matches the table.

## Checks after the fixes

```
Connected to PostgreSQL.
Extracted 14414 payments and 7 target rows
 store_id      month  revenue  payments  unreturned  target_gbp  pct_of_target
        1 2007-02-01  4136.19       981           0        4000          103.4
        2 2007-02-01  4215.65      1035           0        4100          102.8
        1 2007-03-01 11826.23      2777           0       12000           98.6
        2 2007-03-01 12060.33      2867           1       11800          102.2
        1 2007-04-01 14423.39      3361           0       14000          103.0
        2 2007-04-01 14136.07      3393           0       14500           97.5
Loaded 6 rows into en_store_monthly_revenue
Loaded: £60,797.86 from 14,414 payments
Source: £60,797.86 from 14,414 payments
Totals match the source: True

8 passed in 0.60s
```

## Anything still open

- The totals check compares two decimal numbers with `==`. Both are rounded to 2 decimal places, so it works today, but a tiny rounding difference could still trigger a false alarm. A small tolerance would be safer.
- The totals check only compares revenue and payment count. It doesn't check that there are 6 rows or that every row has a target, so a missing target would pass unnoticed. I'd add those checks.
- `if_exists="replace"` drops and recreates the table on every run. If the business later adds permissions or indexes to the table, each run would remove them. I'd ask the business whether they plan to.
- The payments query uses inner joins to the rental and inventory tables. A payment with no matching rental would be dropped silently. It isn't happening now, since the loaded count matches the source, but the totals check is the only protection.
