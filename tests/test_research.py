"""Research layer on a SYNTHETIC store (random walks with or without a planted effect). No vendor data.

Checks: the panel is causal (truncation-invariant), the seal holds end-to-end, the scanner finds a planted
effect and stays quiet on pure noise, and the calendar/event plumbing maps dates the way the docs say.
"""
import numpy as np
import pandas as pd
import pytest

from quantlab.data import store
from quantlab.features import calendar as cal
from quantlab.research import discovery as D
from quantlab.research import panel as P
from quantlab.research.synthetic import make_store
from quantlab.signals import conditions as K


def _store(tmp_path, monkeypatch, planted=False, seed=11):
    proc = tmp_path / "processed"
    idx = make_store(proc, seed=seed, planted=planted)
    monkeypatch.setattr(store, "PROC", proc)
    monkeypatch.delenv("QUANTLAB_UNSEAL_TEST", raising=False)
    return idx


def test_panel_is_sealed_and_complete(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch)
    p = P.build_panel("XOM")
    assert p.index.max() <= store.partitions()["validation_end"]
    C, skipped = K.evaluate(p, "XOM")
    assert skipped == [] and C.shape[1] == len(K.for_stock("XOM"))
    assert (C.sum() > 0).all(), f"conditions that never fire: {list(C.columns[C.sum() == 0])}"
    L = P.labels(p)
    assert L[120].iloc[-121:].isna().all() and L[1].iloc[-2:].isna().all()     # windows crossing the seal vanish
    with pytest.raises(store.SealedDataError):
        P.build_panel("XOM", end="2021-06-30")


def test_panel_is_truncation_invariant(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch)
    cut = pd.Timestamp("2012-08-15")
    full = P.build_panel("XOM").loc[:cut]
    trunc = P.build_panel("XOM", end=cut)
    pd.testing.assert_frame_equal(full, trunc, check_exact=False, rtol=1e-9, atol=1e-12)
    a, _ = K.evaluate(full, "XOM")
    b, _ = K.evaluate(trunc, "XOM")
    pd.testing.assert_frame_equal(a, b)


def test_scanner_finds_planted_effect_and_only_that_family(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch, planted=True)
    r = D.scan("XOM", boot=100)
    hit = r[(r.condition == "cal_mon") & (r.h == 1)].iloc[0]
    assert hit.G1 and hit.G2 and hit.side == "long"
    assert hit.tr_diff == pytest.approx(0.004, abs=0.0015) and hit.tr_ci_lo > 0
    assert hit.tr_n_indep == hit.tr_n and hit.tr_mae < 0 < hit.tr_mfe
    assert hit.G2_strict
    assert not r[~r.condition.str.startswith("cal_")].G2_strict.any()   # day-of-week conditions are mechanically linked


def test_scanner_is_quiet_on_noise(tmp_path, monkeypatch):
    for seed in (1, 2):
        _store(tmp_path / str(seed), monkeypatch, planted=False, seed=seed)
        r = D.scan("XOM", boot=0)
        assert r.family_size.iloc[0] > 300
        assert (r.tr_p < 0.05).sum() > 0                    # nominal 'discoveries' exist ...
        assert r.G1.sum() < 0.05 * len(r)                   # ... few survive G1 (a cluster can: see calibration)
        assert not r.G2_strict.any()                        # ... and none the strict tier, for these seeds
    # The gates are not perfect: measured false-positive rates are in reports/tables/null_calibration_gates.csv.


def test_purge_and_embargo(tmp_path, monkeypatch):
    idx = _store(tmp_path, monkeypatch)
    p = P.build_panel("XOM")
    h, y = 20, P.labels(p)[20].to_numpy()
    last_tr = int(np.searchsorted(p.index.values, np.datetime64(store.partitions()["train_end"]), side="right")) - 1
    pos = np.arange(len(p))
    tr, va = pos + 1 + h <= last_tr, pos > last_tr + h
    assert p.index[tr][-1] < p.index[last_tr - h] and p.index[va][0] > p.index[last_tr + h - 1]
    assert not (tr & va).any()


def test_independent_count():
    m = np.zeros(30, bool); m[[0, 1, 2, 5, 6, 20]] = True
    assert D.independent_count(m, 1) == 6 and D.independent_count(m, 5) == 3 and D.independent_count(m, 25) == 1


def test_reaction_session_mapping():
    idx = pd.DatetimeIndex(["2020-01-02", "2020-01-03", "2020-01-06", "2020-01-07"])
    acc = pd.Series(pd.to_datetime(["2020-01-03 07:00", "2020-01-03 16:30", "2020-01-04 09:00", "2020-01-07 17:00"]))
    tim = pd.Series(["pre", "post", "pre", "post"])
    assert list(P.reaction_sessions(acc, tim, idx)) == [1, 2, 2, -1]
    assert list(P.since_event(4, [1])[1:]) == [0, 1, 2]


def test_rule_calendar():
    s = cal.sessions("2019-01-01", "2023-12-31")
    for closed in ("2019-04-19", "2021-01-01", "2022-06-20", "2021-12-24", "2023-01-02"):
        assert pd.Timestamp(closed) not in s
    for open_ in ("2021-12-31", "2021-06-18", "2022-12-30"):     # NYD on a Saturday is not observed; no Juneteenth before 2022
        assert pd.Timestamp(open_) in s
    assert s.to_series().groupby(s.year).size().to_dict() == {2019: 252, 2020: 253, 2021: 252, 2022: 251, 2023: 250}
    f = cal.calendar_features(s[:300], [pd.Timestamp("2019-03-20")])
    assert f.loc["2019-01-02", "tdom"] == 1 and f.loc["2019-01-31", "left"] == 0 and f.loc["2019-03-29", "left_q"] == 0
    assert f.loc["2019-03-19", "to_fomc"] == 1 and f.loc["2019-03-20", "to_fomc"] == 0 and np.isnan(f.loc["2019-03-21", "to_fomc"])
    assert f.loc["2019-04-18", "pre_holiday"] and not f.loc["2019-04-17", "pre_holiday"]
    pd.testing.assert_frame_equal(cal.calendar_features(s[:300], None).iloc[:200], cal.calendar_features(s[:200], None))


def test_profile_runs_sealed_and_basic_identities(tmp_path, monkeypatch):
    from quantlab.research import profile as R
    _store(tmp_path, monkeypatch)
    summ, dd, seas = R.profile("XOM")
    s = summ.set_index("metric")
    assert pd.Timestamp(s.loc["last", "train+validation"]) <= store.partitions()["validation_end"]
    assert s.loc["sessions", "train"] + s.loc["sessions", "validation"] == s.loc["sessions", "train+validation"]
    assert s.loc["variance_ratio_5", "train+validation"] < 0.9      # fixture closes carry transient noise: VR < 1
    assert 0.9 < R.variance_ratio(pd.Series(np.random.default_rng(0).normal(0, 0.01, 5000)), 5) < 1.1
    assert abs(s.loc["beta_spy", "train+validation"]) < 0.1                   # independent synthetic series
    assert (dd["depth"] < 0).all() and dd["depth"].is_monotonic_increasing and len(seas) == 17
    c = pd.Series([100, 120, 90, 95, 130, 100, 140.0], index=pd.bdate_range("2020-01-01", periods=7))
    t = R.drawdown_table(c, 2)
    assert list(t["depth"].round(4)) == [-0.25, round(100 / 130 - 1, 4)] and str(t["recovered"][0]) == "2020-01-07"


def test_spread_estimators_on_simulated_bars_with_known_spread():
    """They recover a 40 bp spread; at zero spread they can still read 5-20 bps - which is why they are not used
    to calibrate costs for stocks that trade at 1-5 bps."""
    from quantlab.research.profile import abdi_ranaldo, corwin_schultz
    rng = np.random.default_rng(0)
    n, steps = 3000, 390
    idx = pd.bdate_range("2000-01-03", periods=n)
    for spread, lo, hi in ((0.004, 0.003, 0.005), (0.0, 0.0, 0.0025)):
        mid = 100 * np.exp(np.cumsum(rng.normal(0, 0.012 / np.sqrt(steps), (n, steps)).ravel())).reshape(n, steps)
        h, l = pd.Series(mid.max(axis=1) * (1 + spread / 2), idx), pd.Series(mid.min(axis=1) * (1 - spread / 2), idx)
        c = pd.Series(mid[:, -1] * (1 + spread / 2 * rng.choice([-1, 1], n)), idx)
        assert lo <= corwin_schultz(h, l) <= hi and lo <= abdi_ranaldo(h, l, c) <= hi
