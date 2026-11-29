"""How often do the discovery gates fire when there is nothing to find?

Runs the full scanner on SYNTHETIC universes with zero predictability (i.i.d. Gaussian, and GARCH with
fat-tailed shocks) and records, per universe: the nominal rejection rate of the HAC difference test by horizon,
and how many tests / distinct conditions pass G1 and G2. This measures the procedure, not the market.

Run:  python -m quantlab.research.null_calibration --n 100
"""
from __future__ import annotations

import argparse
import shutil
import tempfile
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

KEEP = ["condition", "h", "tr_n_indep", "tr_p", "tr_q_bh", "tr_q_bhy", "tr_t", "tr_diff", "tr_subperiods_same_sign",
        "tr_trim_same_sign", "va_diff", "va_mean", "va_uncond_mean", "va_ev_net", "va_t", "G1", "G2"]


def one(args):
    seed, garch, sym, *rest = args
    bps = rest[0] if rest else 0.0
    warnings.filterwarnings("ignore")
    from ..data import store
    from . import discovery as D
    from .synthetic import make_store
    root = Path(tempfile.mkdtemp(prefix="quantlab_null_"))
    try:
        make_store(root, seed=seed, garch=garch, sym=sym, planted=bps > 0, planted_bps=bps)
        store.PROC = root
        r = D.scan(sym, boot=0)[KEEP].copy()
    finally:
        shutil.rmtree(root, ignore_errors=True)
    r.insert(0, "universe", seed)
    r.insert(1, "garch", garch)
    return r


def run(n: int, workers: int = 4, sym: str = "XOM") -> pd.DataFrame:
    jobs = [(1000 + k, g, sym) for g in (False, True) for k in range(n)]
    with ProcessPoolExecutor(workers) as ex:
        return pd.concat(list(ex.map(one, jobs)), ignore_index=True)


def strict(r: pd.DataFrame) -> pd.Series:
    from .discovery import strict_tier
    return strict_tier(r)


def power(n: int, sizes=(10.0, 20.0, 30.0), workers: int = 4, sym: str = "XOM") -> pd.DataFrame:
    """Detection rate of a planted Monday-close effect (h = 1) of a given size, GARCH universes."""
    jobs = [(5000 + k, True, sym, b) for b in sizes for k in range(n)]
    with ProcessPoolExecutor(workers) as ex:
        out = []
        for (seed, _, _, b), r in zip(jobs, ex.map(one, jobs)):
            hit = r[(r["condition"] == "cal_mon") & (r["h"] == 1)]
            out.append({"planted_bps": b, "G1": bool(hit["G1"].iloc[0]), "G2": bool(hit["G2"].iloc[0]),
                        "G2_strict": bool(strict(hit).iloc[0])})
    return pd.DataFrame(out).groupby("planted_bps").mean()


def summarise(r: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    by_h = (r.assign(rej=r["tr_p"] < 0.05).groupby(["garch", "h"])["rej"].mean().unstack(0)
            .rename(columns={False: "iid_normal", True: "garch_t"}))
    g = r.groupby(["garch", "universe"])
    r = r.assign(G2s=strict(r))
    g = r.groupby(["garch", "universe"])
    u = pd.DataFrame({"g1_tests": g["G1"].sum(), "g2_tests": g["G2"].sum(), "g2s_tests": g["G2s"].sum(),
                      "g1_conditions": g.apply(lambda x: x.loc[x["G1"], "condition"].nunique()),
                      "g2_conditions": g.apply(lambda x: x.loc[x["G2"], "condition"].nunique())})
    per = u.groupby("garch").agg(universes=("g1_tests", "size"), any_g1=("g1_tests", lambda x: (x > 0).mean()),
                                 any_g2=("g2_tests", lambda x: (x > 0).mean()),
                                 any_g2_strict=("g2s_tests", lambda x: (x > 0).mean()), mean_g1_tests=("g1_tests", "mean"),
                                 mean_g1_conditions=("g1_conditions", "mean"), mean_g2_tests=("g2_tests", "mean"),
                                 mean_g2_conditions=("g2_conditions", "mean"), max_g2_tests=("g2_tests", "max"))
    return by_h, per.rename(index={False: "iid_normal", True: "garch_t"})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--out", default=None)
    ap.add_argument("--power", type=int, default=0, help="universes per planted effect size")
    a = ap.parse_args()
    tables = Path(__file__).resolve().parents[3] / "reports" / "tables"
    if a.n:
        res = run(a.n)
        if a.out:
            res.to_parquet(a.out)
        by_h, per = summarise(res)
        by_h.round(4).to_csv(tables / "null_calibration_hac_rejection_by_horizon.csv")
        per.round(4).T.to_csv(tables / "null_calibration_gates.csv")
        print(by_h.round(3).to_string())
        print(per.round(3).T.to_string())
    if a.power:
        pw = power(a.power)
        pw.round(3).to_csv(tables / "null_calibration_power.csv")
        print(pw.round(3).to_string())
