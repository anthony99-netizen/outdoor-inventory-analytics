-- Each query is named with "-- name: x" so analyze.py can run them one by one.
-- Tables: products, suppliers, sales, purchase_orders, inventory_daily (loaded from data/*.csv)

-- name: monthly_revenue
-- Revenue by category by month: shows seasonality (packs peak in summer, apparel in winter).
SELECT substr(s.date, 1, 7) AS month, p.category, ROUND(SUM(s.units * p.price)) AS revenue
FROM sales s JOIN products p USING (sku)
GROUP BY month, p.category
ORDER BY month, p.category;

-- name: abc
-- ABC analysis: rank SKUs by revenue. A = top 80% of revenue, B = next 15%, C = last 5%.
-- A items get the tightest stock control because a stockout there costs the most.
WITH rev AS (
  SELECT p.sku, p.product, p.category, SUM(s.units * p.price) AS revenue
  FROM sales s JOIN products p USING (sku) GROUP BY p.sku
), ranked AS (
  SELECT *, SUM(revenue) OVER (ORDER BY revenue DESC) * 1.0 / SUM(revenue) OVER () AS cum_share
  FROM rev
)
SELECT sku, product, category, ROUND(revenue) AS revenue, ROUND(cum_share, 3) AS cum_share,
       CASE WHEN cum_share - revenue * 1.0 / (SELECT SUM(revenue) FROM rev) < 0.80 THEN 'A'
            WHEN cum_share - revenue * 1.0 / (SELECT SUM(revenue) FROM rev) < 0.95 THEN 'B'
            ELSE 'C' END AS abc_class
FROM ranked ORDER BY revenue DESC;

-- name: stockouts
-- Days each SKU ended with zero stock, and the revenue lost on those days.
-- Lost revenue = stockout days x average units/day on in-stock days x price (a standard estimate).
WITH daily AS (
  SELECT i.sku, i.date, i.on_hand, COALESCE(s.units, 0) AS units
  FROM inventory_daily i LEFT JOIN sales s USING (sku, date)
), per_sku AS (
  SELECT sku,
         SUM(on_hand = 0) AS stockout_days,
         AVG(CASE WHEN on_hand > 0 THEN units END) AS avg_units_in_stock
  FROM daily GROUP BY sku
)
SELECT p.sku, p.product, p.category, x.stockout_days,
       ROUND(x.avg_units_in_stock, 2) AS avg_daily_units,
       ROUND(x.stockout_days * x.avg_units_in_stock * p.price) AS lost_revenue
FROM per_sku x JOIN products p USING (sku)
ORDER BY lost_revenue DESC;

-- name: supplier_performance
-- Quoted vs actual lead time and on-time rate, received POs only.
SELECT s.supplier_id, s.supplier, s.country, s.quoted_lead_days,
       COUNT(*) AS pos_received,
       ROUND(AVG(julianday(o.received_date) - julianday(o.order_date)), 1) AS actual_lead_days,
       ROUND(100.0 * AVG(o.received_date <= o.promised_date), 1) AS on_time_pct,
       MAX(julianday(o.received_date) - julianday(o.promised_date)) AS worst_days_late
FROM purchase_orders o JOIN suppliers s USING (supplier_id)
WHERE o.received_date IS NOT NULL
GROUP BY s.supplier_id
ORDER BY on_time_pct;
