"""Causal feature library.

Contract: every function returns a Series/array aligned to the input index whose value at row t depends only
on rows <= t. tests/test_lookahead.py enforces this by truncation-invariance for every registered feature.
Prices passed in are total-return adjusted unless stated otherwise.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

TD = 252


def ret(c: pd.Series, n: int = 1) -> pd.Series:
    return c / c.shift(n) - 1.0


def logret(c: pd.Series) -> pd.Series:
    return np.log(c / c.shift(1))


def sma(c: pd.Series, n: int) -> pd.Series:
    return c.rolling(n, min_periods=n).mean()


def ema(c: pd.Series, n: int) -> pd.Series:
    return c.ewm(span=n, adjust=False, min_periods=n).mean()


def realized_vol(c: pd.Series, n: int = 20) -> pd.Series:
    return logret(c).rolling(n, min_periods=n).std() * np.sqrt(TD)


def ewma_vol(c: pd.Series, halflife: int = 20) -> pd.Series:
    r = logret(c)
    return np.sqrt((r ** 2).ewm(halflife=halflife, adjust=False, min_periods=halflife).mean() * TD)


def true_range(h, l, c) -> pd.Series:
    pc = c.shift(1)
    return pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)


def atr(h, l, c, n: int = 14) -> pd.Series:
    return true_range(h, l, c).rolling(n, min_periods=n).mean()


def rsi(c: pd.Series, n: int = 14) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def ibs(h, l, c) -> pd.Series:
    """Internal bar strength: where the close sits in the day's range (0 = low, 1 = high)."""
    rng = (h - l).replace(0, np.nan)
    return ((c - l) / rng).fillna(0.5)


def zscore(x: pd.Series, n: int) -> pd.Series:
    m = x.rolling(n, min_periods=n).mean()
    s = x.rolling(n, min_periods=n).std()
    return (x - m) / s.replace(0, np.nan)


def rolling_high(c: pd.Series, n: int) -> pd.Series:
    """Highest value over the PRIOR n rows (excludes today), for breakout tests."""
    return c.shift(1).rolling(n, min_periods=n).max()


def rolling_low(c: pd.Series, n: int) -> pd.Series:
    return c.shift(1).rolling(n, min_periods=n).min()


def drawdown(c: pd.Series) -> pd.Series:
    return c / c.cummax() - 1.0


def dist_from_high(c: pd.Series, n: int = 252) -> pd.Series:
    return c / c.rolling(n, min_periods=n // 2).max() - 1.0


def streak(c: pd.Series) -> pd.Series:
    """Signed count of consecutive up (+) / down (-) closes ending today."""
    s = np.sign(c.diff().fillna(0.0)).to_numpy()
    out = np.zeros(len(s))
    for i in range(1, len(s)):
        out[i] = out[i - 1] + s[i] if s[i] != 0 and np.sign(out[i - 1]) == s[i] else s[i]
    return pd.Series(out, index=c.index)


def gap(o: pd.Series, c: pd.Series) -> pd.Series:
    return o / c.shift(1) - 1.0


def overnight_intraday(o, c):
    return o / c.shift(1) - 1.0, c / o - 1.0


def rel_volume(v: pd.Series, n: int = 20) -> pd.Series:
    """Today's volume relative to the median of the PRIOR n sessions."""
    return v / v.shift(1).rolling(n, min_periods=n).median()


def rolling_beta(r: pd.Series, m: pd.Series, n: int = 126) -> pd.Series:
    cov = r.rolling(n, min_periods=n).cov(m)
    return cov / m.rolling(n, min_periods=n).var()


def expanding_pct_rank(x: pd.Series, min_periods: int = 252) -> pd.Series:
    """Percentile of today's value within all history up to and including today (no future data)."""
    v = x.to_numpy(dtype=float)
    out = np.full(len(v), np.nan)
    import bisect
    hist: list[float] = []
    for i, a in enumerate(v):
        if np.isnan(a):
            continue
        bisect.insort(hist, a)
        if len(hist) >= min_periods:
            out[i] = bisect.bisect_right(hist, a) / len(hist)
    return pd.Series(out, index=x.index)


def rolling_pct_rank(x: pd.Series, n: int) -> pd.Series:
    return x.rolling(n, min_periods=n).apply(lambda w: (w <= w[-1]).mean(), raw=True)


def fwd_ret(c_exec: pd.Series, h: int, delay: int = 1) -> pd.Series:
    """LABEL (not a feature): return from the execution price at t+delay to the same price h sessions later.

    With c_exec = adjusted open and delay=1 this is the open(t+1) -> open(t+1+h) return a signal formed at
    close t can actually capture. Never use as an input feature.
    """
    return c_exec.shift(-(delay + h)) / c_exec.shift(-delay) - 1.0


def month_end_distance(idx: pd.DatetimeIndex) -> tuple[pd.Series, pd.Series]:
    """(trading day of month counted from 1, trading days remaining in month). The second uses only the
    exchange calendar, which is known in advance, so it is causal."""
    s = pd.Series(1, index=idx)
    ym = idx.to_period("M")
    tdom = s.groupby(ym).cumsum()
    left = s.groupby(ym).transform("size") - tdom
    return tdom, left
