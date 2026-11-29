"""Per-stock research panel: one row per session, every column known at that session's close.

All prices come through the sealed loader, so a panel built without QUANTLAB_UNSEAL_TEST=1 cannot contain
anything after the validation partition. Publication lags follow reports/03_data_catalogue.md:
  * VIX                     known at the close                      -> no lag
  * Treasury yields (H.15)  published the next business day         -> one session
  * EIA spot prices         posted late; market observable live     -> one session (research convention)
  * earnings releases       EDGAR acceptance time                   -> first session that can react
  * fundamentals            first filing date                       -> first session after `available`
Labels (forward returns) are produced separately by `labels()` and are never part of the panel.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data import store
from ..data.universe import SECTOR_ETF
from ..features import calendar as cal
from ..features import core as F

HORIZONS = (1, 2, 3, 5, 10, 20, 60, 120)
PAIR = {"V": ["MA"], "XOM": ["CVX"], "WMT": ["COST", "TGT"]}     # H-SA1: laggard leg, long only


def _try_prices(sym, end=None):
    try:
        return store.load_prices(sym, end=end)
    except FileNotFoundError:
        return None


def _try_table(rel, **kw):
    try:
        return store.load_table(rel, **kw)
    except FileNotFoundError:
        return None


def reaction_sessions(accepted: pd.Series, timing: pd.Series, idx: pd.DatetimeIndex) -> np.ndarray:
    """Position in `idx` of the first session whose close reflects each release (-1 if beyond the data).
    'post' (after 16:00, or a non-session day) -> the next session; 'pre'/'intraday' -> the same day."""
    day = pd.to_datetime(accepted).dt.normalize().to_numpy()
    side = np.where(timing.to_numpy() == "post", "right", "left")
    pos = np.array([np.searchsorted(idx.values, d, side=s) for d, s in zip(day, side)], dtype=int)
    return np.where(pos < len(idx), pos, -1)


def since_event(n: int, pos) -> np.ndarray:
    """Sessions since the most recent event at or before each row (NaN before the first event)."""
    out = np.full(n, np.nan)
    last = None
    marks = set(int(p) for p in pos if p >= 0)
    for i in range(n):
        if i in marks:
            last = i
        if last is not None:
            out[i] = i - last
    return out


def build_panel(sym: str, end=None) -> pd.DataFrame:
    px = store.load_prices(sym, end=end)
    idx = px.index
    o, h, l, c, v = (px[k] for k in ("adj_open", "adj_high", "adj_low", "adj_close", "volume"))
    p = pd.DataFrame(index=idx)
    p["o"], p["h"], p["l"], p["c"] = o, h, l, c
    r1 = F.ret(c)
    p["r1"] = r1
    # ---- own price / volume
    p["sma50"], p["sma200"] = F.sma(c, 50), F.sma(c, 200)
    p["mom_12_1"] = c.shift(21) / c.shift(252) - 1.0
    p["hh55"], p["hh20"], p["hh252"] = F.rolling_high(c, 55), F.rolling_high(c, 20), F.rolling_high(c, 252)
    p["rsi2"], p["ibs"], p["streak"] = F.rsi(c, 2), F.ibs(h, l, c), F.streak(c)
    p["ret5_z"] = F.zscore(F.ret(c, 5), 252)
    rv20 = F.realized_vol(c, 20)
    p["rv20"], p["rv20_rank"] = rv20, F.expanding_pct_rank(rv20, 252)
    rng = (h - l) / c
    p["nr7"] = (rng <= rng.rolling(7, min_periods=7).min()).where(rng.rolling(7, min_periods=7).min().notna())
    atr5, atr60 = F.atr(h, l, c, 5), F.atr(h, l, c, 60)
    p["atr_ratio_prev"] = (atr5 / atr60).shift(1)
    p["gap"], p["relvol"] = F.gap(o, c), F.rel_volume(v, 20)
    # ---- market, sector, peers
    spy = _try_prices("SPY", end)
    if spy is not None:
        sc = spy["adj_close"].reindex(idx)
        p["spy_above_200"] = (sc > F.sma(sc, 200)).where(F.sma(sc, 200).notna())
        p["spy_dd252"] = F.dist_from_high(sc, 252)
        p["rs_spy_126"] = F.ret(c, 126) - F.ret(sc, 126)
        p["abn_r1"] = r1 - F.ret(sc)
    else:
        p["abn_r1"] = r1
    sec = _try_prices(SECTOR_ETF[sym], end)
    if sec is not None:
        xc = sec["adj_close"].reindex(idx)
        p["sector_above_200"] = (xc > F.sma(xc, 200)).where(F.sma(xc, 200).notna())
        p["rs_sector_126"] = F.ret(c, 126) - F.ret(xc, 126)
    if sym == "AAPL":
        q = _try_prices("QQQ", end)
        if q is not None:
            qc = q["adj_close"].reindex(idx)
            p["qqq_above_200"], p["qqq_mom_20"] = (qc > F.sma(qc, 200)).where(F.sma(qc, 200).notna()), F.ret(qc, 20)
    for peer in PAIR.get(sym, []):
        pp = _try_prices(peer, end)
        if pp is not None:
            spread = np.log(c / pp["adj_close"].reindex(idx))
            p[f"pair_z_{peer}"] = F.zscore(spread, 60)
    # ---- macro (with publication lags)
    vix = _try_table("macro/vix.parquet", end=end)
    if vix is not None:
        vc = vix["close"].reindex(idx)
        p["vix"], p["vix_rank"], p["vix_chg1"] = vc, F.expanding_pct_rank(vc, 252), vc / vc.shift(1) - 1.0
    tsy = _try_table("macro/treasury_cmt.parquet", end=end)
    if tsy is not None:
        t = tsy.reindex(idx.union(tsy.index)).ffill().reindex(idx).shift(1)      # known one session late
        p["y3m"], p["y10"] = t["y3m"], t["y10"]
        p["y10_chg20"] = t["y10"] - t["y10"].shift(20)
    if sym == "XOM":
        en = _try_table("macro/energy_spot.parquet", end=end)
        if en is not None:
            w = en["wti"].reindex(idx.union(en.index)).ffill().reindex(idx).shift(1)
            w = w.where(w > 0)                                                   # 2020-04-20 negative print
            p["oil_mom_20"], p["oil_mom_60"] = w / w.shift(20) - 1.0, w / w.shift(60) - 1.0
    # ---- calendar (rule-based; see features/calendar.py)
    # Scheduled FOMC dates are published a year or more ahead, so the whole calendar is causal and is read
    # directly rather than through the truncating loader.
    try:
        fo = pd.read_parquet(store.PROC / "macro" / "fomc.parquet")
        fdays = fo.loc[fo["scheduled"], "date"]
    except FileNotFoundError:
        fdays = None
    p = p.join(cal.calendar_features(idx, fdays))
    # "Ex-dividend month", predicted from the same calendar month one year earlier (a completed month: causal).
    ym = idx.to_period("M")
    had_div = (px["dividend"] > 0).groupby(ym).max()
    p["exdiv_month_pred"] = pd.Series(ym - 12).map(had_div).fillna(False).to_numpy(dtype=bool)
    # ---- earnings (EDGAR timestamps)
    n = len(idx)
    p["earn_react"], p["since_earn"] = False, np.nan
    ev = _try_table("sec/earnings_events.parquet", date_col="accepted_et", end=end)
    if ev is not None:
        e = ev[(ev["symbol"] == sym) & ev["primary"]]
        pos = reaction_sessions(e["accepted_et"], e["timing"], idx)
        pos = pos[pos >= 0]
        react = np.zeros(n, dtype=bool)
        react[pos] = True
        p["earn_react"], p["since_earn"] = react, since_event(n, pos)
    sig = p["abn_r1"].where(~p["earn_react"]).rolling(60, min_periods=40).std().shift(1)
    p["earn_abn_z"] = (p["abn_r1"] / sig).where(p["earn_react"])
    # ---- fundamentals: seasonal-random-walk SUE on net income, dated by first filing
    p["sue"] = np.nan
    fu = _try_table("sec/fundamentals_pit.parquet", date_col="available", end=end)
    if fu is not None:
        f = fu[fu["symbol"] == sym].sort_values("period_end")
        if "net_income" in f and f["net_income"].notna().sum() >= 13:
            d4 = f["net_income"] - f["net_income"].shift(4)
            sue = d4 / d4.rolling(8, min_periods=6).std().shift(1)
            for avail, val in zip(f["available"], sue):
                k = np.searchsorted(idx.values, np.datetime64(pd.Timestamp(avail)), side="right")
                if k < n and not np.isnan(val):
                    p.iloc[k, p.columns.get_loc("sue")] = val        # first session after the filing date
    return p


def labels(p: pd.DataFrame, horizons=HORIZONS) -> pd.DataFrame:
    """Forward returns a close-of-t signal can capture: open(t+1) -> open(t+1+h). NaN where the window runs
    past the available (sealed) data, which purges the partition boundary automatically."""
    return pd.DataFrame({h: F.fwd_ret(p["o"], h, delay=1) for h in horizons}, index=p.index)


def excursions(p: pd.DataFrame, h: int) -> tuple[pd.Series, pd.Series]:
    """Maximum adverse / favourable excursion over the holding window, relative to the entry open."""
    entry = p["o"].shift(-1)
    lo = p["l"][::-1].rolling(h, min_periods=h).min()[::-1].shift(-1)
    hi = p["h"][::-1].rolling(h, min_periods=h).max()[::-1].shift(-1)
    return lo / entry - 1.0, hi / entry - 1.0
