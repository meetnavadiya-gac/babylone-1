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
| FOMC meeting dates | federalreserve.gov calendar + historical pages | 2000 → 2027 (250 meetings; scheduled vs unscheduled flagged) | event | Scheduled dates are announced a year or more ahead → causal | Primary | Parsed from HTML; scheduled count per year checked = 8 (6–7 in 2017–18 where page headings differ — to be reconciled before any FOMC-conditioned test) | ✅ |
| Fama–French daily factors + RF | Ken French data library | 1926-07 → 2026-09-30 | daily | Posted with a 1–2 month lag → **attribution only, never a signal input** | Academic standard | Revised historically when CRSP is revised | ✅ |
| Earnings-release timestamps | SEC EDGAR filing index: 8-K Item 2.02 (and legacy Item 12) with acceptance time | AAPL 2003-10 (99) · BRK.B 2003-11 (52) · V 2008-04 (75) · WMT 2003-08 (99) · LLY 2003-10 (102) · XOM 2003-07 (133) | event | Acceptance timestamp (US/Eastern) is at or after the press release → safe upper bound; mapped to the first session that can react | Primary | (i) Nothing before mid-2003. (ii) XOM also files Item 2.02 "earnings considerations" pre-announcements — must be separated from the actual release. (iii) BRK.B often releases on Saturdays. (iv) **XOM gap: after a reorganisation 8-K on 2026-07-01 the registrant ID changed; Q2 and Q3 2026 releases are missing until the successor ID is resolved** | ✅ (with gap) |
| Quarterly fundamentals (revenue, net income, operating income, EPS, CFO, capex, buybacks, dividends, debt, cash, equity, assets) | SEC EDGAR XBRL company facts | fiscal periods from 2006–2008 → latest 10-Q (≈ 73 quarters per company) | quarterly | Each value keyed to its **first filing date** (as originally reported) → point-in-time | Primary | No XBRL before 2009 (earlier periods appear only as comparatives, with late availability dates). Tag coverage is uneven: e.g. no diluted EPS tag for BRK.B and V, no operating-income tag for LLY/XOM, XOM revenue sparse. Restatements ignored by design | ✅ |

Raw files are stored unmodified with SHA-256 hashes (`reports/tables/raw_manifest_official_sources.json`).
SEC-derived event tables are committed (`reports/tables/sec_earnings_events.csv`, `fomc_meetings.csv`).

## 2. Equity, ETF and index prices — source not yet authorised

No price data has been analysed. What was established by probing:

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
| CPI (inflation) | BLS keyless API quota exhausted on the shared network address (worked once, then refused); flat files refuse the client | Retry on a later day or supply a free BLS key; until then the inflation regime uses 10-year yield and oil changes only |
| FRED (macro indicators, DXY, fed funds) | Host blocked by the environment's network policy | Would need the host allowed; Treasury yields come from the Fed directly instead |
| Analyst consensus, earnings revisions, guidance | Licensed products; only the latest four quarters are public | Surprise proxied by announcement-day abnormal return and XBRL seasonal-random-walk SUE |
| Single-stock implied volatility | Licensed | VIX only |
| Historical bid–ask spreads | No quote history | Spread estimated from daily high/low (Corwin–Schultz, Abdi–Ranaldo); cost model stress-tested |
| Long intraday history | Free sources stop at ≤ 2 years | Intraday analysis limited to open/close decomposition from daily bars |
| Clinical-trial / FDA / product-event calendars | No point-in-time database | LLY and AAPL event hypotheses are recorded as untestable |
| SEC ticker→registrant map (`www.sec.gov`) | Server requires a contact e-mail in the client header; none is sent without the owner's consent | XOM successor registrant unresolved |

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
