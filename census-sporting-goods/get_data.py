"""Download the latest Census sporting goods store sales from FRED and save data/sporting_goods_monthly.csv.

Run:  python get_data.py      (then python run_queries.py, then Refresh in Power BI)
FRED republishes the Census Monthly Retail Trade numbers; series MRTSSM45111USN = NAICS 45111
Sporting Goods Stores, millions of dollars, not seasonally adjusted.
"""
import csv, io, urllib.request
from pathlib import Path

URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=MRTSSM45111USN"
OUT = Path(__file__).parent / "data" / "sporting_goods_monthly.csv"

rows = list(csv.reader(io.StringIO(urllib.request.urlopen(URL, timeout=30).read().decode())))
# FRED's header is "observation_date,MRTSSM45111USN"; it marks a missing month with "."
data = [(d, v) for d, v in rows[1:] if v not in ("", ".")]
assert len(data) > 400 and data[0][0] == "1992-01-01", "unexpected FRED file, check the URL"
with open(OUT, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["month", "sales_musd"])
    w.writerows((d, int(float(v))) for d, v in data)
print(f"Saved {len(data)} months, {data[0][0]} to {data[-1][0]}, to {OUT}")
