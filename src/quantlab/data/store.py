"""Processed-data access with a sealed out-of-sample partition.

All research code obtains prices through `load_prices`. Unless the environment variable
QUANTLAB_UNSEAL_TEST=1 is set, any attempt to read past `partitions.validation_end` raises `SealedDataError`.
The seal is opened exactly once, after strategies and parameters are frozen (see PREREGISTRATION.md).
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[3]
PROC = ROOT / "data" / "processed"
PRICE_COLS = ["open", "high", "low", "close", "adj_open", "adj_high", "adj_low", "adj_close",
              "volume", "dividend", "split_factor"]


class SealedDataError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def partitions() -> dict:
    cfg = yaml.safe_load((ROOT / "config" / "data.yaml").read_text())["partitions"]
    return {k: pd.Timestamp(v) for k, v in cfg.items()}


def unsealed() -> bool:
    return os.environ.get("QUANTLAB_UNSEAL_TEST") == "1"


def _cap(end):
    lim = partitions()["validation_end"]
    if end is None:
        return None if unsealed() else lim
    end = pd.Timestamp(end)
    if end > lim and not unsealed():
        raise SealedDataError(f"requested data to {end.date()} but the test partition (> {lim.date()}) is sealed")
    return end


def fname(sym: str) -> str:
    return sym.replace("^", "_").replace("=", "_")


def load_prices(sym: str, start=None, end=None) -> pd.DataFrame:
    end = _cap(end)
    df = pd.read_parquet(PROC / "daily" / f"{fname(sym)}.parquet")
    if start is not None:
        df = df[df.index >= pd.Timestamp(start)]
    if end is not None:
        df = df[df.index <= end]
    return df


def load_table(rel: str, date_col: str | None = None, end=None) -> pd.DataFrame:
    """Load a processed non-price table, truncated on its availability/date column under the same seal."""
    end = _cap(end)
    df = pd.read_parquet(PROC / rel)
    if end is not None:
        if date_col is None:
            df = df[df.index <= end]
        else:
            df = df[pd.to_datetime(df[date_col]) <= end + pd.Timedelta(days=1)]
    return df


def validate_prices(df: pd.DataFrame, sym: str = "") -> dict:
    """Structural quality checks. Returns a report; raises only on fatal schema problems."""
    missing = [c for c in PRICE_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"{sym}: missing columns {missing}")
    if not df.index.is_monotonic_increasing or df.index.has_duplicates:
        raise ValueError(f"{sym}: index must be strictly increasing")
    px = df[["open", "high", "low", "close"]]
    r = df["adj_close"].pct_change()
    gaps = df.index.to_series().diff().dt.days
    return {
        "symbol": sym, "rows": len(df), "first": df.index[0].date(), "last": df.index[-1].date(),
        "nan_ohlc": int(px.isna().any(axis=1).sum()),
        "nonpositive": int((px <= 0).any(axis=1).sum()),
        "high_lt_low": int((df["high"] < df["low"]).sum()),
        "close_outside_range": int(((df["close"] > df["high"] * 1.0005) | (df["close"] < df["low"] * 0.9995)).sum()),
        "open_outside_range": int(((df["open"] > df["high"] * 1.0005) | (df["open"] < df["low"] * 0.9995)).sum()),
        "flat_bars_o=h=l=c": int(((df["open"] == df["high"]) & (df["high"] == df["low"]) & (df["low"] == df["close"])).sum()),
        "zero_volume": int((df["volume"] <= 0).sum()),
        "abs_ret_gt_20pct": int((r.abs() > 0.20).sum()),
        "max_calendar_gap_days": int(np.nanmax(gaps.values[1:])) if len(df) > 1 else 0,
        "n_dividends": int((df["dividend"] > 0).sum()),
        "n_splits": int((df["split_factor"] != 1).sum()),
    }
