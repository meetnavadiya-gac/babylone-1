"""Normalise raw price payloads to the common schema in store.PRICE_COLS.

Run: python -m quantlab.data.normalize     (after `python -m quantlab.data.ingest --only prices`)

NOTE: the Tiingo field mapping follows the vendor's documented EOD schema and has not yet been exercised
against a live payload in this project; `validate_prices` runs on every symbol and the report must be read
before any research starts.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .prices import load_cfg
from .store import PRICE_COLS, PROC, fname, validate_prices

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data" / "raw"


def tiingo(sym: str) -> pd.DataFrame:
    rows = json.loads((RAW / "prices_tiingo" / f"{fname(sym)}.json").read_text())
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.normalize()
    df = df.set_index("date").sort_index()
    out = pd.DataFrame({
        "open": df["open"], "high": df["high"], "low": df["low"], "close": df["close"],   # as traded
        "adj_open": df["adjOpen"], "adj_high": df["adjHigh"], "adj_low": df["adjLow"], "adj_close": df["adjClose"],
        "volume": df["adjVolume"], "dividend": df["divCash"], "split_factor": df["splitFactor"],
    })
    return out[PRICE_COLS]


NORMALISERS = {"tiingo": tiingo}


def main():
    cfg = load_cfg()
    prov = cfg["price_provider"]
    if prov not in NORMALISERS:
        raise SystemExit(f"no normaliser implemented for provider {prov!r}")
    (PROC / "daily").mkdir(parents=True, exist_ok=True)
    rep = []
    for s in cfg["symbols"][prov]:
        df = NORMALISERS[prov](s)
        rep.append(validate_prices(df, s))
        df.to_parquet(PROC / "daily" / f"{fname(s)}.parquet")
    out = pd.DataFrame(rep)
    (ROOT / "reports" / "tables").mkdir(parents=True, exist_ok=True)
    out.to_csv(ROOT / "reports" / "tables" / "price_quality_report.csv", index=False)
    print(out.to_string())


if __name__ == "__main__":
    main()
