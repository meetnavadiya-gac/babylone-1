"""Event-table rules, exercised on hand-built filing indices (no network, no vendor data)."""
import pandas as pd

from quantlab.data import official as o


def _idx(rows):
    df = pd.DataFrame(rows, columns=["accepted_et", "form", "items", "reportDate"])
    df["accepted_et"] = pd.to_datetime(df["accepted_et"])
    df["accessionNumber"] = [f"a{i}" for i in range(len(df))]
    df["filingDate"] = df["accepted_et"].dt.strftime("%Y-%m-%d")
    return df.sort_values("accepted_et").reset_index(drop=True)


def _primary(monkeypatch, rows, sym="TEST"):
    monkeypatch.setattr(o, "_filings", lambda s: _idx(rows))
    e = o.earnings_events(sym)
    return e[e["primary"]]


BASE = [  # three clean quarters establish the habit: pre-market, ~30 days after period end
    ("2010-04-29 08:00", "8-K", "2.02,9.01", "2010-04-29"), ("2010-05-05 12:00", "10-Q", "", "2010-03-31"),
    ("2010-07-29 08:00", "8-K", "2.02,9.01", "2010-07-29"), ("2010-08-04 12:00", "10-Q", "", "2010-06-30"),
    ("2010-10-28 08:00", "8-K", "2.02,9.01", "2010-10-28"), ("2010-11-03 12:00", "10-Q", "", "2010-09-30"),
]


def test_one_primary_release_per_fiscal_period(monkeypatch):
    rows = BASE + [
        ("2011-01-10 13:00", "8-K", "2.02", "2011-01-10"),        # pre-announcement, off-habit time of day
        ("2011-01-31 08:00", "8-K", "2.02,9.01", "2011-01-31"),   # the release
        ("2011-02-17 11:00", "8-K", "2.02,7.01", "2011-02-17"),   # analyst material before the 10-K
        ("2011-02-25 16:30", "10-K", "", "2010-12-31"),
        ("2011-03-10 08:00", "8-K", "2.02,7.01", "2011-03-10"),   # after the 10-K: cannot be the release
    ]
    p = _primary(monkeypatch, rows)
    assert len(p) == 4 and p["fiscal_period_end"].is_unique
    assert pd.Timestamp("2011-01-31 08:00") in set(p["accepted_et"])


def test_same_time_class_falls_back_to_usual_lag(monkeypatch):
    rows = BASE + [("2011-01-06 08:00", "8-K", "2.02", "2011-01-06"), ("2011-01-27 08:00", "8-K", "2.02", "2011-01-27"),
                   ("2011-02-25 16:30", "10-K", "", "2010-12-31")]
    p = _primary(monkeypatch, rows)
    assert p["accepted_et"].iloc[-1] == pd.Timestamp("2011-01-27 08:00")


def test_bad_report_date_is_repaired(monkeypatch):
    rows = BASE + [("2011-01-31 08:00", "8-K", "2.02", "2011-01-31"),
                   ("2011-02-25 16:30", "10-K", "", "2011-02-25")]   # reportDate carries the filing date
    p = _primary(monkeypatch, rows)
    assert p["fiscal_period_end"].iloc[-1] == pd.Timestamp("2010-12-31")


def test_exhibit_only_8k_used_only_when_no_item_202(monkeypatch):
    rows = BASE + [("2011-01-28 08:00", "8-K", "9.01", "2011-01-28"), ("2011-02-25 16:30", "10-K", "", "2010-12-31"),
                   ("2011-04-20 08:00", "8-K", "9.01", "2011-04-20"), ("2011-04-28 08:00", "8-K", "2.02", "2011-04-28"),
                   ("2011-05-04 12:00", "10-Q", "", "2011-03-31")]
    p = _primary(monkeypatch, rows)
    assert list(p["source"].iloc[-2:]) == ["8-K (exhibit-only)", "8-K"]
    assert p["accepted_et"].iloc[-1] == pd.Timestamp("2011-04-28 08:00")


def test_periodic_filing_is_the_event_only_for_listed_registrants(monkeypatch):
    rows = [("2010-05-07 16:30", "10-Q", "", "2010-03-31"), ("2010-08-06 16:30", "10-Q", "", "2010-06-30")]
    assert len(_primary(monkeypatch, rows, "TEST")) == 0
    p = _primary(monkeypatch, rows, "BRK-B")
    assert len(p) == 2 and set(p["source"]) == {"periodic"} and set(p["timing"]) == {"post"}


def test_latest_quarter_before_its_10q_is_filed(monkeypatch):
    rows = BASE + [("2011-01-31 08:00", "8-K", "2.02", "2011-01-31")]
    p = _primary(monkeypatch, rows)
    assert p["fiscal_period_end"].iloc[-1] == pd.Timestamp("2010-12-31")


def test_fomc_abbreviated_cross_month_headings(tmp_path, monkeypatch):
    (tmp_path / "macro").mkdir()
    h = "".join(f"<h5>{x}</h5>" for x in ["Jan/Feb 31-1 Meeting - 2017", "March 14-15 Meeting - 2017",
                                           "April/May 30-1 Meeting - 2017", "September 15 Meeting - 2017",
                                           "September 16 Meeting - 2017", "October 7 Conference Call - 2017"])
    (tmp_path / "macro" / "fomc_historical_2017.html").write_text(h)
    (tmp_path / "macro" / "fomc_calendars.html").write_text("")
    monkeypatch.setattr(o, "RAW", tmp_path)
    f = o.fomc_dates()
    assert list(f.loc[f["scheduled"], "date"].dt.strftime("%m-%d")) == ["02-01", "03-15", "05-01", "09-16"]
    assert len(f) == 6
