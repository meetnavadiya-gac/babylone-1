"""Execution-correctness tests on hand-built bars where the right answer is known exactly."""
import numpy as np
import pandas as pd
import pytest

from quantlab.backtest.engine import Costs, run_rules, run_weights

Z = Costs(0.0, 0.0)


def bars(rows):
    idx = pd.bdate_range("2020-01-06", periods=len(rows))
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=idx)


def test_signal_at_close_fills_next_open_not_same_close():
    b = bars([(100, 101, 99, 100), (110, 112, 109, 111), (111, 113, 110, 112), (112, 113, 111, 112)])
    r = run_rules(b, entry=[True, False, False, False], exit_=[False, True, False, False], costs=Z)
    t = r.trades.iloc[0]
    assert t.entry_px == 110 and t.entry_date == b.index[1]     # NOT 100 (the signal bar's close)
    assert t.exit_px == 111 and t.exit_date == b.index[2]       # exit signal at close 1 -> open 2
    assert r.equity.iloc[0] == pytest.approx(1.0)               # no exposure on the signal bar
    assert r.equity.iloc[-1] == pytest.approx(111 / 110)


def test_costs_charged_both_sides():
    b = bars([(100, 100, 100, 100)] * 4)
    r = run_rules(b, entry=[True, False, False, False], exit_=[False, True, False, False], costs=Costs(10, 0))
    assert r.trades.iloc[0].ret_net == pytest.approx((1 - 0.001) / (1 + 0.001) - 1)
    assert r.equity.iloc[-1] == pytest.approx((1 - 0.001) / (1 + 0.001))


def test_stop_intraday_fills_at_stop_and_gap_fills_at_open():
    b = bars([(100, 100, 100, 100), (100, 101, 99.5, 100), (100, 100.5, 94, 95), (95, 96, 94, 95)])
    r = run_rules(b, entry=[True, False, False, False], stop_frac=0.05, costs=Z)
    assert r.trades.iloc[0].reason == "stop" and r.trades.iloc[0].exit_px == pytest.approx(95.0)
    g = bars([(100, 100, 100, 100), (100, 101, 99.5, 100), (90, 91, 89, 90), (90, 91, 89, 90)])
    r = run_rules(g, entry=[True, False, False, False], stop_frac=0.05, costs=Z)
    assert r.trades.iloc[0].reason == "stop_gap" and r.trades.iloc[0].exit_px == pytest.approx(90.0)  # worse than 95


def test_stop_and_target_same_bar_assumes_stop_first():
    b = bars([(100, 100, 100, 100), (100, 100, 100, 100), (100, 110, 90, 100), (100, 100, 100, 100)])
    r = run_rules(b, entry=[True, False, False, False], stop_frac=0.05, target_frac=0.05, costs=Z)
    assert r.trades.iloc[0].reason == "stop"


def test_stop_extra_slippage_applied():
    b = bars([(100, 100, 100, 100), (100, 100, 100, 100), (100, 100, 94, 95), (95, 95, 95, 95)])
    r = run_rules(b, entry=[True, False, False, False], stop_frac=0.05, costs=Costs(0, 20))
    assert r.trades.iloc[0].exit_px == pytest.approx(95 * (1 - 0.002))


def test_max_hold_and_no_reentry_while_in_position():
    b = bars([(100, 100, 100, 100)] * 8)
    r = run_rules(b, entry=[True] * 8, max_hold=2, costs=Z)
    assert list(r.trades.hold_days) == [2, 2]            # entries at opens 1 and 4, exits at opens 3 and 6
    assert list(r.trades.entry_date) == [b.index[1], b.index[4]]


def test_delay_stress_shifts_fill_by_one_more_session():
    b = bars([(100, 100, 100, 100), (101, 101, 101, 101), (102, 102, 102, 102), (103, 103, 103, 103), (104, 104, 104, 104)])
    r = run_rules(b, entry=[True, False, False, False, False], max_hold=1, costs=Z, delay=2)
    assert r.trades.iloc[0].entry_px == 102
    with pytest.raises(ValueError):
        run_rules(b, entry=[True, False, False, False, False], delay=0)


def test_trailing_stop_ratchets_on_closes():
    b = bars([(100, 100, 100, 100), (100, 100, 100, 100), (100, 121, 100, 120), (120, 120, 107, 110), (110, 110, 110, 110)])
    r = run_rules(b, entry=[True, False, False, False, False], trail_frac=0.10, costs=Z)
    t = r.trades.iloc[0]
    assert t.reason == "stop" and t.exit_px == pytest.approx(108.0)  # 120 * 0.9


def test_cash_earns_rf_only_when_idle_and_equity_identity():
    b = bars([(100, 100, 100, 100)] * 5)
    r = run_rules(b, entry=[False] * 5, costs=Z, rf=[0.001] * 5)
    assert r.equity.iloc[-1] == pytest.approx(1.001 ** 5)
    assert (r.exposure == 0).all()


def test_weights_engine_matches_buy_and_hold_open_to_close():
    b = bars([(100, 101, 99, 100), (102, 103, 101, 103), (103, 106, 103, 105), (105, 108, 104, 107)])
    r = run_weights(b, [1, 1, 1, 1], costs=Z)
    assert r.equity.iloc[0] == pytest.approx(1.0)                 # not invested on the signal bar
    assert r.equity.iloc[-1] == pytest.approx(107 / 102)          # bought at open of bar 1
    half = run_weights(b, [0.5] * 4, costs=Z, band=1.0)
    assert half.equity.iloc[-1] == pytest.approx(1 + 0.5 * (107 / 102 - 1))


def test_weights_engine_never_levered_and_charges_costs():
    b = bars([(100, 100, 100, 100)] * 6)
    r = run_weights(b, [1, 0, 1, 0, 1, 0], costs=Costs(10, 0))
    assert (r.exposure <= 1.0 + 1e-12).all()
    assert r.equity.iloc[-1] < 1.0 and len(r.trades) == 2


def test_missed_signal_mask(synth):
    e = np.zeros(len(synth), bool); e[::20] = True
    full = run_rules(synth, e, max_hold=5, costs=Z)
    skip = np.zeros(len(synth), bool); skip[::40] = True
    part = run_rules(synth, e, max_hold=5, costs=Z, skip_mask=skip)
    assert len(part.trades) == len(full.trades) // 2
