"""Inference utilities for dependent, overlapping, multiply-tested financial data."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as ss

TD = 252
EULER = 0.5772156649015329


def stationary_bootstrap_idx(n: int, mean_block: float, n_boot: int, rng: np.random.Generator) -> np.ndarray:
    """Politis & Romano (1994) stationary bootstrap index matrix (n_boot x n)."""
    p = 1.0 / mean_block
    idx = np.empty((n_boot, n), dtype=np.int64)
    idx[:, 0] = rng.integers(0, n, n_boot)
    jump = rng.random((n_boot, n)) < p
    rnd = rng.integers(0, n, (n_boot, n))
    for t in range(1, n):
        idx[:, t] = np.where(jump[:, t], rnd[:, t], (idx[:, t - 1] + 1) % n)
    return idx


def boot_ci(x, stat=np.mean, mean_block: float = 10, n_boot: int = 2000, alpha: float = 0.05, seed: int = 0):
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) < 5:
        return (np.nan, np.nan)
    idx = stationary_bootstrap_idx(len(x), mean_block, n_boot, np.random.default_rng(seed))
    s = np.array([stat(x[i]) for i in idx])
    return float(np.quantile(s, alpha / 2)), float(np.quantile(s, 1 - alpha / 2))


def hac_mean_test(y, lags: int) -> dict:
    """t-test of mean(y)=0 with Newey-West (Bartlett) variance — for overlapping forward returns use lags=h-1."""
    y = np.asarray(y, dtype=float)
    y = y[~np.isnan(y)]
    n = len(y)
    if n < 10:
        return {"mean": np.nan, "t": np.nan, "p": np.nan, "n": n}
    e = y - y.mean()
    g0 = (e @ e) / n
    v = g0
    for k in range(1, min(lags, n - 1) + 1):
        v += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    se = np.sqrt(max(v, 1e-18) / n)
    t = y.mean() / se
    return {"mean": float(y.mean()), "t": float(t), "p": float(2 * ss.t.sf(abs(t), n - 1)), "n": n}


def hac_diff_test(y, cond, lags: int) -> dict:
    """Is E[y | cond] different from E[y | not cond]?  OLS of y on the indicator with HAC errors.
    This tests the *excess* over the stock's own unconditional drift, which is the relevant null for timing."""
    import statsmodels.api as sm
    y = np.asarray(y, dtype=float)
    d = np.asarray(cond, dtype=float)
    ok = ~np.isnan(y) & ~np.isnan(d)
    y, d = y[ok], d[ok]
    if d.sum() < 10 or (1 - d).sum() < 10:
        return {"diff": np.nan, "t": np.nan, "p": np.nan, "n_cond": int(d.sum())}
    m = sm.OLS(y, sm.add_constant(d)).fit(cov_type="HAC", cov_kwds={"maxlags": max(lags, 1)})
    return {"diff": float(m.params[1]), "t": float(m.tvalues[1]), "p": float(m.pvalues[1]), "n_cond": int(d.sum())}


def bh_fdr(p: np.ndarray, q: float = 0.10) -> tuple[np.ndarray, np.ndarray]:
    """Benjamini-Hochberg. Returns (reject mask, adjusted p-values)."""
    p = np.asarray(p, dtype=float)
    ok = ~np.isnan(p)
    adj = np.full(len(p), np.nan)
    m = ok.sum()
    if m == 0:
        return np.zeros(len(p), bool), adj
    order = np.argsort(p[ok])
    ranked = p[ok][order] * m / (np.arange(m) + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    tmp = np.empty(m)
    tmp[order] = np.minimum(ranked, 1.0)
    adj[ok] = tmp
    return (adj <= q) & ok, adj


def bhy_fdr(p: np.ndarray, q: float = 0.10):
    """Benjamini-Hochberg-Yekutieli (valid under arbitrary dependence)."""
    m = np.sum(~np.isnan(p))
    c = np.sum(1.0 / np.arange(1, m + 1)) if m else 1.0
    rej, adj = bh_fdr(p, q)
    adj = np.minimum(adj * c, 1.0)
    return adj <= q, adj


def sharpe(r, rf=0.0) -> float:
    x = np.asarray(r, dtype=float) - rf
    sd = x.std(ddof=1)
    return float(x.mean() / sd * np.sqrt(TD)) if sd > 0 else np.nan


def psr(r, sr_benchmark_ann: float = 0.0) -> float:
    """Probabilistic Sharpe Ratio (Bailey & Lopez de Prado 2012): P(true SR > benchmark) given skew/kurtosis."""
    x = np.asarray(r, dtype=float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 30 or x.std(ddof=1) == 0:
        return np.nan
    sr = x.mean() / x.std(ddof=1)
    sr0 = sr_benchmark_ann / np.sqrt(TD)
    g3, g4 = ss.skew(x), ss.kurtosis(x, fisher=False)
    den = np.sqrt(max(1 - g3 * sr + (g4 - 1) / 4 * sr ** 2, 1e-12))
    return float(ss.norm.cdf((sr - sr0) * np.sqrt(n - 1) / den))


def expected_max_sharpe(n_trials: int, var_trials_ann: float) -> float:
    """Expected maximum annualised Sharpe among n_trials independent zero-skill strategies whose Sharpe
    estimates have cross-sectional variance var_trials_ann (Bailey & Lopez de Prado 2014)."""
    if n_trials < 2:
        return 0.0
    a = ss.norm.ppf(1 - 1.0 / n_trials)
    b = ss.norm.ppf(1 - 1.0 / (n_trials * np.e))
    return float(np.sqrt(var_trials_ann) * ((1 - EULER) * a + EULER * b))


def deflated_sharpe(r, n_trials: int, var_trials_ann: float) -> float:
    """Deflated Sharpe Ratio: PSR against the expected best Sharpe from n_trials zero-skill attempts."""
    return psr(r, expected_max_sharpe(n_trials, var_trials_ann))


def pbo_cscv(perf: pd.DataFrame, n_splits: int = 10, metric=sharpe) -> dict:
    """Probability of Backtest Overfitting via combinatorially symmetric cross-validation
    (Bailey, Borwein, Lopez de Prado & Zhu). perf: T x N matrix of per-session returns of N configurations.
    Returns PBO = P(the in-sample best configuration ranks below the OOS median)."""
    from itertools import combinations
    X = perf.dropna(how="all").fillna(0.0).to_numpy()
    T, N = X.shape
    if N < 2:
        return {"pbo": np.nan, "n_combos": 0}
    blocks = np.array_split(np.arange(T), n_splits)
    logits = []
    for comb in combinations(range(n_splits), n_splits // 2):
        is_idx = np.concatenate([blocks[i] for i in comb])
        oos_idx = np.concatenate([blocks[i] for i in range(n_splits) if i not in comb])
        is_m = np.array([metric(X[is_idx, j]) for j in range(N)])
        oos_m = np.array([metric(X[oos_idx, j]) for j in range(N)])
        if np.all(np.isnan(is_m)):
            continue
        best = int(np.nanargmax(is_m))
        rank = (np.sum(oos_m <= oos_m[best]) ) / (N + 1.0)
        rank = min(max(rank, 1e-6), 1 - 1e-6)
        logits.append(np.log(rank / (1 - rank)))
    logits = np.array(logits)
    return {"pbo": float((logits <= 0).mean()) if len(logits) else np.nan, "n_combos": int(len(logits)),
            "median_logit": float(np.median(logits)) if len(logits) else np.nan}


def reality_check(strategy_excess: pd.DataFrame, mean_block: float = 20, n_boot: int = 2000, seed: int = 0) -> dict:
    """White (2000) Reality Check: bootstrap p-value that the best of N strategies' mean excess return over the
    benchmark is > 0 after accounting for the search across all N."""
    X = strategy_excess.dropna(how="all").fillna(0.0).to_numpy()
    T, N = X.shape
    mu = X.mean(axis=0)
    stat = np.sqrt(T) * mu.max()
    idx = stationary_bootstrap_idx(T, mean_block, n_boot, np.random.default_rng(seed))
    bs = np.array([np.sqrt(T) * (X[i].mean(axis=0) - mu).max() for i in idx])
    return {"best_mean_ann": float(mu.max() * TD), "p_value": float((bs >= stat).mean()), "n_strategies": N}


def brier(p, y) -> float:
    p, y = np.asarray(p, float), np.asarray(y, float)
    return float(np.mean((p - y) ** 2))


def reliability_table(p, y, bins: int = 10) -> pd.DataFrame:
    df = pd.DataFrame({"p": np.asarray(p, float), "y": np.asarray(y, float)}).dropna()
    df["bin"] = pd.cut(df["p"], np.linspace(0, 1, bins + 1), include_lowest=True)
    g = df.groupby("bin", observed=True).agg(n=("y", "size"), p_mean=("p", "mean"), freq=("y", "mean"))
    return g.reset_index()


def beta_posterior(wins: int, n: int, a0: float = 1.0, b0: float = 1.0, level: float = 0.90) -> dict:
    """Beta-Binomial posterior for a win probability with a uniform (or supplied) prior."""
    a, b = a0 + wins, b0 + n - wins
    lo, hi = ss.beta.ppf([(1 - level) / 2, 1 - (1 - level) / 2], a, b)
    return {"p_mean": float(a / (a + b)), "p_lo": float(lo), "p_hi": float(hi), "n": int(n)}
