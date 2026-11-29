"""SYNTHETIC processed store: random-walk prices and placeholder macro/event tables.

Used for exactly two things: unit tests of the research layer, and measuring the false-positive rate of the
discovery gates under a known null (null_calibration.py). Nothing produced here is market data and nothing
here may appear in a research result.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..features import calendar as cal


def _innov(n, rng, vol, garch):
    if not garch:
        return rng.normal(0, vol, n)
    # GARCH(1,1) with Student-t(5) shocks: volatility clustering and fat tails, still zero predictability of sign
    a, b = 0.08, 0.90
    z = rng.standard_t(5, n) / np.sqrt(5 / 3)
    r, s2 = np.empty(n), vol ** 2
    for i in range(n):
        r[i] = np.sqrt(s2) * z[i]
        s2 = vol ** 2 * (1 - a - b) + a * r[i] ** 2 + b * s2
    return r


def bars(idx, rng, drift=0.0003, vol=0.012, bump=None, garch=False) -> pd.DataFrame:
    n = len(idx)
    r_oo = drift + _innov(n, rng, vol, garch)           # r_oo[k] = open(k) -> open(k+1)
    if bump is not None:
        r_oo = r_oo + bump
    o = 50 * np.exp(np.r_[0.0, np.cumsum(r_oo[:-1])])
    c = o * np.exp(_innov(n, rng, vol * 0.7, garch))
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.003, n)))
    l = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.003, n)))
    div = np.zeros(n)
    div[(idx.month % 3 == 2) & (idx.day <= 10) & (idx.dayofweek == 2) & (idx.day > 3)] = 0.5
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c, "adj_open": o, "adj_high": h, "adj_low": l,
                         "adj_close": c, "volume": rng.integers(1e6, 5e6, n).astype(float), "dividend": div,
                         "split_factor": 1.0}, index=idx)


def make_store(root: Path, seed: int = 11, planted: bool = False, garch: bool = False, sym: str = "XOM",
               start="1999-01-04", end="2022-06-30", planted_bps: float = 40.0) -> pd.DatetimeIndex:
    """Write a complete synthetic processed store under `root`. With planted=True a Monday-close signal earns
    +planted_bps over the following open-to-open session (in every partition)."""
    rng = np.random.default_rng(seed)
    idx = cal.sessions(start, end)                       # deliberately runs past the seal
    for d in ("daily", "macro", "sec"):
        (root / d).mkdir(parents=True, exist_ok=True)
    bump = None
    if planted:
        bump = np.zeros(len(idx))
        mon = np.flatnonzero(idx.dayofweek == 0)
        bump[mon[mon + 1 < len(idx)] + 1] = planted_bps / 1e4
    bars(idx, rng, bump=bump, garch=garch).to_parquet(root / "daily" / f"{sym}.parquet")
    for s in ("SPY", "QQQ", "XLE", "XLK", "XLF", "XLP", "XLV", "CVX", "MA", "COST", "TGT"):
        bars(idx, rng, garch=garch).to_parquet(root / "daily" / f"{s}.parquet")
    n = len(idx)
    vix = 20 * np.exp(0.2 * np.sin(np.arange(n) / 200) + rng.standard_t(3, n) * 0.08)
    pd.DataFrame({"close": vix}, index=idx).to_parquet(root / "macro" / "vix.parquet")
    pd.DataFrame({"y3m": 2 + np.cumsum(rng.normal(0, 0.02, n)), "y10": 4 + np.cumsum(rng.normal(0, 0.04, n))},
                 index=idx).to_parquet(root / "macro" / "treasury_cmt.parquet")
    pd.DataFrame({"wti": 60 * np.exp(np.cumsum(rng.normal(0, 0.02, n)))}, index=idx).to_parquet(root / "macro" / "energy_spot.parquet")
    fomc = idx[(idx.day >= 15) & (idx.day <= 21) & (idx.dayofweek == 2) & (idx.month % 3 == 0)]
    pd.DataFrame({"date": fomc, "scheduled": True, "label": "synthetic"}).to_parquet(root / "macro" / "fomc.parquet")
    q = pd.date_range("2000-01-31", end, freq="QE-JAN")
    pd.DataFrame({"symbol": sym, "accepted_et": q + pd.Timedelta(days=20, hours=8), "timing": "pre",
                  "primary": True}).to_parquet(root / "sec" / "earnings_events.parquet")
    pd.DataFrame({"symbol": sym, "period_end": q, "net_income": rng.normal(10, 2, len(q)),
                  "available": q + pd.Timedelta(days=35)}).to_parquet(root / "sec" / "fundamentals_pit.parquet")
    return idx
