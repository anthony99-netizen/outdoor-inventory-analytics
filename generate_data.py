"""Build a realistic 2-year dataset for a small fictional outdoor brand.

Writes CSVs to data/. Same seed = same data, so every number in the README is reproducible.
Demand is simulated per SKU per day; sales are capped by stock on hand, so stockouts show up
the way they do in a real system: as days with zero sales, not as "missing demand".
"""
import numpy as np
import pandas as pd
from pathlib import Path

rng = np.random.default_rng(42)
OUT = Path(__file__).parent / "data"
OUT.mkdir(exist_ok=True)
days = pd.date_range("2024-12-01", "2026-11-30", freq="D")

suppliers = pd.DataFrame([
    # id, name, country, quoted lead time, real mean lead time, real std dev
    ("S1", "Hanoi Sewn Goods", "Vietnam", 60, 57, 3),
    ("S2", "Bandung Packworks", "Indonesia", 75, 92, 15),   # the problem supplier
    ("S3", "Denver Cut & Sew", "USA", 21, 19, 2),
    ("S4", "Taichung Hardware", "Taiwan", 45, 43, 2),
], columns=["supplier_id", "supplier", "country", "quoted_lead_days", "_mean", "_sd"])

# category -> (supplier, monthly seasonality Jan..Dec, price range)
cats = {
    "Packs":       ("S2", [.7, .7, .9, 1.1, 1.3, 1.4, 1.4, 1.2, 1.0, .9, 1.1, 1.3], (89, 189)),
    "Bags":        ("S1", [.8, .8, .9, 1.0, 1.0, 1.0, 1.0, 1.2, 1.2, 1.0, 1.3, 1.6], (39, 99)),
    "Apparel":     ("S3", [1.1, .9, .8, .8, .7, .6, .6, .8, 1.1, 1.3, 1.5, 1.7], (35, 149)),
    "Accessories": ("S4", [.9, .9, .9, 1.0, 1.1, 1.1, 1.1, 1.0, 1.0, 1.0, 1.2, 1.5], (12, 45)),
}
names = {
    "Packs": ["Daypack 24L", "Summit Pack 32L", "Hip Pack", "Travel Pack 40L", "Sling Pack", "Kids Daypack"],
    "Bags": ["Tote", "Duffel 40L", "Duffel 60L", "Laptop Sleeve", "Dopp Kit", "Mini Tote"],
    "Apparel": ["Fleece Pullover", "Puffer Vest", "Rain Shell", "Trail Shorts", "Wool Beanie", "Logo Tee", "Climb Pant"],
    "Accessories": ["Carabiner Keychain", "Water Bottle", "Patch Set", "Trucker Hat", "Pack Rain Cover", "Gear Pouch"],
}

rows = []
for cat, (sup, _, (lo, hi)) in cats.items():
    for i, n in enumerate(names[cat]):
        price = int(rng.uniform(lo, hi))
        rows.append((f"{cat[:2].upper()}-{i+1:03d}", n, cat, sup, price, round(price * rng.uniform(.35, .48), 2),
                     rng.lognormal(0.6, 0.7)))  # base daily demand: few best sellers, long tail
products = pd.DataFrame(rows, columns=["sku", "product", "category", "supplier_id", "price", "unit_cost", "base_demand"])


def demand_rate(base, category, dates):
    """Expected units per day: base x month seasonality x weekend lift x Black Friday week."""
    season = np.array(cats[category][1])[dates.month - 1]
    weekday = np.where(dates.dayofweek >= 5, 1.3, 0.9)
    promo = np.where((dates.month == 11) & (dates.day >= 24), 3.0, 1.0)
    return base * season * weekday * promo


def brand_policy(base, quoted_lead_days):
    """The brand's (flawed) reorder rule: reorder point on the *quoted* lead time, order 90 days of average demand."""
    return int(base * (quoted_lead_days + 7)), int(base * 90)


def draw_lead_time(rng, supplier_row):
    return max(7, int(rng.normal(supplier_row["_mean"], supplier_row["_sd"])))


def main():
    sales, pos, snaps = [], [], []
    sup_idx = suppliers.set_index("supplier_id")
    for p in products.itertuples():
        demand = rng.poisson(demand_rate(p.base_demand, p.category, days))

        s = sup_idx.loc[p.supplier_id]
        # The brand's (flawed) policy: reorder at a flat 30 days of average demand, using the
        # *quoted* lead time and no seasonality. This is what the analysis catches.
        rop, qty = brand_policy(p.base_demand, s.quoted_lead_days)
        on_hand, pipeline = int(p.base_demand * 75), []
        for d, day in enumerate(days):
            for po in [x for x in pipeline if x["received_date"] == day]:
                on_hand += po["qty"]
                pipeline.remove(po)
            sold = min(demand[d], on_hand)
            on_hand -= sold
            if sold:
                sales.append((day, p.sku, sold))
            snaps.append((day, p.sku, on_hand))  # end-of-day stock, like a nightly WMS snapshot
            if on_hand + sum(x["qty"] for x in pipeline) <= rop:
                lt = draw_lead_time(rng, s)
                po = dict(po_id=f"PO-{len(pos)+1:05d}", sku=p.sku, supplier_id=p.supplier_id, order_date=day, qty=qty,
                          promised_date=day + pd.Timedelta(days=int(s.quoted_lead_days)),
                          received_date=day + pd.Timedelta(days=lt))
                pipeline.append(po)
                pos.append(po)
        products.loc[products.sku == p.sku, "on_hand"] = on_hand

    orders = pd.DataFrame(pos)
    orders.loc[orders.received_date > days[-1], "received_date"] = pd.NaT  # still in transit
    pd.DataFrame(sales, columns=["date", "sku", "units"]).to_csv(OUT / "sales.csv", index=False)
    orders.to_csv(OUT / "purchase_orders.csv", index=False)
    pd.DataFrame(snaps, columns=["date", "sku", "on_hand"]).to_csv(OUT / "inventory_daily.csv", index=False)
    products.drop(columns="base_demand").astype({"on_hand": int}).to_csv(OUT / "products.csv", index=False)
    suppliers.drop(columns=["_mean", "_sd"]).to_csv(OUT / "suppliers.csv", index=False)
    print(f"{len(products)} SKUs, {len(sales):,} sales rows, {len(orders)} purchase orders -> {OUT}")


if __name__ == "__main__":
    main()
