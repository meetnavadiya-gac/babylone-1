"""Historical data ingestion.

Official / public-domain sources (no API key):
  * SEC EDGAR            — XBRL company facts (with filing dates) and filing index (8-K item 2.02 = earnings)
  * Federal Reserve H.15 — constant-maturity Treasury yields
  * BLS public API v1    — CPI-U all items, NSA (CUUR0000SA0)
  * EIA                  — WTI, Brent and Henry Hub daily spot prices
  * Cboe                 — VIX index daily history
  * Ken French library   — daily Fama/French factors + risk-free rate
  * federalreserve.gov   — FOMC meeting calendar pages

Equity/ETF prices come from a pluggable provider (see prices.py) chosen in config/data.yaml.

Raw payloads are stored untouched under data/raw with a SHA-256 manifest; nothing is edited by hand.
The client identifies itself honestly and never retries with a different identity when a server refuses it.

Run:  python -m quantlab.data.ingest --only sec|macro|prices
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import time
from pathlib import Path

import requests

from .universe import CIK, ciks

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data" / "raw"
UA = {"User-Agent": "quantlab-research/1.0"}


class Refused(RuntimeError):
    """The server declined the request (401/403/429). We do not work around refusals."""


def http_get(url, params=None, headers=None, tries=3, timeout=90):
    last = None
    for k in range(tries):
        try:
            r = requests.get(url, params=params, headers={**UA, **(headers or {})}, timeout=timeout)
            if r.status_code == 200 and len(r.content) > 0:
                return r
            if r.status_code in (401, 403, 429):
                raise Refused(f"{url}: HTTP {r.status_code}")
            last = f"HTTP {r.status_code}"
        except Refused:
            raise
        except Exception as e:  # transient network errors only
            last = repr(e)
        time.sleep(2 * (2 ** k))
    raise RuntimeError(f"GET failed {url}: {last}")


def save_raw(path: Path, content: bytes, manifest: dict, source: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    manifest[str(path.relative_to(RAW))] = {
        "source": source.split("api_token=")[0].split("token=")[0],
        "sha256": hashlib.sha256(content).hexdigest(),
        "bytes": len(content),
        "retrieved_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }


def fname(sym: str) -> str:
    return sym.replace("^", "_").replace("=", "_")


def ingest_sec(manifest):
    for sym in CIK:
        for k, cik in enumerate(ciks(sym)):
            c = f"{cik:010d}"
            tag = fname(sym) if k == 0 else f"{fname(sym)}~{k}"   # "~k" = k-th successor registrant
            r = http_get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{c}.json")
            save_raw(RAW / "sec" / f"{tag}_companyfacts.json", r.content, manifest, r.url)
            r = http_get(f"https://data.sec.gov/submissions/CIK{c}.json")
            save_raw(RAW / "sec" / f"{tag}_submissions.json", r.content, manifest, r.url)
            for f in json.loads(r.content)["filings"].get("files", []):
                time.sleep(0.3)
                rr = http_get(f"https://data.sec.gov/submissions/{f['name']}")
                save_raw(RAW / "sec" / f"{tag}_sub_{f['name']}", rr.content, manifest, rr.url)
            time.sleep(0.3)
        print("sec", sym)


def ingest_macro(manifest):
    r = http_get("https://www.federalreserve.gov/datadownload/Output.aspx",
                 params={"rel": "H15", "series": "bf17364827e38702b42a58cf8eaa3f78", "lastobs": "",
                         "from": "01/01/1990", "to": "12/31/2030", "filetype": "csv",
                         "label": "include", "layout": "seriescolumn"})
    save_raw(RAW / "macro" / "h15_treasury_cmt.csv", r.content, manifest, r.url)
    for name, url in (("eia_wti_spot.xls", "https://www.eia.gov/dnav/pet/hist_xls/RWTCd.xls"),
                      ("eia_brent_spot.xls", "https://www.eia.gov/dnav/pet/hist_xls/RBRTEd.xls"),
                      ("eia_henryhub_spot.xls", "https://www.eia.gov/dnav/ng/hist_xls/RNGWHHDd.xls"),
                      ("cboe_vix_history.csv", "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"),
                      ("ff_factors_daily.zip", "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_daily_CSV.zip"),
                      ("fomc_calendars.html", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm")):
        r = http_get(url)
        save_raw(RAW / "macro" / name, r.content, manifest, url)
    for y in range(2000, 2021):
        try:
            r = http_get(f"https://www.federalreserve.gov/monetarypolicy/fomchistorical{y}.htm", tries=2)
            save_raw(RAW / "macro" / f"fomc_historical_{y}.html", r.content, manifest, r.url)
        except RuntimeError as e:
            print("fomc", y, "unavailable:", e)
        time.sleep(0.3)
    # CPI last and best-effort: the keyless BLS API has a small shared daily quota.
    try:
        out = []
        for y0 in range(1990, dt.date.today().year + 1, 10):
            r = http_get("https://api.bls.gov/publicAPI/v1/timeseries/data/CUUR0000SA0",
                         params={"startyear": y0, "endyear": y0 + 9})
            j = r.json()
            if j.get("status") != "REQUEST_SUCCEEDED":
                raise RuntimeError(f"BLS: {j.get('message')}")
            out.extend(j["Results"]["series"][0]["data"])
            time.sleep(1.0)
        save_raw(RAW / "macro" / "bls_cpi_u_nsa.json", json.dumps(out).encode(), manifest,
                 "https://api.bls.gov/publicAPI/v1/timeseries/data/CUUR0000SA0")
    except RuntimeError as e:
        print("CPI NOT INGESTED (documented limitation until quota resets):", e)
    print("macro done")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["sec", "macro", "prices"])
    a = ap.parse_args()
    mpath = RAW / "MANIFEST.json"
    manifest = json.loads(mpath.read_text()) if mpath.exists() else {}
    from .prices import ingest_prices
    steps = {"sec": ingest_sec, "macro": ingest_macro, "prices": ingest_prices}
    for k, fn in steps.items():
        if a.only in (None, k):
            fn(manifest)
            RAW.mkdir(parents=True, exist_ok=True)
            mpath.write_text(json.dumps(manifest, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
