"""Add the newest days of data, like a weekly export from the brand's ERP/WMS.

Run:  python update_data.py              # adds every day up to last Sunday
      python update_data.py 2026-12-13   # adds every day up to that date

It picks up where data/ ends: today's stock, purchase orders still in transit, and the
brand's own reorder rule keep running. History is never rewritten, only appended.
Every day uses its own fixed seed, so running it twice, or a week late, gives the same rows.
"""
import sys
import numpy as np
import pandas as pd
from generate_data import OUT, products as SIM, suppliers, demand_rate, brand_policy, draw_lead_time

SEED = 42


def last_sunday(today):
    return today - pd.Timedelta(days=(today.dayofweek + 1) % 7)


def update(through, out=OUT):
    inv = pd.read_csv(out / "inventory_daily.csv", parse_dates=["date"])
    sales = pd.read_csv(out / "sales.csv", parse_dates=["date"])
    po = pd.read_csv(out / "purchase_orders.csv", parse_dates=["order_date", "promised_date", "received_date"])
    products = pd.read_csv(out / "products.csv")
    start = inv.date.max() + pd.Timedelta(days=1)
    days = pd.date_range(start, through, freq="D")
    if days.empty:
        print(f"Data already runs through {inv.date.max().date()}; nothing to add.")
        return 0

    sup = suppliers.set_index("supplier_id")
    sim = SIM.set_index("sku")
    on_hand = inv[inv.date == inv.date.max()].set_index("sku").on_hand.to_dict()
    # POs still in transit: their arrival date isn't in the data yet, so draw it (seeded by PO number).
    # It hadn't arrived by the last snapshot, so keep drawing until the date lands after it.
    eta = {}
    for o in po[po.received_date.isna()].itertuples():
        rng = np.random.default_rng([SEED, int(o.po_id[3:])])
        for _ in range(200):
            eta[o.po_id] = o.order_date + pd.Timedelta(days=draw_lead_time(rng, sup.loc[o.supplier_id]))
            if eta[o.po_id] >= start:
                break
        else:  # a PO far later than its supplier ever runs: let it land within the week
            eta[o.po_id] = start + pd.Timedelta(days=int(rng.integers(0, 7)))
    next_po = int(po.po_id.str[3:].astype(int).max()) + 1

    first_new_po = next_po
    new_sales, new_inv = [], []
    for day in days:
        rng = np.random.default_rng([SEED, day.toordinal()])
        demand = {p.sku: rng.poisson(demand_rate(sim.at[p.sku, "base_demand"], p.category, pd.DatetimeIndex([day]))[0])
                  for p in products.itertuples()}
        for p in products.itertuples():  # same order of steps as generate_data.py: receive, sell, snapshot, reorder
            open_po = po[(po.sku == p.sku) & po.received_date.isna()]
            for o in open_po.itertuples():
                if eta[o.po_id] == day:
                    on_hand[p.sku] += o.qty
                    po.loc[o.Index, "received_date"] = day
            sold = min(demand[p.sku], on_hand[p.sku])
            on_hand[p.sku] -= sold
            if sold:
                new_sales.append((day, p.sku, sold))
            new_inv.append((day, p.sku, on_hand[p.sku]))
            s = sup.loc[p.supplier_id]
            rop, qty = brand_policy(sim.at[p.sku, "base_demand"], s.quoted_lead_days)
            pipeline = po.loc[(po.sku == p.sku) & po.received_date.isna(), "qty"].sum()
            if on_hand[p.sku] + pipeline <= rop:
                po_id = f"PO-{next_po:05d}"
                next_po += 1
                lt = draw_lead_time(np.random.default_rng([SEED, int(po_id[3:])]), s)
                row = dict(po_id=po_id, sku=p.sku, supplier_id=p.supplier_id, order_date=day, qty=qty,
                           promised_date=day + pd.Timedelta(days=int(s.quoted_lead_days)), received_date=pd.NaT)
                po = pd.concat([po, pd.DataFrame([row])], ignore_index=True)
                eta[po_id] = day + pd.Timedelta(days=lt)

    pd.concat([sales, pd.DataFrame(new_sales, columns=sales.columns)]).to_csv(out / "sales.csv", index=False, date_format="%Y-%m-%d")
    pd.concat([inv, pd.DataFrame(new_inv, columns=inv.columns)]).to_csv(out / "inventory_daily.csv", index=False, date_format="%Y-%m-%d")
    po.to_csv(out / "purchase_orders.csv", index=False, date_format="%Y-%m-%d")
    products["on_hand"] = products.sku.map(on_hand)
    products.to_csv(out / "products.csv", index=False)
    print(f"Added {len(days)} days ({days[0].date()} to {days[-1].date()}): {len(new_sales)} sales rows, "
          f"{next_po - first_new_po} new POs")
    return len(days)


if __name__ == "__main__":
    through = pd.Timestamp(sys.argv[1]) if len(sys.argv) > 1 else last_sunday(pd.Timestamp.today().normalize())
    update(through)
