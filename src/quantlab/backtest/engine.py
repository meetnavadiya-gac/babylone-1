"""Daily-bar backtest engines with explicit execution timing.

Timeline for session d:
  09:30  orders created from the signal at the close of d-delay are filled at open[d] (+/- costs)
  intraday  protective stop / profit target checked against low[d] / high[d]
  16:00  mark to market at close[d]; signal for close d is computed by the caller from data <= d

Conservative conventions (documented in reports/02_methodology.md):
  * A signal at close t is never filled at close t. Baseline delay = 1 session (next open).
  * Stop gapped through at the open  -> filled at the open (worse than the stop).
  * Stop touched intraday            -> filled at the stop less extra stop slippage.
  * Stop and target both inside one bar -> the stop is assumed to have been hit first.
  * No stop/target evaluation uses the entry bar's high/low before the fill (fill is at the open, so the whole
    entry bar is live).
  * Idle cash earns the T-bill rate; costs are charged on traded notional each side.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Costs:
    side_bps: float = 5.0        # commission + half-spread + slippage per side, in bps of notional
    stop_extra_bps: float = 5.0  # additional adverse slippage on stop-market fills

    def scaled(self, k: float) -> "Costs":
        return Costs(self.side_bps * k, self.stop_extra_bps * k)


@dataclass
class Result:
    equity: pd.Series
    exposure: pd.Series
    trades: pd.DataFrame
    turnover: float               # one-way traded notional / average equity, per year
    meta: dict = field(default_factory=dict)

    @property
    def returns(self) -> pd.Series:
        return self.equity.pct_change().fillna(0.0)


TRADE_COLS = ["entry_date", "entry_px", "exit_date", "exit_px", "reason", "ret_net", "ret_gross",
              "hold_days", "mae", "mfe", "size"]


def run_rules(bars: pd.DataFrame, entry, exit_=None, size=1.0, *, stop_frac=None, target_frac=None,
              trail_frac=None, max_hold: int | None = None, costs: Costs = Costs(), rf=None, delay: int = 1,
              cooldown: int = 0, skip_mask=None) -> Result:
    """Single-position long-only rule engine.

    bars: DataFrame with columns open/high/low/close (use total-return adjusted prices).
    entry, exit_: boolean arrays known at the close of each row.
    size: scalar or array in [0, 1] — fraction of equity committed at entry (known at signal close).
    stop_frac / target_frac / trail_frac: scalar or array (value at the signal row is used), expressed as a
        fraction of the fill price. None disables.
    rf: array of per-session cash returns (same index) or None.
    skip_mask: boolean array; True at row t means the signal generated at t is dropped (missed-signal stress).
    """
    o, h, l, c = (bars[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    n = len(bars)
    idx = bars.index
    ent = np.asarray(entry, dtype=bool)
    exi = np.zeros(n, dtype=bool) if exit_ is None else np.asarray(exit_, dtype=bool)
    arr = lambda x: None if x is None else np.broadcast_to(np.asarray(x, dtype=float), (n,))
    size_a, stop_a, targ_a, trail_a = arr(size), arr(stop_frac), arr(target_frac), arr(trail_frac)
    rf_a = np.zeros(n) if rf is None else np.nan_to_num(np.asarray(rf, dtype=float))
    if skip_mask is not None:
        ent = ent & ~np.asarray(skip_mask, dtype=bool)
    if delay < 1:
        raise ValueError("delay must be >= 1: a close-of-day signal cannot be filled at that same close")
    if delay > 1:  # execution-delay stress: every signal-driven order (and its parameters) arrives k sessions late
        k = delay - 1

        def lag(x, fill):
            if x is None:
                return None
            y = np.empty(n, dtype=x.dtype)
            y[:k], y[k:] = fill, x[:-k]
            return y
        ent, exi = lag(ent, False), lag(exi, False)
        size_a, stop_a, targ_a, trail_a = (lag(None if v is None else v.astype(float), np.nan)
                                           for v in (size_a, stop_a, targ_a, trail_a))
    cs, cstop = costs.side_bps / 1e4, costs.stop_extra_bps / 1e4

    cash, shares = 1.0, 0.0
    equity, expo = np.empty(n), np.zeros(n)
    in_pos, pend_entry, pend_exit = False, -1, None
    entry_i = entry_fill = stop_px = targ_px = hi_close = trail = 0.0
    lo_seen = hi_seen = 0.0
    cool_until, traded = -1, 0.0
    trades = []

    def close_pos(i, px, reason):
        nonlocal cash, shares, in_pos, traded, cool_until
        gross = shares * px
        cash += gross * (1 - cs)
        traded += gross
        g = px / entry_fill - 1
        trades.append((idx[int(entry_i)], entry_fill, idx[i], px, reason, (px * (1 - cs)) / (entry_fill * (1 + cs)) - 1,
                       g, i - int(entry_i), lo_seen / entry_fill - 1, hi_seen / entry_fill - 1, pos_size))
        shares, in_pos = 0.0, False
        cool_until = i + cooldown - 1  # signals on the exit bar and the next cooldown-1 bars are ignored

    pos_size = 0.0
    for i in range(n):
        if np.isnan(o[i]) or np.isnan(c[i]):
            equity[i] = equity[i - 1] if i else 1.0
            continue
        # ---- open: pending exit first, then pending entry
        if in_pos and pend_exit is not None:
            close_pos(i, o[i], pend_exit)
            pend_exit = None
        if (not in_pos) and pend_entry >= 0:
            j = pend_entry
            pend_entry = -1
            eq_open = cash
            pos_size = float(np.clip(size_a[j], 0.0, 1.0)) if not np.isnan(size_a[j]) else 0.0
            if pos_size > 0:
                notional = eq_open * pos_size / (1 + cs)
                shares = notional / o[i]
                cash -= notional * (1 + cs)
                traded += notional
                in_pos, entry_i, entry_fill = True, i, o[i]
                stop_px = o[i] * (1 - stop_a[j]) if stop_a is not None and not np.isnan(stop_a[j]) else -np.inf
                targ_px = o[i] * (1 + targ_a[j]) if targ_a is not None and not np.isnan(targ_a[j]) else np.inf
                trail = trail_a[j] if trail_a is not None and not np.isnan(trail_a[j]) else np.nan
                hi_close, lo_seen, hi_seen = o[i], o[i], o[i]
        # ---- intraday: stop / target
        if in_pos:
            is_entry_bar = (i == entry_i)
            if (not is_entry_bar) and o[i] <= stop_px:
                close_pos(i, o[i] * (1 - cstop), "stop_gap")
            elif l[i] <= stop_px:
                close_pos(i, stop_px * (1 - cstop), "stop")
            elif (not is_entry_bar) and o[i] >= targ_px:
                close_pos(i, o[i], "target_gap")
            elif h[i] >= targ_px:
                close_pos(i, targ_px, "target")
            if in_pos:
                lo_seen, hi_seen = min(lo_seen, l[i]), max(hi_seen, h[i])
            else:
                lo_seen, hi_seen = min(lo_seen, l[i]), hi_seen
        # ---- close: mark, accrue, decide
        cash *= (1 + rf_a[i])
        equity[i] = cash + shares * c[i]
        expo[i] = shares * c[i] / equity[i]
        if in_pos:
            hi_close = max(hi_close, c[i])
            if not np.isnan(trail):
                stop_px = max(stop_px, hi_close * (1 - trail))
            held = i - entry_i + 1
            if i + 1 < n:
                if exi[i]:
                    pend_exit = "signal"
                elif max_hold is not None and held >= max_hold:
                    pend_exit = "time"
        elif ent[i] and i > cool_until and i + 1 < n:
            pend_entry = i
    tr = pd.DataFrame(trades, columns=TRADE_COLS)
    eq = pd.Series(equity, index=idx, name="equity")
    yrs = max(n / 252.0, 1e-9)
    return Result(eq, pd.Series(expo, index=idx, name="exposure"), tr, traded / max(eq.mean(), 1e-12) / yrs,
                  {"open_position": bool(in_pos)})


def run_weights(bars: pd.DataFrame, weight, *, costs: Costs = Costs(), rf=None, delay: int = 1,
                band: float = 0.0) -> Result:
    """Target-weight engine: weight[t] in [0,1] decided at close t is traded at open[t+delay].
    A rebalance happens only if |target - current weight| > band (limits turnover from small drifts)."""
    o, c = bars["open"].to_numpy(dtype=float), bars["close"].to_numpy(dtype=float)
    n, idx = len(bars), bars.index
    w = np.clip(np.nan_to_num(np.asarray(weight, dtype=float)), 0.0, 1.0)
    rf_a = np.zeros(n) if rf is None else np.nan_to_num(np.asarray(rf, dtype=float))
    cs = costs.side_bps / 1e4
    cash, shares, traded = 1.0, 0.0, 0.0
    equity, expo = np.empty(n), np.zeros(n)
    trades, open_tr = [], None
    for i in range(n):
        if i >= delay and not np.isnan(o[i]):
            eq_open = cash + shares * o[i]
            cur = shares * o[i] / eq_open
            tgt = w[i - delay]
            if abs(tgt - cur) > band or (tgt == 0.0 and cur > 0.0) or (cur == 0.0 and tgt > 0.0):
                d_notional = (tgt - cur) * eq_open
                fee = abs(d_notional) * cs
                if cur == 0.0 and tgt > 0.0:
                    open_tr = (i, o[i])
                shares += d_notional / o[i] if d_notional < 0 else (d_notional - fee) / o[i]
                cash -= d_notional if d_notional > 0 else d_notional + fee
                traded += abs(d_notional)
                if tgt == 0.0:
                    shares = 0.0
                    if open_tr is not None:
                        ei, epx = open_tr
                        trades.append((idx[ei], epx, idx[i], o[i], "signal", (o[i] * (1 - cs)) / (epx * (1 + cs)) - 1,
                                       o[i] / epx - 1, i - ei, np.nan, np.nan, np.nan))
                        open_tr = None
        cash *= (1 + rf_a[i])
        px = c[i] if not np.isnan(c[i]) else (c[i - 1] if i else np.nan)
        equity[i] = cash + shares * px
        expo[i] = shares * px / equity[i]
    eq = pd.Series(equity, index=idx, name="equity")
    yrs = max(n / 252.0, 1e-9)
    return Result(eq, pd.Series(expo, index=idx, name="exposure"), pd.DataFrame(trades, columns=TRADE_COLS),
                  traded / max(eq.mean(), 1e-12) / yrs, {"open_position": shares > 0})
