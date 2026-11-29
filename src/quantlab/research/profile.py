"""Phase Three - behavioural profile of each stock, on train + validation data only (<= 2020-12-31).

Descriptive, not a search: nothing here is a tradable claim and nothing is selected on. The numbers set
expectations (how much drift, how fat the tails, how much of the return arrives overnight, how large an
earnings day is, what a round trip plausibly cost in each era) before any strategy is examined.

Run:  python -m quantlab.research.profile      -> reports/tables/profile_summary.csv, profile_drawdowns.csv,
                                                  profile_seasonality.csv
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..backtest import metrics as M
from ..data import store
from ..data.universe import SECTOR_ETF, TARGETS
from . import panel as P

ROOT = Path(__file__).resolve().parents[3]
TABLES = ROOT / "reports" / "tables"
TD = 252


def variance_ratio(r: pd.Series, q: int) -> float:
    """Lo-MacKinlay variance ratio of q-session to 1-session log returns (1 = random walk; <1 mean-reverting)."""
    r = r.dropna().to_numpy()
    if len(r) < 10 * q:
        return np.nan
    rq = np.convolve(r, np.ones(q), mode="valid")
    return float(rq.var(ddof=1) / (q * r.var(ddof=1)))


def corwin_schultz(h: pd.Series, l: pd.Series) -> float:
    """Corwin & Schultz (2012) high-low spread estimate, pooled: the mean of the UNCLIPPED two-day estimates,
    floored at zero once at the end. (Zeroing negative two-day estimates before averaging, as is common, biases
    the result upward by tens of basis points - far more than a mega-cap spread.) Ratios only, so adjusted
    prices are fine.

    Resolution, measured on simulated bars with a known spread (tests/test_research.py): roughly +/- 5-20 bps.
    Good enough to say whether a spread was tens of basis points; unable to resolve the 1-5 bps these stocks
    trade at today. The cost model therefore rests on stated assumptions and stress multiples, not on this."""
    lh = np.log(h / l) ** 2
    beta = lh + lh.shift(1)
    gamma = np.log(pd.concat([h, h.shift(1)], axis=1).max(axis=1) / pd.concat([l, l.shift(1)], axis=1).min(axis=1)) ** 2
    k = 3 - 2 * np.sqrt(2)
    alpha = (np.sqrt(2 * beta) - np.sqrt(beta)) / k - np.sqrt(gamma / k)
    return float(max((2 * (np.exp(alpha) - 1) / (1 + np.exp(alpha))).mean(), 0.0))


def abdi_ranaldo(h: pd.Series, l: pd.Series, c: pd.Series) -> float:
    """Abdi & Ranaldo (2017) close-high-low spread estimate, pooled over the sample. Same resolution caveat."""
    eta, lc = (np.log(h) + np.log(l)) / 2, np.log(c)
    return float(2 * np.sqrt(max(((lc - eta) * (lc - eta.shift(-1))).mean(), 0.0)))


def drawdown_table(c: pd.Series, top: int = 5) -> pd.DataFrame:
    dd = c / c.cummax() - 1
    rows, d = [], dd.copy()
    for _ in range(top):
        if d.min() >= 0:
            break
        trough = d.idxmin()
        peak = c.loc[:trough].idxmax()
        after = c.loc[trough:]
        rec = after[after >= c.loc[peak]].index.min()
        rows.append({"peak": peak.date(), "trough": trough.date(), "depth": float(dd.loc[trough]),
                     "sessions_to_trough": int(c.index.get_loc(trough) - c.index.get_loc(peak)),
                     "recovered": rec.date() if pd.notna(rec) else None})
        d.loc[peak:(rec if pd.notna(rec) else d.index[-1])] = 0.0
    return pd.DataFrame(rows)


def _block(p: pd.DataFrame, spy: pd.Series | None, sec: pd.Series | None) -> dict:
    c, o = p["c"], p["o"]
    r = c.pct_change().dropna()
    lr = np.log(c).diff().dropna()
    on, intra = (o / c.shift(1) - 1).dropna(), (c / o - 1).dropna()
    yrs = len(r) / TD
    out = {
        "first": p.index[0].date(), "last": p.index[-1].date(), "sessions": len(p),
        "cagr": float((c.iloc[-1] / c.iloc[0]) ** (1 / yrs) - 1), "ann_vol": float(r.std() * np.sqrt(TD)),
        "max_drawdown": M.max_drawdown(c), "underwater_days_max": M.longest_underwater(c),
        "skew": float(r.skew()), "excess_kurtosis": float(r.kurt()), "worst_day": float(r.min()), "best_day": float(r.max()),
        "share_up_days": float((r > 0).mean()), "share_abs_gt_3pct": float((r.abs() > 0.03).mean()),
        "autocorr_1": float(lr.autocorr(1)), "autocorr_5": float(lr.autocorr(5)),
        "variance_ratio_5": variance_ratio(lr, 5), "variance_ratio_20": variance_ratio(lr, 20),
        "abs_ret_autocorr_1": float(lr.abs().autocorr(1)), "abs_ret_autocorr_20": float(lr.abs().autocorr(20)),
        "overnight_ann_mean": float(on.mean() * TD), "intraday_ann_mean": float(intra.mean() * TD),
        "overnight_ann_vol": float(on.std() * np.sqrt(TD)), "intraday_ann_vol": float(intra.std() * np.sqrt(TD)),
        "share_gap_abs_gt_1pct": float((p["gap"].abs() > 0.01).mean()),
        "spread_cs_bps": corwin_schultz(p["h"], p["l"]) * 1e4,
        "spread_ar_bps": abdi_ranaldo(p["h"], p["l"], p["c"]) * 1e4,
    }
    for name, b in (("spy", spy), ("sector", sec)):
        if b is not None:
            x = pd.concat([r, b.pct_change()], axis=1, sort=True).dropna()
            x.columns = ["s", "b"]
            beta = x["s"].cov(x["b"]) / x["b"].var()
            out |= {f"beta_{name}": float(beta), f"corr_{name}": float(x["s"].corr(x["b"])),
                    f"idio_var_share_{name}": float(1 - x["s"].corr(x["b"]) ** 2)}
    e = p["earn_react"].reindex(r.index).fillna(False).astype(bool)
    if e.sum() >= 8:
        out |= {"earnings_days": int(e.sum()), "earn_mean_abs_move": float(r[e].abs().mean()),
                "normal_mean_abs_move": float(r[~e].abs().mean()),
                "earn_share_of_variance": float((r[e] ** 2).sum() / (r ** 2).sum()),
                "earn_share_up": float((r[e] > 0).mean())}
    return out


def profile(sym: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    parts = store.partitions()
    p = P.build_panel(sym)                               # sealed
    load = lambda s: (lambda d: None if d is None else d["adj_close"].reindex(p.index))(P._try_prices(s))
    spy, sec = load("SPY"), load(SECTOR_ETF[sym])
    cut = lambda x, a, b: None if x is None else x.loc[a:b]
    spans = {"train+validation": (None, parts["validation_end"]), "train": (None, parts["train_end"]),
             "validation": (parts["train_end"] + pd.Timedelta(days=1), parts["validation_end"])}
    summ = pd.DataFrame({k: _block(p.loc[a:b], cut(spy, a, b), cut(sec, a, b)) for k, (a, b) in spans.items()})
    summ.insert(0, "symbol", sym)
    dd = drawdown_table(p["c"])
    dd.insert(0, "symbol", sym)
    r = p["c"].pct_change()
    seas = pd.concat([r.groupby(p.index.month).mean().rename(lambda m: f"month_{m:02d}") * 21,
                      r.groupby(p.index.dayofweek).mean().rename(lambda d: f"dow_{d}") * 1e4])
    seas = seas.rename("value").reset_index().rename(columns={"index": "bucket"})
    seas.insert(0, "symbol", sym)
    return summ.reset_index().rename(columns={"index": "metric"}), dd, seas


def main():
    S, D, Z = [], [], []
    for sym in TARGETS:
        s, d, z = profile(sym)
        S.append(s); D.append(d); Z.append(z)
        print(sym, "profiled")
    TABLES.mkdir(parents=True, exist_ok=True)
    pd.concat(S).to_csv(TABLES / "profile_summary.csv", index=False)
    pd.concat(D).to_csv(TABLES / "profile_drawdowns.csv", index=False)
    pd.concat(Z).to_csv(TABLES / "profile_seasonality.csv", index=False)


if __name__ == "__main__":
    main()
