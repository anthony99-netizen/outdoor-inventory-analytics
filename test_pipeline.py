"""Quick tests for the weekly pipeline. Run: python test_pipeline.py"""
import shutil, tempfile
from pathlib import Path
import pandas as pd
from checks import run_checks
from update_data import update

DATA = Path(__file__).parent / "data"
FILES = ["sales", "inventory_daily", "purchase_orders", "products", "suppliers"]


def copy_data():
    d = Path(tempfile.mkdtemp())
    for f in FILES:
        shutil.copy(DATA / f"{f}.csv", d)
    return d


def read(d):
    return {f: (d / f"{f}.csv").read_text() for f in FILES}


# One update of 14 days must equal two weekly updates: re-runs and late runs give the same data.
a, b = copy_data(), copy_data()
end = pd.read_csv(DATA / "inventory_daily.csv").date.max()
update(pd.Timestamp(end) + pd.Timedelta(days=14), a)
update(pd.Timestamp(end) + pd.Timedelta(days=7), b)
update(pd.Timestamp(end) + pd.Timedelta(days=14), b)
assert read(a) == read(b), "chunked updates must match one big update"
assert all(bad == 0 for _, bad, _ in run_checks(a)), "updated data must pass every check"

# A broken file must fail: drop one sale, and the daily stock no longer reconciles.
lines = (a / "sales.csv").read_text().splitlines(keepends=True)
(a / "sales.csv").write_text("".join(lines[:5] + lines[6:]))
failed = [n for n, bad, _ in run_checks(a) if bad]
assert failed == ["Stock reconciles every day: yesterday - sold + received = today"], failed
print("All pipeline tests passed")
