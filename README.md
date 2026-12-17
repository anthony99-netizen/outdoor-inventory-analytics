# Outdoor Inventory Analytics

**Finding** (first run, data through Nov 30, 2026)**:** a 25-SKU outdoor brand lost an estimated **$301K in sales (9.7% of revenue)** to stockouts over two years, and **85% of it ($254K) was packs** from one supplier that delivers in 88 days against a 75-day quote (17% on time). Rebuilding reorder points on actual lead times raises pack reorder points by about 38% and flags 4 SKUs to order now. A weekly demand forecast that corrects for stockouts plans with **12.9% error vs 28.9%** for a simple moving average.

**[Live dashboard](https://anthony99-netizen.github.io/outdoor-inventory-analytics/)** · Python (pandas) · SQL (SQLite) · Power BI · HTML/SVG · GitHub Actions

**It runs every week on its own.** Each Monday a GitHub Action adds last week's data, runs 12 data quality checks, reruns the analysis, and republishes the dashboard and the CSVs behind the Power BI report. Every run is logged in [`data/run_log.csv`](data/run_log.csv), so the numbers on the live dashboard move week to week while the finding above stays as the first-run baseline.

**Also in this repo:** [US sporting goods store sales](census-sporting-goods/), the same SQL + Power BI workflow on real US Census data.

![dashboard](docs/screenshot.png)

## What it does

1. **`generate_data.py`** builds two years of daily sales, nightly stock snapshots, and purchase orders for a fictional brand (packs, bags, apparel, accessories; four suppliers). It uses a fixed random seed, so anyone who runs it gets the same numbers. Demand has real-world shape: seasonality by category, weekend lift, a Black Friday spike, and a long tail of slow sellers. Sales are capped by stock on hand, so stockouts appear the way they do in a real WMS export: as zero-sales days.
2. **`analysis.sql`** answers four questions in plain SQL:
   - *Seasonality:* revenue by category by month.
   - *ABC analysis:* which SKUs make up 80% / 15% / 5% of revenue (window functions).
   - *Stockouts:* days at zero stock per SKU and the revenue lost on those days.
   - *Supplier performance:* quoted vs actual lead time, on-time rate, worst miss.
3. **`analyze.py`** runs the data checks, loads the CSVs into SQLite, runs the SQL, computes a new reorder point per SKU, runs self-checks, writes the dashboard to `docs/index.html`, and saves the reorder plan to `data/reorder_plan.csv`.
4. **Demand forecast** (in `analyze.py`): sales stop at zero stock, so it first rebuilds true demand (stockout days get the SKU's in-stock average for that month: +6.6% demand the sales data hides). Then weekly demand by category = same week last year x recent growth. It is scored on 13 held-out weeks with WAPE (12.9%, vs 28.9% for a 4-week moving average), run 13 weeks ahead, and compared to stock on hand + on order as weeks of cover. Output: `data/demand_forecast.csv`.
5. **Inventory health** (in `analyze.py`): running out is one failure, carrying too much is the other. In-stock rate (share of SKU-days with stock), inventory turns (cost of goods sold / average stock at cost), stock value at cost, and a status per SKU: Out of stock, Order now, Overstock (over 26 weeks of supply) or OK.
6. **`powerbi/OutdoorInventory.pbip`** is the same analysis as a Power BI report with four pages: Inventory overview, Reorder plan, Inventory health, and Forecast. The model has a DAX date table (`Calendar`, marked as the date table) for time intelligence: revenue vs the same period last year, rolling 13 weeks, and in-stock rate by month. Open it in Power BI Desktop and click **Refresh**; it loads the CSVs from this GitHub repo, so each refresh picks up the latest weekly run.

## The weekly workflow

| Step | File | What it does |
|---|---|---|
| 1. Get the new week | `update_data.py` | Appends every day up to last Sunday: sales, nightly stock, purchase orders (here a simulated ERP export; in a real job, a query or a download). History is never rewritten. |
| 2. Check the data | `checks.py` | 12 checks: expected columns, no blanks or duplicates, every SKU and supplier exists, no negative stock, no gaps in the daily snapshots, PO dates in order, and stock reconciles every day (yesterday - sold + received = today). One failure stops the run. |
| 3. Analyze | `analyze.py` + `analysis.sql` | Same SQL and Python every week: ABC, lost sales, supplier scorecard, reorder points, forecast, inventory health. |
| 4. Publish and log | `run.py`, `.github/workflows/weekly-refresh.yml` | Commits the new data and dashboard, adds a row to `data/run_log.csv`, and GitHub Pages republishes. |

**Runbook**

1. Nothing to do on a normal Monday: the Action runs at 6 AM Denver time. To run it early, open the **Actions** tab, pick **Weekly refresh**, and click **Run workflow**.
2. If a run fails, GitHub emails the repo owner. Open the run log: a failed data check names the rule that broke (for example "Stock reconciles every day"). Fix the source data, then run it again.
3. To run it on your own computer: `pip install -r requirements.txt`, then `python run.py`.
4. After a run, click **Refresh** in Power BI Desktop to pull the new CSVs.
5. `python test_pipeline.py` checks the pipeline itself: two weekly updates must equal one two-week update, and a file with a missing sale must fail the stock check.

## The reorder point math

The brand reordered at *average demand x (quoted lead time + 7 days)*. That breaks when a supplier is late and when demand swings. The rebuilt rule:

```
reorder point = avg daily demand x actual lead time + safety stock
safety stock  = z x sqrt( lead time x demand_sd^2  +  demand^2 x lead_time_sd^2 )      z = 1.65 (95% service level)
```

Demand is measured on in-stock days only, because counting stockout days as "zero demand" would understate how much the product actually sells.

## Run it

```bash
pip install -r requirements.txt
python generate_data.py   # rebuilds the first two years (Dec 2024 to Nov 2026) from scratch
python run.py             # adds every week since, checks the data, writes docs/index.html
```

## Recommendations (from the dashboard)

1. Plan packs on the real 88-day lead time; raise pack reorder points ~38%.
2. Put the pack supplier on a scorecard and quote a second source for the top pack SKUs.
3. Review the 14 A-class SKUs weekly; run C items leaner to fund pack inventory.
4. Order the flagged SKUs now (4 at the first run; the live dashboard has this week's list), ahead of the spring ramp.

*The brand and data are simulated. The methods (ABC, lost-sales estimation, lead-time variance, safety stock) are the ones used on real ERP/WMS data.*

Built by Anthony Granados.
