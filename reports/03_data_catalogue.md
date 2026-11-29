# Phase Two — Data Catalogue

Endpoint of history: **Friday 27 November 2026** (last completed U.S. session before this work began on
Sunday 29 November 2026; a half-day session after Thanksgiving).

Legend — **Status**: ✅ ingested and normalised · ⏳ awaiting a decision/credential · ❌ not obtainable here.

## 1. Ingested (official, public-domain sources)

| Dataset | Source | Coverage obtained | Freq. | Publication timing → how it is lagged | Reliability | Limitations | Status |
|---|---|---|---|---|---|---|---|
| Treasury constant-maturity yields (1m–30y) | Federal Reserve H.15 data download | 1990-01-02 → 2026-11-25 (9,231 rows; 1-month from 2001, 20-year gap 1987–93) | daily | Published the next business day → used with a one-session lag | Primary source | Par-yield curve estimates, not tradable prices | ✅ |
| 3-month T-bill proxy for cash return | same (3-month CMT) | as above | daily | as above | Primary | CMT yield ≠ exact bill return; difference is a few bps | ✅ |
| VIX index (OHLC) | Cboe official history file | 1990-01-02 → 2026-11-27 (9,326 rows) | daily | Real-time index → known at the close | Primary | Index-level implied vol only; no single-stock IV | ✅ |
| WTI, Brent, Henry Hub spot | U.S. EIA | WTI 1986→, Brent 1987→, Henry Hub 1997→; to 2026-11-24 | daily | EIA posts with up to a week's delay; underlying markets are observable in real time → research use with one-session lag; **production signals must use a real-time price** (futures/ETF) | Primary | Spot assessments, not futures; WTI spot printed negative on 2020-04-20 | ✅ |
| FOMC meeting dates | federalreserve.gov calendar + historical pages | 2000 → 2027 (253 entries; scheduled vs unscheduled flagged) | event | Scheduled dates are announced a year or more ahead → causal | Primary | Parsed from HTML; **8 scheduled meetings in every year 2000–2027** (2017–18 abbreviated headings fixed; 15 September 2003 is a second heading for the 16 September meeting and is not counted) | ✅ |
| Fama–French daily factors + RF | Ken French data library | 1926-07 → 2026-09-30 | daily | Posted with a 1–2 month lag → **attribution only, never a signal input** | Academic standard | Revised historically when CRSP is revised | ✅ |
| Earnings-release timestamps | SEC EDGAR filing index: 8-K Item 2.02 (and legacy Item 12) with acceptance time; one **primary** release identified per fiscal period (rule in §1a) | Primary releases: AAPL 2003-10 (93) · BRK.B 1999-03 (112, of which 82 dated by the 10-Q/10-K) · V 2008-04 (75) · WMT 2003-08 (94) · LLY 2003-10 (92) · XOM 2003-07 (94) | event | Acceptance timestamp (US/Eastern) is at or after the press release → safe upper bound; mapped to the first session that can react | Primary | (i) Nothing before mid-2003 except BRK.B. (ii) All six file Item 2.02 for non-results items too; those are kept in the table with `primary = False`. (iii) LLY Q1-2006 has no identifiable release filing (one missing event). (iv) EDGAR records before ~2002 carry no time of day → treated as after the close. (v) XOM's 2026 gap is closed: the successor registrant (CIK 2115436, after the 1 July 2026 re-domiciliation) is ingested and merged | ✅ |
| Quarterly fundamentals (revenue, net income, operating income, EPS, CFO, capex, buybacks, dividends, debt, cash, equity, assets) | SEC EDGAR XBRL company facts | fiscal periods from 2006–2008 → latest 10-Q (≈ 73 quarters per company) | quarterly | Each value keyed to its **first filing date** (as originally reported) → point-in-time | Primary | No XBRL before 2009 (earlier periods appear only as comparatives, with late availability dates). Tag coverage is uneven: e.g. no diluted EPS tag for BRK.B and V, no operating-income tag for LLY/XOM, XOM revenue sparse. Restatements ignored by design | ✅ |

### 1a. Which filing is the earnings release

Counting Item 2.02 8-Ks over-counts: Walmart filed monthly sales, Lilly files guidance updates in December and
January, Apple pre-announced, Exxon filed analyst-meeting material, and so on. The release is identified
mechanically, with no reference to prices (`quantlab.data.official.earnings_events`, tests in
`tests/test_official.py`):

1. Fiscal periods are the report dates of the 10-Q / 10-K filings. (EDGAR has the filing date in that field for
   WMT's FY2009 10-K and XOM's Q3-2012 10-Q; a period end less than ten days before acceptance is replaced by
   the previous period end plus three months.)
2. Candidates are Item 2.02 8-Ks accepted after the period end, within 75 days, and not after the day the
   period's 10-Q/10-K was accepted.
3. With several candidates, prefer the registrant's habitual time of day (pre-market, intraday, after the
   close), then the one closest to its usual lag from period end for that fiscal quarter.
4. With no candidate: an 8-K listing only exhibits (Item 9.01) in the same window is used (LLY Q4-2015 and
   Q1-2016 were filed that way); failing that, for Berkshire only, the 10-Q/10-K acceptance is the event —
   Berkshire filed almost no earnings 8-Ks before 2018 and publishes its results with the report.

Result: four primary releases in every year for every stock from 2004 (V from its 2008 listing), apart from the
one missing LLY quarter.

Raw files are stored unmodified with SHA-256 hashes (`reports/tables/raw_manifest_official_sources.json`).
SEC-derived event tables are committed (`reports/tables/sec_earnings_events.csv`, `fomc_meetings.csv`).

## 2. Equity, ETF and index prices — Tiingo chosen, not yet downloadable

**Status on 2026-11-29 (second session): no price data has been downloaded or analysed.** The owner chose
Tiingo. In this session the Tiingo host is reachable and its connection-test endpoint answers, but every data
endpoint replies `403 "Please supply a token"`: the credential held by the environment is not arriving in the
form Tiingo accepts (it expects the header `Authorization: Token <key>`). The ingester stops on that refusal
and does not try another source.

What was established by probing in the first session:

| Candidate source | History verified | Adjustments | Breadth | Access | Notes |
|---|---|---|---|---|---|
| **Tiingo EOD** (licensed vendor, free tier) | not verified — vendor documents 30+ years | raw + split/dividend-adjusted OHLCV, cash dividends, split factors | stocks and ETFs (no indices/futures) | needs API token | Endpoint reachable. Indices/commodities would be proxied by ETFs plus the official series above |
| **Yahoo Finance chart endpoint** (unofficial) | AAPL/WMT/LLY/XOM from before 1999, BRK.B from 1996-05, V from 2008-03; 730 days of hourly and 60 days of 5-minute bars | split-adjusted OHLC + dividend-adjusted close, events | stocks, ETFs, indices, futures, FX | keyless, but the service rejected two of three client identities with HTTP 429 | Using it means relying on an undocumented endpoint whose operator rate-limits automated clients. Not used without explicit instruction |
| **Nasdaq.com site API** | exactly 10 years (2016-11-28 →) | split-adjusted OHLCV; dividends from a separate endpoint | stocks, ETFs | keyless, served normally | Too short for the 2000–2015 / 2016–2020 / 2021+ design; would force a much weaker study |

Planned price universe once a source is chosen (38 symbols): the six targets; SPY, QQQ, DIA, IWM; sector ETFs
XLK, XLF, XLP, XLV, XLE, XLY, XLI, XLU; TLT, IEF, SHY, HYG, LQD, GLD, USO, KIE, XRT, IHE; peers MSFT, MA, CVX,
COST, TGT, JNJ, MRK, PFE, NVO, JPM.

## 3. Not obtainable in this environment

| Requested data | Finding | Consequence |
|---|---|---|
| CPI (inflation) | BLS keyless API quota exhausted on the shared network address (worked once in session 1; refused again on the session-2 retry); flat files refuse the client | Needs a free BLS registration key in the environment; until then the inflation regime uses 10-year yield and oil changes only. No registered condition depends on CPI |
| FRED (macro indicators, DXY, fed funds) | Host blocked by the environment's network policy | Would need the host allowed; Treasury yields come from the Fed directly instead |
| Analyst consensus, earnings revisions, guidance | Licensed products; only the latest four quarters are public | Surprise proxied by announcement-day abnormal return and XBRL seasonal-random-walk SUE |
| Single-stock implied volatility | Licensed | VIX only |
| Historical bid–ask spreads | No quote history | Daily high/low estimators (Corwin–Schultz, Abdi–Ranaldo) were tested on simulated bars and cannot resolve spreads below ~20 bps, so they are an order-of-magnitude check only; the cost model rests on the stated 5 bps a side and its ×2/×4 stresses (`04_hypothesis_registry.md` §5) |
| Long intraday history | Free sources stop at ≤ 2 years | Intraday analysis limited to open/close decomposition from daily bars |
| Clinical-trial / FDA / product-event calendars | No point-in-time database | LLY and AAPL event hypotheses are recorded as untestable |
| SEC ticker→registrant map (`www.sec.gov`) | Server requires a contact e-mail in the client header; none is sent without the owner's consent | No longer needed: XOM's successor registrant was resolved from the XBRL frames API on `data.sec.gov` |

## 4. Point-in-time rules applied everywhere

* Every non-price table carries an `available` date; joins are made on it, never on the reference period.
* Fundamentals use the first-filed value and its filing date. No restated data.
* Daily macro series published after the close (H.15 yields, EIA spot) are shifted one session.
* Adjusted prices: return calculations use split/dividend-adjusted series (ratios are invariant to later
  adjustment factors). Any feature that depends on a price *level* (round numbers, absolute dollar ranges) is
  disallowed because adjusted levels embed future dividends.
* Features are verified causal by truncation-invariance tests (`tests/test_lookahead.py`).

## 5. Computational environment

4 vCPU, 15 GB RAM, Python 3.13; NumPy 2.5, pandas 3.0, SciPy 1.18, statsmodels 0.15, scikit-learn 1.9,
LightGBM 4.7, hmmlearn 0.3, Matplotlib 3.11. Adequate for full walk-forward grids and bootstraps on daily data.
VectorBT and Backtrader were not adopted: a small, fully-tested engine with explicit fill rules was preferred
over a large dependency whose execution conventions would have to be audited.
