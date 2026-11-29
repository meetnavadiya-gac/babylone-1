"""Price-provider plumbing against a hand-built payload in the vendor's documented EOD schema (no vendor data)."""
import json

import pandas as pd
import pytest

from quantlab.data import ingest, normalize, prices, store


def _payload():
    rows = []
    for d, c, adj, div, split in (("2020-08-27", 500.04, 125.01, 0.0, 1.0), ("2020-08-28", 499.23, 124.81, 0.0, 1.0),
                                  ("2020-08-31", 129.04, 129.04, 0.0, 4.0), ("2020-09-01", 134.18, 134.18, 0.205, 1.0)):
        rows.append({"date": f"{d}T00:00:00.000Z", "close": c, "high": c * 1.01, "low": c * 0.99, "open": c * 0.995,
                     "volume": 1000, "adjClose": adj, "adjHigh": adj * 1.01, "adjLow": adj * 0.99, "adjOpen": adj * 0.995,
                     "adjVolume": 4000, "divCash": div, "splitFactor": split})
    return rows


def test_tiingo_normaliser_schema(tmp_path, monkeypatch):
    (tmp_path / "prices_tiingo").mkdir()
    (tmp_path / "prices_tiingo" / "AAPL.json").write_text(json.dumps(_payload()))
    monkeypatch.setattr(normalize, "RAW", tmp_path)
    df = normalize.tiingo("AAPL")
    assert list(df.columns) == store.PRICE_COLS and df.index.tz is None and df.index.is_monotonic_increasing
    assert df.index[0] == pd.Timestamp("2020-08-27") and df.loc["2020-08-31", "split_factor"] == 4.0
    rep = store.validate_prices(df, "AAPL")
    assert rep["n_splits"] == 1 and rep["n_dividends"] == 1 and rep["abs_ret_gt_20pct"] == 0   # adjusted series has no split jump


def test_refusal_stops_the_run_and_sends_no_real_key(monkeypatch):
    seen = {}

    def fake_get(url, params=None, headers=None, **kw):
        seen.update(headers or {})
        raise ingest.Refused(f"{url}: HTTP 403")

    monkeypatch.setattr(ingest, "http_get", fake_get)
    monkeypatch.delenv("TIINGO_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="refused the credential"):
        prices._tiingo(["AAPL"], "1999-01-01", {})
    assert seen["Authorization"] == "Token supplied-by-network-layer"
