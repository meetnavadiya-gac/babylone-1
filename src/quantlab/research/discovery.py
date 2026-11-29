"""Edge discovery under the pre-registered protocol (reports/02_validation_framework.md, section 3).

For every registered condition C and horizon h:
  label   open(t+1) -> open(t+1+h)
  null    E[r | C] = E[r | not C]   (excess over the stock's own drift; OLS on the indicator, HAC lags h-1)
  G1      train only:  >= 30 independent occurrences, HAC p < 0.05, BH-FDR q <= 0.10 within the stock's family,
          same sign in >= 2 of 3 equal train sub-periods, sign survives 1 % trimming
  G2      validation:  same sign as train and positive expected value net of baseline costs
  G2_strict            G2 + BHY q <= 0.10 in train + one-sided validation p < 0.10   (Amendment 1)
The test partition is never read: prices come through the sealed loader, so labels whose window would cross
2020-12-31 are NaN and drop out. Rows whose label window crosses the train/validation boundary are purged from
train, and the first h validation sessions are embargoed.

Run:  python -m quantlab.research.discovery            (all six stocks; writes reports/tables/discovery_*.csv
                                                         and appends to reports/tables/trial_log.csv)
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd

from ..analytics import stats as S
from ..data import store
from ..data.universe import TARGETS
from ..signals import conditions as K
from . import panel as P

ROOT = Path(__file__).resolve().parents[3]
TABLES = ROOT / "reports" / "tables"
ROUND_TRIP = 2 * 5.0 / 1e4          # baseline cost: 5 bps per side
MIN_INDEP, ALPHA, FDR_Q = 30, 0.05, 0.10


def independent_count(mask: np.ndarray, h: int) -> int:
    """Occurrences that could be traded one at a time: after taking one, skip the next h-1 sessions."""
    n, i, pos = 0, -10 ** 9, np.flatnonzero(mask)
    for k in pos:
        if k - i >= h:
            n, i = n + 1, k
    return n


def _diff(y, d):
    a, b = y[d], y[~d]
    return (a.mean() - b.mean()) if len(a) and len(b) else np.nan


def evaluate_one(y: np.ndarray, d: np.ndarray, h: int, boot: int = 500) -> dict:
    """Statistics for one (condition, horizon) on one partition. y = labels, d = condition (aligned, no NaN)."""
    yc = y[d]
    out = {"n": int(d.sum()), "n_indep": independent_count(d, h), "n_total": int(len(y))}
    if out["n"] < 10 or (len(y) - out["n"]) < 10:
        return out | {"p": np.nan}
    t = S.hac_diff_test(y, d.astype(float), lags=h - 1)
    lo, hi = S.boot_ci(yc, mean_block=max(h, 2), n_boot=boot) if boot else (np.nan, np.nan)
    win, loss = yc[yc > 0], yc[yc <= 0]
    q1, q99 = np.quantile(y, [0.01, 0.99])
    keep = (y >= q1) & (y <= q99)
    thirds = np.array_split(np.arange(len(y)), 3)
    sub = [np.sign(_diff(y[i], d[i])) for i in thirds]
    sgn = np.sign(t["diff"])
    return out | {
        "mean": float(yc.mean()), "median": float(np.median(yc)), "uncond_mean": float(y.mean()),
        "diff": t["diff"], "t": t["t"], "p": t["p"], "p_up": float((yc > 0).mean()),
        "avg_win": float(win.mean()) if len(win) else np.nan, "avg_loss": float(loss.mean()) if len(loss) else np.nan,
        "ev_net": float(yc.mean() - ROUND_TRIP), "ci_lo": lo, "ci_hi": hi,
        "subperiods_same_sign": int(sum(s == sgn for s in sub)),
        "trim_same_sign": bool(np.sign(_diff(y[keep], d[keep])) == sgn),
    }


def strict_tier(r: pd.DataFrame) -> pd.Series:
    """Amendment 1 (made before any price data; reports/04_hypothesis_registry.md, section 4): the registered
    G2, plus BHY q <= 0.10 in train, plus a one-sided validation test in the train direction at p < 0.10
    (HAC |t| > 1.282). Only these survivors may seed a strategy. Under a no-edge null the registered G2 passes
    something in ~13 % of synthetic stocks; this tier in ~2 %."""
    return (r["G2"] & (r["tr_q_bhy"] <= FDR_Q)
            & (np.sign(r["va_t"]) == np.sign(r["tr_diff"])) & (r["va_t"].abs() > 1.282))


def scan(sym: str, boot: int = 500) -> pd.DataFrame:
    """One row per (condition, horizon) with train statistics, gate G1, validation statistics and gate G2."""
    parts = store.partitions()
    p = P.build_panel(sym)                                   # sealed: nothing after validation_end
    C, skipped = K.evaluate(p, sym)
    L = P.labels(p)
    idx = p.index
    hyp = {c.name: c.hyp for c in K.REGISTRY}
    rows = []
    for h in P.HORIZONS:
        y = L[h].to_numpy()
        pos = np.arange(len(idx))
        last_tr = int(np.searchsorted(idx.values, np.datetime64(parts["train_end"]), side="right")) - 1
        tr = (pos + 1 + h <= last_tr) & ~np.isnan(y)         # purge: whole label window inside train
        va = (pos > last_tr + h) & ~np.isnan(y)              # embargo: skip the first h validation sessions
        mae, mfe = P.excursions(p, h)
        for name in C.columns:
            d = C[name].to_numpy()
            a = evaluate_one(y[tr], d[tr], h, boot)
            b = evaluate_one(y[va], d[va], h, 0)
            m = tr & d
            rows.append({"symbol": sym, "condition": name, "hyp": hyp[name], "h": h}
                        | {f"tr_{k}": v for k, v in a.items()}
                        | {"tr_mae": float(np.nanmean(mae.to_numpy()[m])) if m.any() else np.nan,
                           "tr_mfe": float(np.nanmean(mfe.to_numpy()[m])) if m.any() else np.nan}
                        | {f"va_{k}": b.get(k, np.nan) for k in ("n", "n_indep", "mean", "uncond_mean", "diff", "t", "p",
                                                                 "p_up", "ev_net")})
    r = pd.DataFrame(rows)
    rej, adj = S.bh_fdr(r["tr_p"].to_numpy(), FDR_Q)
    _, adj_y = S.bhy_fdr(r["tr_p"].to_numpy(), FDR_Q)
    r["tr_q_bh"], r["tr_q_bhy"], r["family_size"] = adj, adj_y, int(r["tr_p"].notna().sum())
    r["G1"] = ((r["tr_n_indep"] >= MIN_INDEP) & (r["tr_p"] < ALPHA) & (r["tr_q_bh"] <= FDR_Q)
               & (r["tr_subperiods_same_sign"] >= 2) & (r["tr_trim_same_sign"] == True))  # noqa: E712
    same = np.sign(r["va_diff"]) == np.sign(r["tr_diff"])
    # Long side: the conditional trade must pay for itself. Avoid side (negative excess): stepping aside for the
    # window must save more than the round trip it costs to step out and back in.
    pays = np.where(r["tr_diff"] > 0, r["va_ev_net"] > 0, (r["va_uncond_mean"] - r["va_mean"]) > ROUND_TRIP)
    r["side"] = np.where(r["tr_diff"] > 0, "long", "avoid")
    r["G2"] = r["G1"] & same & pays
    r["G2_strict"] = strict_tier(r)
    r.attrs["skipped"] = skipped
    return r


def log_trials(r: pd.DataFrame, stage: str = "discovery") -> int:
    """Append one line per test actually run to the trial log; returns the running total."""
    TABLES.mkdir(parents=True, exist_ok=True)
    path = TABLES / "trial_log.csv"
    t = r.loc[r["tr_p"].notna(), ["symbol", "condition", "h"]].copy()
    t.insert(0, "stage", stage)
    t["logged_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    old = pd.read_csv(path) if path.exists() else pd.DataFrame(columns=t.columns)
    new = pd.concat([old, t], ignore_index=True).drop_duplicates(["stage", "symbol", "condition", "h"], keep="first")
    new.to_csv(path, index=False)
    return len(new)


def main():
    summary = []
    for sym in TARGETS:
        r = scan(sym)
        r.to_csv(TABLES / f"discovery_{store.fname(sym)}.csv", index=False)
        total = log_trials(r)
        summary.append({"symbol": sym, "tests": int(r["tr_p"].notna().sum()), "nominal_p<0.05": int((r["tr_p"] < ALPHA).sum()),
                        "G1": int(r["G1"].sum()), "G2": int(r["G2"].sum()), "G2_strict": int(r["G2_strict"].sum()),
                        "G2_strict_conditions": int(r.loc[r["G2_strict"], "condition"].nunique()), "skipped": ",".join(r.attrs["skipped"])})
        print(summary[-1])
    pd.DataFrame(summary).to_csv(TABLES / "discovery_summary.csv", index=False)
    print("trial counter:", total)


if __name__ == "__main__":
    main()
