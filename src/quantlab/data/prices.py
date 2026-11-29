"""Pluggable daily price providers. Selected by config/data.yaml -> price_provider.

Every provider writes raw payloads to data/raw/prices_<provider>/ and is normalised by store.py to one schema:
    date | open high low close (as traded, split-adjusted where the vendor only offers that)
         | adj_open adj_high adj_low adj_close (split + dividend adjusted, total-return basis)
         | volume | dividend (cash per share on ex-date) | split_factor
A provider that refuses a request (401/403/429) raises `Refused`; ingestion stops rather than retrying
under another identity.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]


def load_cfg() -> dict:
    return yaml.safe_load((ROOT / "config" / "data.yaml").read_text())


def _tiingo(symbols, start, manifest):
    """Tiingo EOD (licensed vendor). Credential: TIINGO_API_KEY in the environment, or - when the session's
    network layer holds the credential and adds it to requests for api.tiingo.com - none here at all; a
    placeholder is sent in the documented header and replaced in transit. The key never enters this process,
    the manifest or the repository. Symbols already on disk are skipped, so an interrupted run can be resumed."""
    from .ingest import RAW, Refused, fname, http_get, save_raw
    hdr = {"Authorization": f"Token {os.environ.get('TIINGO_API_KEY') or 'supplied-by-network-layer'}",
           "Content-Type": "application/json"}
    try:  # one cheap authenticated call before the loop
        http_get(f"https://api.tiingo.com/tiingo/daily/{symbols[0]}", headers=hdr, tries=1)
    except Refused as e:
        raise SystemExit(f"Tiingo refused the credential ({e}). Nothing was downloaded. Check that the Tiingo "
                         "secret is sent as the header `Authorization: Token <key>` (or set TIINGO_API_KEY).")
    for s in symbols:
        out = RAW / "prices_tiingo" / f"{fname(s)}.json"
        if out.exists() and out.stat().st_size > 1000:
            continue
        r = http_get(f"https://api.tiingo.com/tiingo/daily/{s}/prices",
                     params={"startDate": start, "format": "json", "resampleFreq": "daily"}, headers=hdr)
        save_raw(out, r.content, manifest, r.url)
        print("tiingo", s, len(r.content))
        time.sleep(1.5)


def _yahoo(symbols, start, manifest):
    """Yahoo Finance chart endpoint (unofficial, undocumented). Only used when the operator has
    explicitly opted in via config. A refusal ends the run."""
    import requests
    from .ingest import RAW, fname, http_get, save_raw
    for s in symbols:
        r = http_get(f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(s)}",
                     params={"period1": 0, "period2": 4102444800, "interval": "1d", "events": "div,splits"})
        save_raw(RAW / "prices_yahoo" / f"{fname(s)}.json", r.content, manifest, r.url)
        print("yahoo", s, len(r.content))
        time.sleep(1.0)


def _nasdaq(symbols, start, manifest):
    """Nasdaq.com site API: ~10 years of daily OHLCV plus the full cash-dividend history."""
    from .ingest import RAW, fname, http_get, save_raw
    cfg = load_cfg()
    for s in symbols:
        ac = "etf" if s in cfg.get("etf_symbols", []) else "stocks"
        q = s.replace("-", ".")
        r = http_get(f"https://api.nasdaq.com/api/quote/{q}/historical",
                     params={"assetclass": ac, "fromdate": start, "todate": "2100-01-01", "limit": 9999})
        save_raw(RAW / "prices_nasdaq" / f"{fname(s)}.json", r.content, manifest, r.url)
        r = http_get(f"https://api.nasdaq.com/api/quote/{q}/dividends", params={"assetclass": ac})
        save_raw(RAW / "prices_nasdaq" / f"{fname(s)}_div.json", r.content, manifest, r.url)
        print("nasdaq", s)
        time.sleep(1.0)


PROVIDERS = {"tiingo": _tiingo, "yahoo": _yahoo, "nasdaq": _nasdaq}


def ingest_prices(manifest):
    cfg = load_cfg()
    prov = cfg.get("price_provider")
    if prov not in PROVIDERS:
        raise SystemExit(f"config/data.yaml price_provider must be one of {sorted(PROVIDERS)}; got {prov!r}. "
                         "No price source has been authorised yet.")
    PROVIDERS[prov](cfg["symbols"][prov], cfg.get("start", "1999-01-01"), manifest)
