import numpy as np
import pandas as pd
import pytest

from quantlab.analytics import stats as S
from quantlab.backtest import metrics as M
from quantlab.data import store


def test_metrics_known_values():
    eq = pd.Series([1.0, 1.1, 0.99, 1.045, 1.2], index=pd.bdate_range("2020-01-01", periods=5))
    assert M.max_drawdown(eq) == pytest.approx(0.99 / 1.1 - 1)
    assert M.longest_underwater(eq) == 2
    assert M.max_consecutive_losses(pd.Series([0.1, -0.1, -0.2, 0.1, -0.1])) == 2
    s = M.summarize(eq)
    assert s["total_return"] == pytest.approx(0.2)


def test_bh_fdr_matches_hand_calc():
    p = np.array([0.001, 0.008, 0.039, 0.041, 0.042, 0.06, 0.074, 0.205, 0.212, 0.216])
    rej, adj = S.bh_fdr(p, 0.05)
    assert rej.sum() == 2 and adj[0] == pytest.approx(0.01)
    rej_y, _ = S.bhy_fdr(p, 0.05)
    assert rej_y.sum() <= rej.sum()


def test_hac_test_null_is_calibrated():
    rng = np.random.default_rng(1)
    rej = 0
    for _ in range(300):
        e = rng.normal(size=600)
        y = np.convolve(e, np.ones(10) / 10, mode="valid")          # overlapping 10-day sums: heavy autocorrelation
        rej += S.hac_mean_test(y, lags=9)["p"] < 0.05
    assert 0.02 < rej / 300 < 0.12                                    # near nominal 5%, not the ~40% of a naive t-test


def test_deflated_sharpe_penalises_search():
    rng = np.random.default_rng(3)
    r = rng.normal(0.0006, 0.01, 1500)
    assert S.deflated_sharpe(r, 200, 0.5) < S.psr(r, 0.0)
    assert S.expected_max_sharpe(1000, 0.25) > S.expected_max_sharpe(10, 0.25) > 0


def test_pbo_high_for_pure_noise_low_for_real_edge():
    rng = np.random.default_rng(5)
    noise = pd.DataFrame(rng.normal(0, 0.01, (1200, 40)))
    assert 0.25 < S.pbo_cscv(noise, 8)["pbo"] < 0.75
    edge = noise.copy(); edge[0] += 0.002
    assert S.pbo_cscv(edge, 8)["pbo"] < 0.1


def test_reality_check_does_not_reward_best_of_many_noise():
    rng = np.random.default_rng(9)
    noise = pd.DataFrame(rng.normal(0, 0.01, (1000, 50)))
    assert S.reality_check(noise, n_boot=300)["p_value"] > 0.05


def test_stationary_bootstrap_preserves_mean():
    rng = np.random.default_rng(2)
    x = rng.normal(0.5, 1, 2000)
    lo, hi = S.boot_ci(x, n_boot=500)
    assert lo < x.mean() < hi
    assert 0.05 < hi - lo < 0.15                          # ~ 2 * 1.96 / sqrt(2000) = 0.088


def test_test_partition_is_sealed(monkeypatch):
    monkeypatch.delenv("QUANTLAB_UNSEAL_TEST", raising=False)
    lim = store.partitions()["validation_end"]
    with pytest.raises(store.SealedDataError):
        store._cap(lim + pd.Timedelta(days=1))
    assert store._cap(None) == lim                       # default reads stop at the seal
    assert store._cap("2019-06-28") == pd.Timestamp("2019-06-28")
    monkeypatch.setenv("QUANTLAB_UNSEAL_TEST", "1")
    assert store._cap(None) is None
