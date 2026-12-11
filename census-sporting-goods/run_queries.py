"""Load the Census CSV into SQLite, run every query in analysis.sql, print the results, check them.

Run:  python run_queries.py
"""
import re, sqlite3
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).parent
db = sqlite3.connect(":memory:")
df = pd.read_csv(ROOT / "data" / "sporting_goods_monthly.csv")
df.to_sql("sales", db, index=False)

sql = (ROOT / "analysis.sql").read_text()
q = {m[0]: pd.read_sql(m[1], db) for m in re.findall(r"-- name: (\w+)\n(.*?);", sql, re.S)}

for name, res in q.items():
    print(f"\n== {name}")
    print(res.tail(12).to_string(index=False))

# Self-checks: if any of these fail, a query is wrong or the data file is broken.
assert df.month.is_unique and len(df) == df.month.nunique(), "one row per month"
months = pd.to_datetime(df.month)
assert (months.diff().dropna().dt.days.between(28, 31)).all(), "no gaps between months"
yearly = q["yearly_sales"]
full = df[df.month.str[:4].isin(yearly.year.astype(str))]
assert yearly.sales.sum() == full.sales_musd.sum(), "yearly totals must add up to the monthly rows"
assert abs(q["seasonality"].seasonal_index.mean() - 1) < 0.01, "seasonal index must average 1.00"
t12 = q["trailing_12"]
assert t12.t12_sales.iloc[-1] == df.sales_musd.tail(12).sum(), "trailing 12 must equal the last 12 months"
print("\nAll checks passed.")
