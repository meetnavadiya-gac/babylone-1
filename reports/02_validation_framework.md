# Validation Framework and Pre-Registration

**Written before any equity price data was analysed.** The git history of this file is the evidence of that
ordering. Anything changed after the test partition is unsealed must be recorded in `RESEARCH_LOG.md` with a
reason, and voids the "untouched" status of the affected result.

## 1. Chronological partitions

| Partition | Dates | Purpose | Who may look |
|---|---|---|---|
| **Train / discovery** | first available → 2015-12-31 | Behavioural profiling, hypothesis generation, parameter grids | all research code |
| **Validation** | 2016-01-01 → 2020-12-31 | Replication of discovered effects; strategy and parameter selection | all research code |
| **Test (sealed)** | 2021-01-01 → last completed session | One run of the frozen strategies | only `research/90_final_test.py`, with `QUANTLAB_UNSEAL_TEST=1` |

* No shuffling. Walk-forward analysis inside train+validation uses expanding windows with yearly refits.
* Overlapping forward-return labels of horizon *h* are **purged** (training rows whose label window crosses
  the split are dropped) and an **embargo** of *h* sessions follows each validation fold.
* The seal is enforced in code (`quantlab.data.store`, tested in `tests/test_stats_and_seal.py`): the default
  loader cannot return rows after 2020-12-31.
* Descriptive full-history statistics that appear in the final stock reports are computed **after** the
  freeze and are labelled as such.

**Unavoidable researcher prior.** The researcher knows, in broad terms, what markets did through mid-2026
(e.g. that 2022 was a rate-driven bear market). This cannot be un-known. Mitigations: hypotheses come from the
pre-2021 literature and the brief; selection uses mechanical criteria on pre-2021 data; every trial is logged.
June–November 2026 is unknown to the researcher and is a fully blind sub-period.

## 2. Execution model

| Item | Baseline assumption | Stress |
|---|---|---|
| Signal time | computed from data through the close of session *t* | — |
| Fill | open of *t+1* (never the close of *t*) | open of *t+2* |
| Commission + half-spread + slippage | 5 bps of notional per side | 10 and 20 bps |
| Stop orders | gap through → fill at open; touched intraday → stop price less 5 bps | 10, 20 bps |
| Stop and target in the same bar | stop assumed first | — |
| Prices | split- and dividend-adjusted OHLC (total-return basis) | — |
| Idle cash | 3-month Treasury yield (Fed H.15), accrued daily | 0 % |
| Leverage / shorting | none | — |
| Market impact, liquidity | ignored: positions are assumed small relative to volume in six mega caps | flagged if a strategy relies on the open/close auction with size |
| Missed signals | none | 10 % and 25 % of entries dropped at random |

Why 5 bps: these stocks trade at one-cent spreads (≈ 0.5–3 bps) today with zero retail commission, but spreads
were several times wider before 2005 and next-open fills carry auction slippage. Five bps per side is
deliberately pessimistic for recent years and roughly fair for the early sample. Same-close execution
(market-on-close with a signal estimated minutes before the close) is reported only as a labelled sensitivity.

## 3. Statistical protocol for edge discovery

For every condition *C* and horizon *h* ∈ {1, 2, 3, 5, 10, 20, 60, 120} sessions:

1. **Label**: return from open(*t+1*) to open(*t+1+h*) — the return a trader could actually capture.
2. **Null**: E[r | C] = E[r | not C]. The test is on the *difference from the stock's own drift*, by OLS on the
   indicator with Newey–West errors (lags = *h* − 1). A condition that merely has positive forward returns on a
   rising stock is not an edge.
3. **Reported**: occurrences, independent (non-overlapping) occurrences, P(up), mean, median, average win,
   average loss, expected value net of costs, stationary-bootstrap 95 % CI, MAE/MFE, typical holding time,
   sub-period stability, and sensitivity to trimming the top and bottom 1 % of observations.
4. **Multiple testing**: Benjamini–Hochberg FDR at q = 0.10 within each stock's family (BHY reported as a
   dependence-robust check); total trial counts carried into the Deflated Sharpe Ratio.

### Gates

| Gate | Data | A pattern passes if |
|---|---|---|
| **G1 Discovery** | train | ≥ 30 independent occurrences; HAC p < 0.05 **and** FDR q ≤ 0.10; same sign in at least 2 of 3 equal train sub-periods; sign survives 1 % trimming |
| **G2 Replication** | validation | same sign as train **and** positive expected value net of baseline costs |
| **G3 Strategy selection** | train + validation | built only from G2 survivors or from the pre-specified simple families (trend filter, volatility target, calendar); validation Sharpe ≥ exposure-matched passive; ≥ 60 % of neighbouring parameter cells also have positive net expectancy (plateau, not peak); family PBO < 0.5; ties go to the simpler rule |
| **G4 Final test** | sealed test | see §4 |

## 4. Acceptance criteria on the sealed test (fixed in advance)

A strategy is classified on the **single** test run:

**VALIDATED** — all of:
1. Net expectancy per trade > 0 and profit factor > 1 at baseline costs, and expectancy still > 0 at 2× costs.
2. Positive HAC-estimated alpha against buy-and-hold of the same stock **and** Sharpe above the
   exposure-matched passive benchmark (same average exposure, held constantly, remainder in T-bills).
3. Maximum drawdown no deeper than buy-and-hold of the same stock.
4. At least 20 completed trades in the test window.
5. Deflated Sharpe Ratio ≥ 0.90 on the combined out-of-sample record (validation + test), counting every
   configuration tried for that stock.

**PROVISIONAL** — criteria 1–3 hold but 4 or 5 does not (evidence is favourable but statistically thin).

**NOT VALIDATED** — any of 1–3 fails. The stock is then reported as having *no validated active strategy*;
the recommended stance is the better of buy-and-hold and volatility-targeted holding, plus a stated research
direction.

No parameter, rule, or universe change is permitted after unsealing. If something is found to be broken
(a bug, not a disappointing number), the fix and both sets of results are published.

## 5. Benchmarks every strategy is compared with

Buy-and-hold of the stock · S&P 500 (SPY, total return) · T-bills · the stock's sector ETF · price > 200-day SMA ·
12-month time-series momentum · plain RSI(2) dip-buying · exposure-matched passive.
All with dividends and the same cost model.

## 6. Robustness battery (applied to every G3 survivor before unsealing, and reported again on test)

Walk-forward re-selection · parameter-neighbourhood heat-maps · stationary block bootstrap of daily returns ·
trade-sequence Monte Carlo (resampled and reshuffled trades → drawdown and ruin distributions) · costs ×2 and ×4 ·
entry delayed one session · 10 % / 25 % missed signals · crisis windows (2000–02, 2008–09, 2020, 2022) ·
rolling 3-year Sharpe · feature ablation · leave-best-5-trades-out · Reality Check and PBO across the candidate set.

## 7. Probability estimates

Any probability shown in a signal is one of: (a) a Beta-Binomial posterior from the strategy's own historical
trade outcomes (credible interval shown), optionally conditioned on regime when each bucket has ≥ 30 trades;
or (b) a walk-forward model output, used only if its out-of-sample Brier score beats the base rate. Otherwise
the field carries the unconditional base rate and is labelled as such.

## 8. What would make us conclude "no edge"

A stock is expected to end in NOT VALIDATED if its discovered patterns fail to replicate in validation, if
only isolated parameter cells work, or if the test alpha is non-positive. That outcome is a legitimate result
of this project and will be reported with the same prominence as a success.

## Amendments

The text above is unchanged since it was first committed. Amendments are listed here with their date and
whether price data had been seen.

| # | Date | Price data seen? | Change | Where |
|---|---|---|---|---|
| 1 | 2026-11-29 | No | Hypothesis registry fixed (62 conditions, one threshold each). Stricter confirmation tier **G2-strict** added after measuring the gates' false-positive rate on synthetic no-edge data; only G2-strict survivors may seed a strategy at G3. G1 and G2 are still computed and reported as registered | `04_hypothesis_registry.md` |
