"""Performance analytics. All ratios use per-session returns and 252 sessions/year."""
from __future__ import annotations

import numpy as np
import pandas as pd

TD = 252


def drawdown_series(eq: pd.Series) -> pd.Series:
    return eq / eq.cummax() - 1.0


def max_drawdown(eq: pd.Series) -> float:
    return float(drawdown_series(eq).min())


def longest_underwater(eq: pd.Series) -> int:
    """Longest run of sessions below a prior equity peak (drawdown recovery duration; open drawdowns count)."""
    uw = (eq < eq.cummax()).to_numpy()
    best = cur = 0
    for x in uw:
        cur = cur + 1 if x else 0
        best = max(best, cur)
    return int(best)


def max_consecutive_losses(tr: pd.Series) -> int:
    best = cur = 0
    for x in tr.to_numpy():
        cur = cur + 1 if x < 0 else 0
        best = max(best, cur)
    return int(best)


def summarize(eq: pd.Series, rf: pd.Series | None = None, exposure: pd.Series | None = None,
              trades: pd.DataFrame | None = None, turnover: float | None = None) -> dict:
    eq = eq.dropna()
    r = eq.pct_change().dropna()
    n = len(r)
    if n < 2:
        return {}
    rf_ = pd.Series(0.0, index=r.index) if rf is None else rf.reindex(r.index).fillna(0.0)
    ex = r - rf_
    yrs = n / TD
    total = float(eq.iloc[-1] / eq.iloc[0] - 1)
    cagr = float((eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1)
    vol = float(r.std() * np.sqrt(TD))
    dvol = float(np.sqrt((np.minimum(ex, 0) ** 2).mean()) * np.sqrt(TD))
    mdd = max_drawdown(eq)
    out = {
        "total_return": total, "cagr": cagr, "ann_vol": vol,
        "sharpe": float(ex.mean() / r.std() * np.sqrt(TD)) if r.std() > 0 else np.nan,
        "sortino": float(ex.mean() * TD / dvol) if dvol > 0 else np.nan,
        "calmar": float(cagr / abs(mdd)) if mdd < 0 else np.nan,
        "max_drawdown": mdd, "underwater_days_max": longest_underwater(eq),
        "var95_1d": float(np.quantile(r, 0.05)), "var99_1d": float(np.quantile(r, 0.01)),
        "cvar95_1d": float(r[r <= np.quantile(r, 0.05)].mean()),
        "skew": float(r.skew()), "excess_kurtosis": float(r.kurt()),
        "worst_day": float(r.min()), "best_day": float(r.max()), "years": yrs,
    }
    if exposure is not None:
        e = float(exposure.reindex(eq.index).mean())
        out["exposure"] = e
        # return on deployed capital: excess return earned per unit of time-averaged capital at risk
        out["rodc"] = float(ex.mean() * TD / e) if e > 0 else np.nan
    if turnover is not None:
        out["turnover_py"] = turnover
    if trades is not None:
        t = trades["ret_net"].dropna() if len(trades) else pd.Series(dtype=float)
        w, lo = t[t > 0], t[t <= 0]
        out.update({
            "n_trades": int(len(t)), "trades_py": len(t) / yrs,
            "win_rate": float((t > 0).mean()) if len(t) else np.nan,
            "avg_win": float(w.mean()) if len(w) else np.nan,
            "avg_loss": float(lo.mean()) if len(lo) else np.nan,
            "profit_factor": float(w.sum() / -lo.sum()) if len(lo) and lo.sum() < 0 else np.nan,
            "expectancy": float(t.mean()) if len(t) else np.nan,
            "median_trade": float(t.median()) if len(t) else np.nan,
            "max_consec_losses": max_consecutive_losses(t) if len(t) else 0,
            "avg_hold_days": float(trades["hold_days"].mean()) if len(t) else np.nan,
            "worst_trade": float(t.min()) if len(t) else np.nan,
        })
    return out


def monthly_returns(eq: pd.Series) -> pd.DataFrame:
    m = eq.resample("ME").last().pct_change().dropna()
    t = pd.DataFrame({"y": m.index.year, "m": m.index.month, "r": m.values}).pivot(index="y", columns="m", values="r")
    t["year"] = (1 + t.fillna(0)).prod(axis=1) - 1
    return t


def capm_alpha(r: pd.Series, bench: pd.Series, rf: pd.Series | None = None, lags: int = 5) -> dict:
    """Regress strategy excess returns on benchmark excess returns; HAC (Newey-West) standard errors."""
    import statsmodels.api as sm
    df = pd.concat([r, bench], axis=1).dropna()
    df.columns = ["s", "b"]
    if rf is not None:
        f = rf.reindex(df.index).fillna(0.0)
        df = df.sub(f, axis=0)
    m = sm.OLS(df["s"], sm.add_constant(df["b"])).fit(cov_type="HAC", cov_kwds={"maxlags": lags})
    return {"alpha_ann": float(m.params["const"] * TD), "alpha_t": float(m.tvalues["const"]),
            "beta": float(m.params["b"]), "r2": float(m.rsquared), "n": int(len(df))}
