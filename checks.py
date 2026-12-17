"""Data quality checks. Run before any analysis: a number built on bad data is worse than no number.

Run:  python checks.py      (analyze.py also runs these first and stops if one fails)
Each check returns how many rows break the rule; 0 means it passed.
"""
import pandas as pd
from pathlib import Path

DATA = Path(__file__).parent / "data"
COLUMNS = {
    "products": ["sku", "product", "category", "supplier_id", "price", "unit_cost", "on_hand"],
    "suppliers": ["supplier_id", "supplier", "country", "quoted_lead_days"],
    "sales": ["date", "sku", "units"],
    "inventory_daily": ["date", "sku", "on_hand"],
    "purchase_orders": ["po_id", "sku", "supplier_id", "order_date", "qty", "promised_date", "received_date"],
}


def run_checks(data=DATA):
    t = {n: pd.read_csv(Path(data) / f"{n}.csv") for n in COLUMNS}
    missing = {n: set(c) - set(t[n].columns) for n, c in COLUMNS.items()}
    if any(missing.values()):  # nothing below can run without the columns
        return [("Every file has its expected columns", sum(map(len, missing.values())), str(missing))]
    for n, cols in [("sales", ["date"]), ("inventory_daily", ["date"]), ("purchase_orders", ["order_date", "promised_date", "received_date"])]:
        for c in cols:
            t[n][c] = pd.to_datetime(t[n][c])
    p, s, i, o, sup = t["products"], t["sales"], t["inventory_daily"], t["purchase_orders"], t["suppliers"]
    skus = set(p.sku)

    # Stock must reconcile: today's stock = yesterday's stock - units sold today + units received today.
    sold = s.groupby(["sku", "date"]).units.sum()
    recv = o.dropna(subset=["received_date"]).groupby(["sku", "received_date"]).qty.sum().rename_axis(["sku", "date"])
    i = i.sort_values(["sku", "date"])
    flow = i.set_index(["sku", "date"]).on_hand.to_frame()
    flow["prev"] = i.groupby("sku").on_hand.shift().values
    flow["sold"] = sold.reindex(flow.index, fill_value=0)
    flow["recv"] = recv.reindex(flow.index, fill_value=0)
    flow = flow.dropna(subset=["prev"])
    days = i.groupby("sku").date.agg(["min", "max", "count"])

    checks = [
        ("Every file has its expected columns", 0, ""),
        ("No blank SKUs, dates or PO numbers", int(s[["date", "sku"]].isna().sum().sum() + i[["date", "sku", "on_hand"]].isna().sum().sum()
                                                + o[["po_id", "sku", "order_date"]].isna().sum().sum() + p.sku.isna().sum()), ""),
        ("No duplicate rows (one sale row and one stock snapshot per SKU per day, unique PO numbers)",
         int(s.duplicated(["date", "sku"]).sum() + i.duplicated(["date", "sku"]).sum() + o.po_id.duplicated().sum() + p.sku.duplicated().sum()), ""),
        ("Every SKU in sales, stock and POs exists in products", int((~s.sku.isin(skus)).sum() + (~i.sku.isin(skus)).sum() + (~o.sku.isin(skus)).sum()), ""),
        ("Every product and PO points to a real supplier", int((~p.supplier_id.isin(sup.supplier_id)).sum() + (~o.supplier_id.isin(sup.supplier_id)).sum()), ""),
        ("No negative stock, sales or order quantities", int((i.on_hand < 0).sum() + (s.units <= 0).sum() + (o.qty <= 0).sum()), ""),
        ("Prices are above unit cost", int((p.price <= p.unit_cost).sum() + (p.unit_cost <= 0).sum()), ""),
        ("Every SKU has a stock snapshot for every day, no gaps",
         int(((days["max"] - days["min"]).dt.days + 1 - days["count"]).abs().sum() + (days["max"] != days["max"].max()).sum() + len(skus - set(days.index))), ""),
        ("Sales only on days that have a stock snapshot", int(len(s.merge(i, on=["date", "sku"], how="left", indicator=True).query("_merge == 'left_only'"))), ""),
        ("PO dates in order (promised and received after ordered)", int((o.promised_date < o.order_date).sum() + (o.received_date < o.order_date).sum()), ""),
        ("Stock reconciles every day: yesterday - sold + received = today", int((flow.prev - flow.sold + flow.recv != flow.on_hand).sum()), ""),
        ("Product stock matches the latest snapshot",
         int((p.set_index("sku").on_hand != i[i.date == i.date.max()].set_index("sku").on_hand.reindex(p.sku)).sum()), ""),
    ]
    return checks


def report(checks):
    for name, bad, detail in checks:
        print(f"  {'PASS' if bad == 0 else 'FAIL'}  {name}" + (f"  ({bad} rows) {detail}" if bad else ""))
    return all(bad == 0 for _, bad, _ in checks)


if __name__ == "__main__":
    raise SystemExit(0 if report(run_checks()) else 1)
