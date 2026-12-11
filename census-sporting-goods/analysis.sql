-- Each query is named with "-- name: x" so run_queries.py can run them one by one.
-- Table: sales (month TEXT 'YYYY-MM-01', sales_musd = sales in millions of dollars), loaded from data/sporting_goods_monthly.csv
-- Source: US Census Bureau Monthly Retail Trade Survey, NAICS 45111 Sporting Goods Stores, not seasonally adjusted (FRED series MRTSSM45111USN).

-- name: yearly_sales
-- Full-year sales and growth vs the year before. Only years with all 12 months, so growth is apples to apples.
WITH y AS (
  SELECT CAST(substr(month, 1, 4) AS INT) AS year, SUM(sales_musd) AS sales, COUNT(*) AS months
  FROM sales GROUP BY year
)
SELECT year, sales,
       ROUND(100.0 * (sales * 1.0 / LAG(sales) OVER (ORDER BY year) - 1), 1) AS growth_pct
FROM y WHERE months = 12
ORDER BY year;

-- name: ytd_vs_last_year
-- This year so far vs the same months last year (the latest year is not complete yet).
WITH last AS (SELECT MAX(month) AS m FROM sales),
p AS (
  SELECT CAST(substr(m, 1, 4) AS INT) AS yr, CAST(substr(m, 6, 2) AS INT) AS mo FROM last
)
SELECT p.yr AS year, p.mo AS through_month,
       SUM(CASE WHEN CAST(substr(month, 1, 4) AS INT) = p.yr     THEN sales_musd END) AS ytd_sales,
       SUM(CASE WHEN CAST(substr(month, 1, 4) AS INT) = p.yr - 1 THEN sales_musd END) AS same_months_last_year,
       ROUND(100.0 * (SUM(CASE WHEN CAST(substr(month, 1, 4) AS INT) = p.yr THEN sales_musd END) * 1.0
                    / SUM(CASE WHEN CAST(substr(month, 1, 4) AS INT) = p.yr - 1 THEN sales_musd END) - 1), 1) AS growth_pct
FROM sales, p
WHERE CAST(substr(month, 6, 2) AS INT) <= p.mo
GROUP BY p.yr, p.mo;

-- name: seasonality
-- Seasonal index: each month's sales divided by that year's average month, then averaged over all full years.
-- 1.00 = an average month. Dividing by the same year's average removes long-term growth from the comparison.
WITH full_years AS (
  SELECT substr(month, 1, 4) AS year FROM sales GROUP BY year HAVING COUNT(*) = 12
), ratio AS (
  SELECT CAST(substr(month, 6, 2) AS INT) AS month_num,
         sales_musd * 1.0 / AVG(sales_musd) OVER (PARTITION BY substr(month, 1, 4)) AS r
  FROM sales WHERE substr(month, 1, 4) IN (SELECT year FROM full_years)
)
SELECT month_num, ROUND(AVG(r), 3) AS seasonal_index
FROM ratio GROUP BY month_num ORDER BY month_num;

-- name: trailing_12
-- Trailing 12-month sales: the sum of the latest 12 months at each point. Smooths out the seasons so the trend shows.
SELECT month,
       SUM(sales_musd) OVER (ORDER BY month ROWS BETWEEN 11 PRECEDING AND CURRENT ROW) AS t12_sales,
       COUNT(*) OVER (ORDER BY month ROWS BETWEEN 11 PRECEDING AND CURRENT ROW) AS months_in_window
FROM sales
ORDER BY month;

-- name: pandemic_boom
-- How big was the 2020-21 outdoor and fitness boom, and how much of it stuck? Every full year vs 2019.
WITH y AS (
  SELECT CAST(substr(month, 1, 4) AS INT) AS year, SUM(sales_musd) AS sales, COUNT(*) AS months
  FROM sales GROUP BY year
)
SELECT year, sales, ROUND(100.0 * (sales * 1.0 / (SELECT sales FROM y WHERE year = 2019) - 1), 1) AS vs_2019_pct
FROM y WHERE year >= 2019 AND months = 12
ORDER BY year;
