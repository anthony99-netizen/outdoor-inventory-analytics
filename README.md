# Outdoor Inventory Analytics

**Finding:** a 25-SKU outdoor brand lost an estimated **$301K in sales (9.7% of revenue)** to stockouts over two years, and **85% of it ($254K) was packs** from one supplier that delivers in 88 days against a 75-day quote (17% on time). Rebuilding reorder points on actual lead times raises pack reorder points by about 38% and flags 4 SKUs to order now. A weekly demand forecast that corrects for stockouts plans with **12.9% error vs 28.9%** for a simple moving average.

**[Live dashboard](https://anthony99-netizen.github.io/outdoor-inventory-analytics/)** · Python (pandas) · SQL (SQLite) · Power BI · HTML/SVG

**Also in this repo:** [US sporting goods store sales](census-sporting-goods/), the same SQL + Power BI workflow on real US Census data.

![dashboard](docs/screenshot.png)

## What it does

1. **`generate_data.py`** builds two years of daily sales, nightly stock snapshots, and purchase orders for a fictional brand (packs, bags, apparel, accessories; four suppliers). It uses a fixed random seed, so anyone who runs it gets the same numbers. Demand has real-world shape: seasonality by category, weekend lift, a Black Friday spike, and a long tail of slow sellers. Sales are capped by stock on hand, so stockouts appear the way they do in a real WMS export: as zero-sales days.
2. **`analysis.sql`** answers four questions in plain SQL:
   - *Seasonality:* revenue by category by month.
   - *ABC analysis:* which SKUs make up 80% / 15% / 5% of revenue (window functions).
   - *Stockouts:* days at zero stock per SKU and the revenue lost on those days.
   - *Supplier performance:* quoted vs actual lead time, on-time rate, worst miss.
3. **`analyze.py`** loads the CSVs into SQLite, runs the SQL, computes a new reorder point per SKU, runs self-checks, writes the dashboard to `docs/index.html`, and saves the reorder plan to `data/reorder_plan.csv`.
4. **Demand forecast** (in `analyze.py`): sales stop at zero stock, so it first rebuilds true demand (stockout days get the SKU's in-stock average for that month: +6.6% demand the sales data hides). Then weekly demand by category = same week last year x recent growth. It is scored on 13 held-out weeks with WAPE (12.9%, vs 28.9% for a 4-week moving average), run 13 weeks ahead, and compared to stock on hand + on order as weeks of cover. Output: `data/demand_forecast.csv`.
5. **`powerbi/OutdoorInventory.pbip`** is the same analysis as a Power BI report: an Inventory overview page (revenue, lost sales, supplier performance) and a Reorder plan page, with a Category slicer. Open it in Power BI Desktop and click **Refresh**; it loads the CSVs from this GitHub repo.

## The reorder point math

The brand reordered at *average demand x (quoted lead time + 7 days)*. That breaks when a supplier is late and when demand swings. The rebuilt rule:

```
reorder point = avg daily demand x actual lead time + safety stock
safety stock  = z x sqrt( lead time x demand_sd^2  +  demand^2 x lead_time_sd^2 )      z = 1.65 (95% service level)
```

Demand is measured on in-stock days only, because counting stockout days as "zero demand" would understate how much the product actually sells.

## Run it

```bash
pip install pandas
python generate_data.py   # writes data/*.csv
python analyze.py         # prints findings, writes docs/index.html
```

## Recommendations (from the dashboard)

1. Plan packs on the real 88-day lead time; raise pack reorder points ~38%.
2. Put the pack supplier on a scorecard and quote a second source for the top pack SKUs.
3. Review the 14 A-class SKUs weekly; run C items leaner to fund pack inventory.
4. Order the 4 flagged SKUs now, ahead of the spring ramp.

*The brand and data are simulated. The methods (ABC, lost-sales estimation, lead-time variance, safety stock) are the ones used on real ERP/WMS data.*

Built by Anthony Granados.
