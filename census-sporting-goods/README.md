# US Sporting Goods Store Sales (Census data)

**Finding:** US sporting goods stores sold **$62.3B in the 12 months to September 2026**. The 2020-21 boom never fully went away: the last full year (2025) was **38% above 2019** in dollars (not adjusted for inflation), even though sales have been flat since 2021. 2026 is running **7.8% ahead** of the same months of 2025. December is about **1.5x an average month**, and January and February are the slowest (about 0.76x).

Real data · SQL (SQLite) · Python · Power BI

## The data

US Census Bureau, Monthly Retail Trade Survey, **NAICS 45111 Sporting Goods Stores**, millions of dollars, not seasonally adjusted. 417 months, January 1992 to September 2026. Downloaded from FRED (series [MRTSSM45111USN](https://fred.stlouisfed.org/series/MRTSSM45111USN)), which republishes the Census numbers.

`data/sporting_goods_monthly.csv` has two columns: `month` (first day of the month) and `sales_musd`.

## What it does

1. **`get_data.py`** downloads the latest numbers from FRED into the CSV. Run it when Census publishes a new month.
2. **`analysis.sql`** answers five questions in plain SQL:
   - *Yearly sales:* full-year totals and growth (window function `LAG`).
   - *Year to date:* this year so far vs the same months last year.
   - *Seasonality:* how each month compares to an average month (window function `AVG ... OVER (PARTITION BY year)`).
   - *Trailing 12 months:* a rolling 12-month total that hides the seasons so the trend shows.
   - *Pandemic boom:* every year since 2019 compared with 2019.
3. **`run_queries.py`** loads the CSV into SQLite, runs every query, prints the results, and checks them.
4. **`powerbi/SportingGoodsTrends.pbip`** is the Power BI report: an Overview page and a Monthly detail page, with a Year slicer. Its measures give the same numbers as the SQL.

## Run it

```bash
pip install pandas
python get_data.py      # optional: refresh the CSV from FRED
python run_queries.py   # prints results, runs the checks
```

Then open `powerbi/SportingGoodsTrends.pbip` in Power BI Desktop and click **Refresh**. The report loads the CSV from this GitHub repo, so it works on any computer.

Built by Anthony Granados.
