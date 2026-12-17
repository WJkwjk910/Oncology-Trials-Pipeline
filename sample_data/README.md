# Sample data

- `raw/`: the header and first 20 rows of each of the 8 AACT tables the pipeline reads (Dec 7, 2026 snapshot).
  The full dataset (about 2.4 GB) is not included; see the main README for the download link.
- `gold/`: the 5 Gold analytics tables produced by GoldJob from the full dataset. These are the inputs to
  `visualization/make_charts.py`.
- `pipeline/`: the data quality results from Bronze and Silver, and the Silver row counts at each filtering step.
  The dashboard's "How it works" tab reads these.
- `trials/`: one row per Silver cancer trial (80,652), with stop reasons categorized. The dashboard's
  "Trial browser" tab reads this file.
