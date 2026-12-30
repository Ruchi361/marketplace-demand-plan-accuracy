"""Create the synthetic data for the project.

Everything here is invented: products, channels, volumes and events. A fixed
seed makes the output identical on every run. Known events (stock-outs, demand
spikes, launches, missing plans) are planted on purpose and saved separately, so
the root cause logic can be checked against the truth.

Run:  python python/generate_data.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
START, END = "2024-07-01", "2025-12-31"
PLAN_MONTHS = pd.period_range("2025-01", "2025-12", freq="M")

CHANNELS = [
    # channel_id, name, group, share of SKU demand
    ("CH1", "Marketplace A - Fulfilled", "Marketplace A", 0.34),
    ("CH2", "Marketplace A - Seller", "Marketplace A", 0.10),
    ("CH3", "Marketplace B", "Marketplace B", 0.24),
    ("CH4", "Quick Commerce A", "Quick Commerce A", 0.20),
    ("CH5", "Quick Commerce B", "Quick Commerce B", 0.12),
]
CATEGORIES = {
    "Breakfast": ["Rolled Oats", "Fruit Muesli", "Millet Flakes", "Peanut Butter", "Corn Flakes"],
    "Beverages": ["Green Tea", "Filter Coffee", "Lemon Iced Tea", "Cocoa Mix", "Herbal Tea"],
    "Snacks": ["Roasted Almonds", "Trail Mix", "Baked Chips", "Protein Bar", "Rice Crackers"],
    "Cooking": ["Sesame Oil", "Tomato Paste", "Pasta", "Red Lentils", "Rock Salt"],
}
LAUNCHES = {"SKU015": "2025-03-01", "SKU020": "2025-08-01"}


def build_skus(rng):
    rows, n = [], 1
    for category, names in CATEGORIES.items():
        for name in names:
            sku = f"SKU{n:03d}"
            rows.append({
                "sku_id": sku,
                "sku_name": name,
                "category": category,
                "unit_price": int(rng.integers(12, 60) * 10),
                "launch_date": LAUNCHES.get(sku, "2024-01-01"),
            })
            n += 1
    return pd.DataFrame(rows)


def build_events(rng, skus):
    """Plant events on SKU x channel x month cells. One event per cell."""
    established = [s for s in skus.sku_id if s not in LAUNCHES]
    cells = [(s, c[0], str(m)) for s in established for c in CHANNELS for m in PLAN_MONTHS]
    order = rng.permutation(len(cells))
    events, used, i = [], set(), 0

    def take(kind, count, allowed):
        nonlocal i
        taken = 0
        while taken < count:
            cell = cells[order[i]]
            i += 1
            if cell in used or cell[1] not in allowed:
                continue
            used.add(cell)
            if kind == "STOCK_OUT" and cell[1] == "CH1":
                used.add((cell[0], "CH2", cell[2]))  # keep the paired channel clean
            events.append((*cell, kind))
            taken += 1

    every = {c[0] for c in CHANNELS}
    take("STOCK_OUT", 40, {"CH1"})
    take("STOCK_OUT", 50, every - {"CH1", "CH2"})
    take("DEMAND_SPIKE", 60, every)
    take("DEMAND_DROP", 50, every)
    take("MISSING_PLAN", 12, every)
    return pd.DataFrame(events, columns=["sku_id", "channel_id", "month", "event"])


def simulate(rng, skus, events):
    """Daily demand, stock status and sales for every SKU and channel."""
    dates = pd.date_range(START, END)
    event_map = {(e.sku_id, e.channel_id, e.month): e.event for e in events.itertuples()}
    share = {c[0]: c[3] for c in CHANNELS}
    base = {s: rng.uniform(25, 160) for s in skus.sku_id}
    growth = {s: rng.uniform(-0.01, 0.03) for s in skus.sku_id}
    phase = {s: rng.uniform(0, 2 * np.pi) for s in skus.sku_id}
    launch = dict(zip(skus.sku_id, pd.to_datetime(skus.launch_date)))
    month_no = (dates.year - 2024) * 12 + dates.month - 7
    weekday = np.where(dates.dayofweek >= 5, 1.18, 0.93)
    month_key = dates.strftime("%Y-%m")

    expected, demand, stocked = {}, {}, {}
    for s in skus.sku_id:
        season = 1 + 0.15 * np.sin(2 * np.pi * dates.month / 12 + phase[s])
        for c in share:
            rate = base[s] * share[c] * (1 + growth[s]) ** month_no * season
            rate = np.where(dates >= launch[s], rate, 0.0)
            expected[s, c] = pd.Series(rate, index=dates)
            mult, instock = np.ones(len(dates)), np.ones(len(dates), dtype=bool)
            for m in PLAN_MONTHS.astype(str):
                kind = event_map.get((s, c, m))
                idx = np.flatnonzero(month_key == m)
                if kind == "DEMAND_SPIKE":
                    mult[idx] = rng.uniform(1.5, 2.1)
                elif kind == "DEMAND_DROP":
                    mult[idx] = rng.uniform(0.40, 0.62)
                elif kind == "STOCK_OUT":
                    days = int(rng.integers(11, 21))
                    first = int(rng.integers(0, len(idx) - days + 1))
                    instock[idx[first:first + days]] = False
            demand[s, c] = rng.poisson(rate * weekday * mult)
            stocked[s, c] = instock

    rows = []
    for s in skus.sku_id:
        # Shoppers who find the fulfilled offer out of stock often buy from the seller offer.
        lost = np.where(stocked[s, "CH1"], 0, demand[s, "CH1"])
        moved = rng.binomial(lost, 0.6)
        for c in share:
            sold = np.where(stocked[s, c], demand[s, c], 0)
            if c == "CH2":
                sold = np.where(stocked[s, c], sold + moved, 0)
            keep = dates >= launch[s]
            rows.append(pd.DataFrame({
                "date": dates[keep], "sku_id": s, "channel_id": c,
                "units_sold": sold[keep], "in_stock": stocked[s, c][keep].astype(int),
            }))
    daily = pd.concat(rows, ignore_index=True)
    return daily, expected


def build_plans(rng, skus, events, expected):
    """Each plan is issued on the 20th and covers the next three months."""
    missing = {(e.sku_id, e.channel_id, e.month) for e in events.itertuples() if e.event == "MISSING_PLAN"}
    launch = dict(zip(skus.sku_id, pd.to_datetime(skus.launch_date)))
    rows = []
    for (s, c), rate in expected.items():
        monthly = rate.groupby(rate.index.to_period("M")).sum()
        for target in PLAN_MONTHS:
            if target.end_time < launch[s] or (s, c, str(target)) in missing:
                continue
            for lag in (3, 2, 1):
                noise = rng.normal(1.03, 0.05 + 0.03 * lag)
                if (target - launch[s].to_period("M")).n < 3:
                    noise *= rng.uniform(1.6, 2.2)  # launch plans are too optimistic
                issued = target - lag
                rows.append({
                    "plan_issue_date": f"{issued}-20", "target_month": f"{target}-01",
                    "sku_id": s, "channel_id": c,
                    "planned_units": max(0, int(round(monthly[target] * noise))),
                })
    return pd.DataFrame(rows)


def add_mess(rng, daily):
    """Add the faults a real sales export has, so the cleaning step has work to do."""
    raw = daily.copy()
    raw["units_sold"] = raw["units_sold"].astype("Int64")
    raw["sku_id"] = raw["sku_id"].astype(object)
    changed = rng.choice(len(raw), 500, replace=False)
    raw.loc[changed[:300], "sku_id"] = " " + raw.loc[changed[:300], "sku_id"].str.lower()
    raw.loc[changed[300:360], "units_sold"] = pd.NA
    raw["loaded_at"] = pd.to_datetime(raw["date"]) + pd.Timedelta(days=1)

    # Late corrections: the first load was wrong and a second row fixed it.
    fixed = raw.iloc[changed[360:460]].copy()
    raw.loc[fixed.index, "units_sold"] = (fixed["units_sold"] * 0.5).round().astype("Int64")
    fixed["loaded_at"] += pd.Timedelta(days=2)
    exact = raw.iloc[changed[460:]].copy()
    unknown = raw.iloc[rng.choice(len(raw), 25, replace=False)].copy()
    unknown["sku_id"] = "SKU999"
    out = pd.concat([raw, fixed, exact, unknown], ignore_index=True)
    return out.sample(frac=1, random_state=SEED).reset_index(drop=True)


def main():
    rng = np.random.default_rng(SEED)
    RAW.mkdir(parents=True, exist_ok=True)
    skus = build_skus(rng)
    events = build_events(rng, skus)
    daily, expected = simulate(rng, skus, events)
    plans = build_plans(rng, skus, events, expected)
    raw = add_mess(rng, daily)

    channels = pd.DataFrame([c[:3] for c in CHANNELS], columns=["channel_id", "channel_name", "channel_group"])
    for name, frame in {
        "dim_sku": skus, "dim_channel": channels, "demand_plan": plans,
        "daily_sales": raw, "planted_events": events,
    }.items():
        frame.to_csv(RAW / f"{name}.csv", index=False, date_format="%Y-%m-%d")
        print(f"{name:<15}{len(frame):>8,} rows")


if __name__ == "__main__":
    main()
