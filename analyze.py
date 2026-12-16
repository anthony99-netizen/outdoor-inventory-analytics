"""Load the CSVs into SQLite, run analysis.sql, compute reorder points, build the dashboard.

Run:  python generate_data.py && python analyze.py
Out:  docs/index.html (the dashboard, works offline or on GitHub Pages)
"""
import json, math, re, sqlite3
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).parent
db = sqlite3.connect(":memory:")
for t in ["products", "suppliers", "sales", "purchase_orders", "inventory_daily"]:
    pd.read_csv(ROOT / "data" / f"{t}.csv").to_sql(t, db, index=False)

sql = (ROOT / "analysis.sql").read_text()
q = {m[0]: pd.read_sql(m[1], db) for m in re.findall(r"-- name: (\w+)\n(.*?);", sql, re.S)}

# Reorder point per SKU = expected demand during the REAL lead time + safety stock.
# Safety stock covers swings in both demand and lead time at a 95% service level (z = 1.65):
#   SS = z * sqrt(LT * sd_demand^2 + demand^2 * sd_LT^2)
Z = 1.65
po = pd.read_sql("""SELECT supplier_id, julianday(received_date) - julianday(order_date) AS lt
                    FROM purchase_orders WHERE received_date IS NOT NULL""", db)
lt = po.groupby("supplier_id").lt.agg(["mean", "std"])
recent = pd.read_sql("""SELECT i.sku, COALESCE(s.units, 0) AS units FROM inventory_daily i
                        LEFT JOIN sales s USING (sku, date)
                        WHERE i.date > date((SELECT MAX(date) FROM inventory_daily), '-365 days')
                          AND i.on_hand > 0""", db)  # in-stock days only, or stockouts drag demand down
dem = recent.groupby("sku").units.agg(["mean", "std"])
prod = pd.read_sql("""SELECT p.*, s.supplier, s.quoted_lead_days,
                      (SELECT COALESCE(SUM(qty), 0) FROM purchase_orders o
                       WHERE o.sku = p.sku AND o.received_date IS NULL) AS on_order
                      FROM products p JOIN suppliers s USING (supplier_id)""", db).set_index("sku")

rop = []
for sku, p in prod.iterrows():
    d, sd = dem.loc[sku]
    L, sl = lt.loc[p.supplier_id]
    ss = Z * math.sqrt(L * sd**2 + d**2 * sl**2)
    rop.append(dict(sku=sku, product=p["product"], category=p.category, supplier=p.supplier,
                    on_hand=int(p.on_hand), on_order=int(p.on_order), avg_daily=round(d, 2),
                    old_rop=round(d * (p.quoted_lead_days + 7)),  # the brand's current rule
                    new_rop=round(d * L + ss), safety_stock=round(ss),
                    weeks_of_supply=round(p.on_hand / d / 7, 1) if d else None))
rop = pd.DataFrame(rop)
rop["reorder_now"] = rop.on_hand + rop.on_order <= rop.new_rop  # stock already on a boat counts

# Demand forecast by category, weekly. Sales stop when stock hits zero, so sales understate demand.
# First "un-censor": on a stockout day, demand = that SKU's average in-stock sales for the month (or what sold, if more).
# Model: demand(week) = demand(same week 52 weeks ago) x growth (last 13 weeks vs the same 13 a year before).
# Scored on the last 13 weeks held out, against a 4-week moving average baseline.
daily = pd.read_sql("""SELECT i.date, i.sku, p.category, i.on_hand, COALESCE(s.units, 0) AS units
                       FROM inventory_daily i JOIN products p USING (sku) LEFT JOIN sales s USING (sku, date)""", db,
                    parse_dates=["date"])
daily["month"] = daily.date.dt.to_period("M")
instock_avg = daily[daily.on_hand > 0].groupby(["sku", "month"]).units.mean()
daily["demand"] = daily.units.astype(float)
out = daily.on_hand == 0
daily.loc[out, "demand"] = [max(u, instock_avg.get((k, m), daily[daily.sku == k].units.mean()))  # a sellout day still sold u
                            for k, m, u in zip(daily.sku[out], daily.month[out], daily.units[out])]
wk = daily.assign(week=daily.date - pd.to_timedelta(daily.date.dt.dayofweek, unit="D"))  # Monday of each week
wk = wk.groupby(["week", "category"])[["demand", "units"]].sum().unstack()
dem, sold = wk["demand"].iloc[1:-1], wk["units"].iloc[1:-1]  # drop the partial first and last weeks
H = 13
train, test = dem.iloc[:-H], dem.iloc[-H:]
growth = train.iloc[-H:].sum() / dem.shift(52).iloc[len(train) - H:len(train)].sum()
fcst = dem.shift(52).iloc[-H:] * growth
base = train.iloc[-4:].mean()
wape = lambda f: float((f - test).abs().sum().sum() / test.sum().sum())
fc_acc = dict(model_wape=round(wape(fcst), 3), baseline_wape=round(wape(pd.DataFrame([base] * H, index=test.index)), 3),
              by_category={c: round(float((fcst[c] - test[c]).abs().sum() / test[c].sum()), 3) for c in dem.columns},
              hidden_demand=round(float(dem.sum().sum() / sold.sum().sum() - 1), 3))
# Next 13 weeks from the end of the data, same method, growth from the latest 13 weeks
g_now = dem.iloc[-H:].sum() / dem.shift(52).iloc[-H:].sum()
ahead_idx = pd.date_range(dem.index[-1] + pd.Timedelta(days=7), periods=H, freq="7D")
ahead = pd.DataFrame({c: [dem[c].get(d - pd.Timedelta(weeks=52), float("nan")) * g_now[c] for d in ahead_idx] for c in dem.columns}, index=ahead_idx)
cover = rop.groupby("category")[["on_hand", "on_order"]].sum()
cover["forecast_13w"] = ahead.sum().round()
cover["weeks_cover"] = ((cover.on_hand + cover.on_order) / (cover.forecast_13w / H)).round(1)
fc_rows = [dict(week=str(d.date()), category=c, demand=round(dem.at[d, c]), sold=int(sold.at[d, c]),
                forecast=round(fcst.at[d, c]) if d in fcst.index else None) for d in dem.index[-52:] for c in dem.columns] + \
          [dict(week=str(d.date()), category=c, demand=None, sold=None, forecast=round(ahead.at[d, c])) for d in ahead_idx for c in dem.columns]
pd.DataFrame(fc_rows).to_csv(ROOT / "data" / "demand_forecast.csv", index=False)
assert fc_acc["model_wape"] < fc_acc["baseline_wape"], "forecast must beat the moving-average baseline"
assert (dem.values >= sold.values - 1e-9).all(), "demand can't be below what sold"

# Self-checks: if any of these fail, a query or formula is wrong.
abc = q["abc"]
assert abs(abc.cum_share.iloc[-1] - 1) < 1e-3, "ABC shares must end at 100%"
assert abc.abc_class.iloc[0] == "A" and abc.abc_class.iloc[-1] == "C"
assert (rop.new_rop > 0).all() and (rop.safety_stock >= 0).all()
total = pd.read_sql("SELECT SUM(units * price) AS r FROM sales JOIN products USING (sku)", db).r[0]
assert abs(q["monthly_revenue"].revenue.sum() - total) < 100, "monthly totals must add up to all sales"

so, sup = q["stockouts"], q["supplier_performance"]
worst = sup.iloc[0]
kpi = dict(
    revenue=int(q["monthly_revenue"].revenue.sum()),
    lost_revenue=int(so.lost_revenue.sum()),
    stockout_days=int(so.stockout_days.sum()),
    a_skus=int((abc.abc_class == "A").sum()), skus=len(abc),
    reorder_now=int(rop.reorder_now.sum()),
    worst_supplier=worst.supplier, worst_on_time=float(worst.on_time_pct),
    worst_quoted=int(worst.quoted_lead_days), worst_actual=float(worst.actual_lead_days),
    packs_lost=int(so[so.category == "Packs"].lost_revenue.sum()),
)
data = dict(kpi=kpi, **{k: v.to_dict("records") for k, v in q.items()}, reorder=rop.to_dict("records"),
            forecast=fc_rows, fc_acc=fc_acc, cover=cover.reset_index().to_dict("records"))

# Power BI reads this file for its Reorder plan page (powerbi/ folder).
rop.merge(abc[["sku", "abc_class"]], on="sku").to_csv(ROOT / "data" / "reorder_plan.csv", index=False)

(ROOT / "docs").mkdir(exist_ok=True)
html = (ROOT / "dashboard_template.html").read_text().replace("/*DATA*/null", json.dumps(data))
(ROOT / "docs" / "index.html").write_text(html)

print(f"Revenue ${kpi['revenue']:,} | lost to stockouts ${kpi['lost_revenue']:,} "
      f"({kpi['lost_revenue']/kpi['revenue']:.1%}) | packs ${kpi['packs_lost']:,}")
print(sup.to_string(index=False))
print(so.head(8).to_string(index=False))
print(rop.sort_values("new_rop", ascending=False).head(8).to_string(index=False))
print("Forecast accuracy (WAPE):", fc_acc)
print(cover.to_string())
