"""Normalise official-source raw files into point-in-time tables under data/processed/.

Every table carries an `available` date: the first date on which the value could have been known.
Research code must join on `available`, never on the economic reference date.

Run: python -m quantlab.data.official
"""
from __future__ import annotations

import glob
import io
import json
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from .universe import CIK

ROOT = Path(__file__).resolve().parents[3]
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "processed"

# ----------------------------------------------------------------------------- macro


def treasury() -> pd.DataFrame:
    df = pd.read_csv(RAW / "macro" / "h15_treasury_cmt.csv", skiprows=5, na_values=["ND", ""])
    df = df.rename(columns={"Time Period": "date"})
    df["date"] = pd.to_datetime(df["date"])
    m = {"RIFLGFCM01_N.B": "y1m", "RIFLGFCM03_N.B": "y3m", "RIFLGFCM06_N.B": "y6m", "RIFLGFCY01_N.B": "y1",
         "RIFLGFCY02_N.B": "y2", "RIFLGFCY03_N.B": "y3", "RIFLGFCY05_N.B": "y5", "RIFLGFCY07_N.B": "y7",
         "RIFLGFCY10_N.B": "y10", "RIFLGFCY20_N.B": "y20", "RIFLGFCY30_N.B": "y30"}
    df = df.rename(columns=m).set_index("date")[list(m.values())].apply(pd.to_numeric, errors="coerce")
    df = df.dropna(how="all")
    # H.15 CMT yields for day t are published on t+1 (business day): shift availability by one row at use time.
    return df


def vix() -> pd.DataFrame:
    df = pd.read_csv(RAW / "macro" / "cboe_vix_history.csv")
    df.columns = [c.lower() for c in df.columns]
    df["date"] = pd.to_datetime(df["date"], format="%m/%d/%Y")
    return df.set_index("date").sort_index()


def eia(name: str) -> pd.Series:
    x = pd.read_excel(RAW / "macro" / f"eia_{name}_spot.xls", sheet_name="Data 1", skiprows=2)
    x.columns = ["date", name]
    x["date"] = pd.to_datetime(x["date"])
    return x.dropna().set_index("date")[name]


def ff_factors() -> pd.DataFrame:
    z = zipfile.ZipFile(RAW / "macro" / "ff_factors_daily.zip")
    txt = z.read(z.namelist()[0]).decode("latin1")
    lines = txt.splitlines()
    i0 = next(i for i, l in enumerate(lines) if l.strip().startswith(",Mkt-RF"))
    rows = [l for l in lines[i0 + 1:] if re.match(r"^\d{8},", l)]
    df = pd.read_csv(io.StringIO("\n".join(rows)), header=None, names=["date", "mkt_rf", "smb", "hml", "rf"])
    df["date"] = pd.to_datetime(df["date"].astype(str), format="%Y%m%d")
    return df.set_index("date") / 100.0  # daily decimal returns


_MONTHS = {m: i + 1 for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
     "November", "December"])}
_MABBR = {k[:3]: v for k, v in _MONTHS.items()}


def fomc_dates() -> pd.DataFrame:
    """Scheduled FOMC meeting end-dates (decision day). Unscheduled/conference-call meetings are flagged."""
    out = []
    # 2000-2020 historical pages: headings like "January 29-30 Meeting - 2008" / "... (unscheduled)" / "Conference Call"
    for f in sorted(glob.glob(str(RAW / "macro" / "fomc_historical_*.html"))):
        y = int(re.search(r"(\d{4})\.html", f).group(1))
        html = Path(f).read_text(errors="ignore")
        for mm in re.finditer(r"<h5[^>]*>(.*?)</h5>", html, flags=re.S):
            h = re.sub(r"<[^>]+>", "", mm.group(1)).strip()
            m = re.match(r"([A-Z][a-z]+)(?:/([A-Z][a-z]+))?\s+(\d{1,2})(?:\s*-\s*(\d{1,2}))?.*?(Meeting|Conference Call|Call)", h)
            if not m:
                continue
            mon1, mon2, d1, d2, kind = m.groups()
            mon = mon2 or mon1
            day = int(d2 or d1)
            if mon not in _MONTHS:
                continue
            sched = kind == "Meeting" and "unscheduled" not in h.lower()
            out.append((pd.Timestamp(y, _MONTHS[mon], day), sched, h))
    # 2021+ calendar page: panels per year with month and date divs
    html = (RAW / "macro" / "fomc_calendars.html").read_text(errors="ignore")
    for pan in re.split(r'<div class="panel panel-default">', html)[1:]:
        ym = re.search(r"(\d{4}) FOMC Meetings", pan)
        if not ym:
            continue
        y = int(ym.group(1))
        for row in re.split(r'fomc-meeting"', pan)[1:]:
            mo = re.search(r'fomc-meeting__month[^>]*>\s*<strong>([^<]+)</strong>', row)
            da = re.search(r'fomc-meeting__date[^>]*>([^<]+)<', row)
            if not (mo and da):
                continue
            mon = mo.group(1).strip().split("/")[-1]
            dtxt = da.group(1).strip()
            nums = re.findall(r"\d{1,2}", dtxt)
            if not nums:
                continue
            mnum = _MONTHS.get(mon) or _MABBR.get(mon[:3])
            sched = "unscheduled" not in dtxt.lower() and "notation" not in dtxt.lower()
            out.append((pd.Timestamp(y, mnum, int(nums[-1])), sched, f"{mon} {dtxt} {y}"))
    df = pd.DataFrame(out, columns=["date", "scheduled", "label"]).drop_duplicates("date").sort_values("date")
    return df.reset_index(drop=True)


def cpi():
    p = RAW / "macro" / "bls_cpi_u_nsa.json"
    if not p.exists():
        return None
    rows = [(pd.Timestamp(int(d["year"]), int(d["period"][1:]), 1), float(d["value"]))
            for d in json.loads(p.read_text()) if d["period"].startswith("M") and d["period"] != "M13"
            and d["value"] not in ("-", "")]
    df = pd.DataFrame(rows, columns=["ref_month", "cpi"]).drop_duplicates("ref_month").sort_values("ref_month")
    # Release is mid-following-month; we use a conservative availability of the 20th of month+1.
    df["available"] = df["ref_month"] + pd.offsets.MonthBegin(1) + pd.Timedelta(days=19)
    df["cpi_yoy"] = df["cpi"].pct_change(12)
    return df.reset_index(drop=True)

# ----------------------------------------------------------------------------- SEC


def _filings(sym: str) -> pd.DataFrame:
    rows = []
    for f in sorted(glob.glob(str(RAW / "sec" / f"{sym}_sub*.json"))):
        j = json.loads(Path(f).read_text())
        r = j["filings"]["recent"] if "filings" in j else j
        rows.append(pd.DataFrame({k: r[k] for k in ("accessionNumber", "filingDate", "acceptanceDateTime", "form", "items")}))
    df = pd.concat(rows, ignore_index=True).drop_duplicates("accessionNumber")
    df["accepted_et"] = (pd.to_datetime(df["acceptanceDateTime"], utc=True, errors="coerce")
                         .dt.tz_convert("America/New_York").dt.tz_localize(None))
    return df.sort_values("accepted_et").reset_index(drop=True)


def earnings_events(sym: str) -> pd.DataFrame:
    """Earnings releases = 8-K with Item 2.02 (Aug-2004+) or legacy Item 12 (2003-2004).

    `accepted_et` is the EDGAR acceptance timestamp (US/Eastern). The first session that can react is:
      accepted before 09:30 on a session day  -> that day        (timing = 'pre')
      accepted 09:30-16:00                     -> that day        (timing = 'intraday', reaction split across bar)
      accepted after 16:00 / non-session day   -> next session    (timing = 'post')
    The session mapping itself is done against the price calendar in features (needs trading days).
    EDGAR acceptance can trail the press release by minutes; it never precedes it, so it is a safe upper bound.
    """
    f = _filings(sym)
    is_e = (f["form"].isin(["8-K", "8-K/A"])) & (f["items"].str.contains(r"(?:^|,)(?:2\.02|12)(?:,|$)", regex=True))
    e = f[is_e & (f["form"] == "8-K")].copy()
    t = e["accepted_et"].dt.hour * 60 + e["accepted_et"].dt.minute
    e["timing"] = np.where(t < 570, "pre", np.where(t < 960, "intraday", "post"))
    e["symbol"] = sym
    return e[["symbol", "accessionNumber", "filingDate", "accepted_et", "timing", "items"]].reset_index(drop=True)


FLOW_TAGS = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet"],
    "net_income": ["NetIncomeLoss"],
    "op_income": ["OperatingIncomeLoss"],
    "gross_profit": ["GrossProfit"],
    "eps_diluted": ["EarningsPerShareDiluted"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
    "buybacks": ["PaymentsForRepurchaseOfCommonStock"],
    "dividends_paid": ["PaymentsOfDividends", "PaymentsOfDividendsCommonStock"],
}
STOCK_TAGS = {
    "lt_debt": ["LongTermDebt", "LongTermDebtNoncurrent"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "equity": ["StockholdersEquity"],
    "assets": ["Assets"],
}


def _facts(j, tag):
    out = []
    node = j["facts"].get("us-gaap", {}).get(tag)
    if not node:
        return out
    for unit, recs in node["units"].items():
        for r in recs:
            out.append((r.get("start"), r["end"], r["val"], r["filed"], r["form"], r.get("fp"), r.get("fy")))
    return out


def fundamentals(sym: str) -> pd.DataFrame:
    """Quarterly point-in-time fundamentals from XBRL (coverage begins ~2009).

    For each (metric, fiscal period end) the FIRST-filed value is kept (as originally reported; later
    restatements are ignored) and `available` = that filing date. Quarterly flows are taken from ~3-month
    duration facts when present, else derived by differencing year-to-date facts (Q4 = FY - 9M).
    """
    j = json.loads((RAW / "sec" / f"{sym}_companyfacts.json").read_text())
    frames = {}
    for name, tags in FLOW_TAGS.items():
        recs = []
        for pri, tag in enumerate(tags):
            for start, end, val, filed, form, fp, fy in _facts(j, tag):
                if start is None or form not in ("10-Q", "10-K", "10-Q/A", "10-K/A", "8-K"):
                    continue
                recs.append((pd.Timestamp(start), pd.Timestamp(end), val, pd.Timestamp(filed), pri))
        if not recs:
            continue
        d = pd.DataFrame(recs, columns=["start", "end", "val", "filed", "pri"])
        d["days"] = (d["end"] - d["start"]).dt.days
        # first-filed, highest-priority tag per exact (start, end)
        d = d.sort_values(["filed", "pri"]).drop_duplicates(["start", "end"], keep="first")
        q = d[(d["days"] >= 75) & (d["days"] <= 105)][["end", "val", "filed"]].copy()
        # derive missing quarters from cumulative (YTD / FY) facts that share a fiscal-year start
        cum = d[d["days"] > 105].sort_values(["start", "end"])
        derived = []
        for start, g in d.groupby("start"):
            g = g.sort_values("end")
            prev_end, prev_val, prev_filed = None, 0.0, pd.Timestamp.min
            for _, r in g.iterrows():
                if prev_end is not None and 75 <= (r["end"] - prev_end).days <= 105:
                    derived.append((r["end"], r["val"] - prev_val, max(r["filed"], prev_filed)))
                prev_end, prev_val, prev_filed = r["end"], r["val"], r["filed"]
        if derived:
            dq = pd.DataFrame(derived, columns=["end", "val", "filed"])
            q = pd.concat([q, dq[~dq["end"].isin(q["end"])]])
        q = q.sort_values(["end", "filed"]).drop_duplicates("end", keep="first")
        frames[name] = q.set_index("end").rename(columns={"val": name, "filed": f"{name}__filed"})
    for name, tags in STOCK_TAGS.items():
        recs = []
        for pri, tag in enumerate(tags):
            for start, end, val, filed, form, fp, fy in _facts(j, tag):
                if form in ("10-Q", "10-K"):
                    recs.append((pd.Timestamp(end), val, pd.Timestamp(filed), pri))
        if recs:
            d = pd.DataFrame(recs, columns=["end", name, f"{name}__filed", "pri"])
            d = d.sort_values([f"{name}__filed", "pri"]).drop_duplicates("end", keep="first").drop(columns="pri")
            frames[name] = d.set_index("end")
    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames.values(), axis=1).sort_index()
    filed_cols = [c for c in df.columns if c.endswith("__filed")]
    df["available"] = df[filed_cols].max(axis=1)  # all metrics for the period known by this date
    df = df.drop(columns=filed_cols)
    df = df[df["available"].notna()]
    # keep quarter-like spacing only
    df = df[df.index.to_series().diff().dt.days.fillna(90).between(60, 130) | (df.index == df.index[0])]
    df.index.name = "period_end"
    df.insert(0, "symbol", sym)
    return df.reset_index()


def build_all():
    (OUT / "macro").mkdir(parents=True, exist_ok=True)
    (OUT / "sec").mkdir(parents=True, exist_ok=True)
    rep = {}
    t = treasury(); t.to_parquet(OUT / "macro" / "treasury_cmt.parquet"); rep["treasury_cmt"] = (t.index.min(), t.index.max(), len(t))
    v = vix(); v.to_parquet(OUT / "macro" / "vix.parquet"); rep["vix"] = (v.index.min(), v.index.max(), len(v))
    e = pd.concat([eia("wti"), eia("brent"), eia("henryhub")], axis=1); e.to_parquet(OUT / "macro" / "energy_spot.parquet")
    rep["energy_spot"] = (e.index.min(), e.index.max(), len(e))
    f = ff_factors(); f.to_parquet(OUT / "macro" / "ff_factors.parquet"); rep["ff_factors"] = (f.index.min(), f.index.max(), len(f))
    fo = fomc_dates(); fo.to_parquet(OUT / "macro" / "fomc.parquet"); rep["fomc"] = (fo["date"].min(), fo["date"].max(), len(fo))
    c = cpi()
    if c is not None:
        c.to_parquet(OUT / "macro" / "cpi.parquet"); rep["cpi"] = (c["ref_month"].min(), c["ref_month"].max(), len(c))
    ev = pd.concat([earnings_events(s) for s in CIK], ignore_index=True); ev.to_parquet(OUT / "sec" / "earnings_events.parquet")
    fu = pd.concat([fundamentals(s) for s in CIK], ignore_index=True); fu.to_parquet(OUT / "sec" / "fundamentals_pit.parquet")
    for s in CIK:
        a, b = ev[ev.symbol == s], fu[fu.symbol == s]
        rep[f"earnings_{s}"] = (a["accepted_et"].min().date(), a["accepted_et"].max().date(), len(a))
        rep[f"fundamentals_{s}"] = (b["period_end"].min().date(), b["period_end"].max().date(), len(b))
    return rep, ev, fu, fo


if __name__ == "__main__":
    rep, ev, fu, fo = build_all()
    for k, (a, b, n) in rep.items():
        print(f"{k:22s} {str(a)[:10]} -> {str(b)[:10]}  n={n}")
    print(ev.groupby(["symbol", "timing"]).size().unstack(fill_value=0))
    print(fo.groupby(fo["date"].dt.year).agg(n=("date", "size"), sched=("scheduled", "sum")).T.to_string())
    print(fu[fu.symbol == "AAPL"].tail(6).to_string())
    print(fu.groupby("symbol").agg(lambda x: x.notna().sum()).T.to_string())
