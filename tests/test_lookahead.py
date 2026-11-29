"""Look-ahead guards.

1. Truncation invariance: a causal feature's value at row t must be identical whether or not rows > t exist.
2. Perturbation: changing future bars must not change any past engine state.
3. The forward-return label must be the only function that changes when the future changes.
"""
import numpy as np
import pandas as pd

from quantlab.backtest.engine import Costs, run_rules, run_weights
from quantlab.features import core as F

CUT = 400


def _features(b):
    c, h, l, o, v = b["close"], b["high"], b["low"], b["open"], b["volume"]
    tdom, left = F.month_end_distance(b.index)
    return pd.DataFrame({
        "ret5": F.ret(c, 5), "sma50": F.sma(c, 50), "ema20": F.ema(c, 20), "rv20": F.realized_vol(c, 20),
        "ewv": F.ewma_vol(c, 20), "atr14": F.atr(h, l, c, 14), "rsi2": F.rsi(c, 2), "rsi14": F.rsi(c, 14),
        "ibs": F.ibs(h, l, c), "z20": F.zscore(c, 20), "hh20": F.rolling_high(c, 20), "ll20": F.rolling_low(c, 20),
        "dd": F.drawdown(c), "dfh": F.dist_from_high(c, 252), "streak": F.streak(c), "gap": F.gap(o, c),
        "relvol": F.rel_volume(v, 20), "epr": F.expanding_pct_rank(F.realized_vol(c, 20), 60),
        "rpr": F.rolling_pct_rank(F.realized_vol(c, 20), 60), "beta": F.rolling_beta(F.ret(c), F.ret(o), 60),
        "tdom": tdom,
    })


def test_features_are_truncation_invariant(synth):
    full = _features(synth).iloc[:CUT]
    trunc = _features(synth.iloc[:CUT])
    pd.testing.assert_frame_equal(full, trunc, check_exact=False, rtol=1e-12, atol=1e-12)


def test_trading_days_left_uses_calendar_only(synth):
    # 'days left in month' needs the full month's calendar (known in advance) but no prices
    _, left = F.month_end_distance(synth.index)
    shuffled = synth.copy(); shuffled["close"] = shuffled["close"].to_numpy()[::-1]
    _, left2 = F.month_end_distance(shuffled.index)
    pd.testing.assert_series_equal(left, left2)


def test_forward_label_is_not_causal_and_is_execution_aligned(synth):
    lab = F.fwd_ret(synth["open"], 5, delay=1)
    assert lab.iloc[-6:].isna().all()                       # cannot be known for the last h+delay rows
    t = 100
    assert lab.iloc[t] == synth["open"].iloc[t + 6] / synth["open"].iloc[t + 1] - 1
    trunc = F.fwd_ret(synth["open"].iloc[:CUT], 5, delay=1)
    assert np.isnan(trunc.iloc[CUT - 1]) and not np.isnan(lab.iloc[CUT - 1])


def test_engine_past_is_unaffected_by_future_bars(synth):
    c = synth["close"]
    entry = (F.rsi(c, 2) < 15).fillna(False).to_numpy()
    exit_ = (c > F.sma(c, 5)).fillna(False).to_numpy()
    stop = (2.5 * F.atr(synth["high"], synth["low"], c, 14) / c).to_numpy()
    a = run_rules(synth, entry, exit_, stop_frac=stop, max_hold=10, costs=Costs())
    fut = synth.copy()
    fut.iloc[CUT:, :4] *= 3.7                                # corrupt everything after CUT
    c2 = fut["close"]
    b = run_rules(fut, (F.rsi(c2, 2) < 15).fillna(False).to_numpy(), (c2 > F.sma(c2, 5)).fillna(False).to_numpy(),
                  stop_frac=(2.5 * F.atr(fut["high"], fut["low"], c2, 14) / c2).to_numpy(), max_hold=10, costs=Costs())
    np.testing.assert_allclose(a.equity.iloc[:CUT], b.equity.iloc[:CUT], rtol=1e-12)
    w = (c > F.sma(c, 50)).astype(float).to_numpy(); w2 = (c2 > F.sma(c2, 50)).astype(float).to_numpy()
    np.testing.assert_allclose(run_weights(synth, w).equity.iloc[:CUT], run_weights(fut, w2).equity.iloc[:CUT], rtol=1e-12)


def test_same_bar_signal_cannot_capture_same_bar_move(synth):
    """A 'cheating' oracle that knows today's close-to-close return must earn nothing from it on that bar."""
    oracle = (synth["close"].pct_change() > 0).fillna(False).to_numpy()   # known only at the close
    r = run_rules(synth, oracle, max_hold=1, costs=Costs(0, 0))
    cc = synth["close"].pct_change()
    # had the engine filled at the signal bar's open/prior close, win rate would be ~100%
    assert r.trades["ret_gross"].gt(0).mean() < 0.75
    assert cc[oracle].gt(0).mean() == 1.0
