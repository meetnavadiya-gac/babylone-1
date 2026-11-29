# Hypothesis Registry, Gate Calibration and Amendment 1

**Written before any equity price data existed in the project** (price ingestion is still blocked; see
`RESEARCH_LOG.md`, Session 2). The git history of this file and of `src/quantlab/signals/conditions.py` is
the evidence of that ordering.

## 1. What is fixed here

* The complete list of conditions that edge discovery will test — 62 in total, 52–55 per stock — each with
  **one** threshold. Thresholds are the conventional values from the sources cited in
  `01_phase1_methodology_review.md` (RSI(2) < 10, 200-day SMA, 55-day breakout, VIX top quintile …); none was
  tuned, because there was nothing to tune on.
* Every condition is tested at all eight horizons of the validation framework (1, 2, 3, 5, 10, 20, 60, 120
  sessions), giving about 430 tests per stock and about 2,600 in total. Each one is written to
  `reports/tables/trial_log.csv` when it runs.
* Adding a condition, changing a threshold, or dropping a horizon after price data has been seen is a new
  trial and has to be logged as one.

Hypotheses from the methodology review that are **not** in the registry, and why:

| Hypothesis | Reason |
|---|---|
| H-EV3 hold through the announcement, H-MS1 overnight-only hold, H-VOL1 volatility-targeted hold | These are holding policies, not entry conditions. They are evaluated as strategies/benchmarks (Phase Six), and the overnight/intraday split is reported in the behavioural profile |
| H-RG2 hidden-Markov regimes | Needs a fitted model; compared against the rule grid (H-RG1) in the regime phase, with expanding-window fits |
| H-ML1 machine-learning classifiers | Evaluated in the probability phase against the base rate, not as a discovery condition |
| H-EV5 product / clinical / FDA events | No point-in-time event data (unchanged) |

## 2. The registry

Columns a condition reads are built in `src/quantlab/research/panel.py`; all are known at the close of
session *t* (truncation-invariance is tested). The label is always open(*t*+1) → open(*t*+1+*h*).

| # | Condition | Hypothesis | Stocks | Definition (true at the close of session t) |
|---|---|---|---|---|
| 1 | `tr_above_sma200` | H-TR1 | all | close above 200-day SMA |
| 2 | `tr_above_sma50` | H-TR1 | all | close above 50-day SMA |
| 3 | `tr_mom_12_1_pos` | H-TR2 | all | 12-1 month return above the T-bill yield |
| 4 | `tr_breakout_55` | H-TR3 | all | close above the prior 55-day closing high |
| 5 | `tr_new_252_high` | H-BH1 | all | new 252-day closing high |
| 6 | `rs_vs_spy_126` | H-RS1 | all | 126-day return above SPY's |
| 7 | `rs_vs_sector_126` | H-RS2 | all | 126-day return above the sector ETF's |
| 8 | `mr_rsi2_lt10` | H-MR1 | all | RSI(2) below 10 |
| 9 | `mr_rsi2_lt10_uptrend` | H-MR1 | all | RSI(2) below 10 with close above 200-day SMA |
| 10 | `mr_ibs_lt02` | H-MR2 | all | close in the bottom fifth of the day's range |
| 11 | `mr_down3` | H-MR3 | all | three or more consecutive lower closes |
| 12 | `mr_ret5_z_low` | H-MR4 | all | 5-day return more than 1.5 sd below its 1-year mean |
| 13 | `mr_rsi2_lt10_vix_high` | H-MR5 | all | RSI(2) below 10 while VIX is in its top fifth |
| 14 | `mr_rsi2_gt90` | H-MR1 | all | RSI(2) above 90 |
| 15 | `mr_ibs_gt08` | H-MR2 | all | close in the top fifth of the day's range |
| 16 | `mr_up3` | H-MR3 | all | three or more consecutive higher closes |
| 17 | `vol_low` | H-VOL2 | all | 20-day realised vol in its bottom third (expanding history) |
| 18 | `vol_high` | H-VOL2 | all | 20-day realised vol in its top third |
| 19 | `vol_nr7` | H-VOL3 | all | narrowest daily range of the last seven sessions |
| 20 | `vol_squeeze_breakout` | H-VOL3 | all | 5/60-day ATR ratio below 0.7 yesterday and a close above the prior 20-day high today |
| 21 | `vix_high` | H-XA4 | all | VIX in its top fifth (expanding history) |
| 22 | `vix_spike` | H-XA4 | all | VIX up more than 15 % on the day |
| 23 | `rg_up_calm` | H-RG1 | all | above 200-day SMA, vol below median |
| 24 | `rg_up_volatile` | H-RG1 | all | above 200-day SMA, vol above median |
| 25 | `rg_down_calm` | H-RG1 | all | below 200-day SMA, vol below median |
| 26 | `rg_down_volatile` | H-RG1 | all | below 200-day SMA, vol above median |
| 27 | `mkt_above_sma200` | H-RG3 | all | SPY above its 200-day SMA |
| 28 | `sector_above_sma200` | H-RG3 | all | sector ETF above its 200-day SMA |
| 29 | `cal_turn_of_month` | H-CAL1 | all | entry falls on the last session of a month or the first three |
| 30 | `cal_nov_apr` | H-CAL2 | all | November to April |
| 31 | `cal_mon` | H-CAL3 | all | signal on a Monday close |
| 32 | `cal_tue` | H-CAL3 | all | signal on a Tuesday close |
| 33 | `cal_wed` | H-CAL3 | all | signal on a Wednesday close |
| 34 | `cal_thu` | H-CAL3 | all | signal on a Thursday close |
| 35 | `cal_fri` | H-CAL3 | all | signal on a Friday close |
| 36 | `cal_fomc_next` | H-CAL4 | all | next session is a scheduled FOMC decision day |
| 37 | `cal_fomc_in_2` | H-CAL4 | all | scheduled FOMC decision in two sessions (entry the day before) |
| 38 | `cal_pre_holiday` | H-CAL5 | all | next weekday is an exchange holiday |
| 39 | `cal_exdiv_month` | H-CAL6 | all | month in which a dividend went ex one year earlier |
| 40 | `cal_quarter_end` | H-CAL7 | all | last three sessions of a calendar quarter |
| 41 | `ev_earn_reaction_up` | H-EV1 | all | earnings reaction session, market-adjusted return positive |
| 42 | `ev_earn_reaction_down` | H-EV1 | all | earnings reaction session, market-adjusted return negative |
| 43 | `ev_earn_big_up` | H-EV1 | all | earnings reaction above +1.5 sd of normal-day abnormal returns |
| 44 | `ev_earn_big_down` | H-EV1 | all | earnings reaction below -1.5 sd |
| 45 | `ev_sue_pos` | H-EV2 | all | first session after a filing with positive seasonal-random-walk SUE |
| 46 | `ev_sue_neg` | H-EV2 | all | first session after a filing with negative SUE |
| 47 | `ev_pre_earn_window` | H-EV4 | all | 51-60 sessions after the last release (proxy for the ten sessions before the next one) |
| 48 | `ms_gap_up_1pct` | H-MS2 | all | opened more than 1 % above the prior close |
| 49 | `ms_gap_down_1pct` | H-MS2 | all | opened more than 1 % below the prior close |
| 50 | `ms_volshock_down` | H-MS3 | all | volume above twice its 20-day median on a down day |
| 51 | `ms_volshock_up` | H-MS3 | all | volume above twice its 20-day median on an up day |
| 52 | `xa_market_drawdown_10` | H-XA4 | all | SPY more than 10 % below its 252-day high |
| 53 | `xa_y10_up_25bp` | H-XA2 | BRK-B, V | 10-year yield up more than 25 bp over 20 sessions |
| 54 | `xa_y10_down_25bp` | H-XA2 | BRK-B, V | 10-year yield down more than 25 bp over 20 sessions |
| 55 | `xa_qqq_above_sma200` | H-XA3 | AAPL | QQQ above its 200-day SMA |
| 56 | `xa_qqq_mom_20_pos` | H-XA3 | AAPL | QQQ 20-day return positive |
| 57 | `xa_oil_mom_20_pos` | H-XA1 | XOM | WTI spot 20-session change positive |
| 58 | `xa_oil_mom_60_pos` | H-XA1 | XOM | WTI spot 60-session change positive |
| 59 | `sa_lag_vs_MA` | H-SA1 | V | log V/MA ratio more than 1.5 sd below its 60-day mean |
| 60 | `sa_lag_vs_CVX` | H-SA1 | XOM | log XOM/CVX ratio more than 1.5 sd below its 60-day mean |
| 61 | `sa_lag_vs_COST` | H-SA1 | WMT | log WMT/COST ratio more than 1.5 sd below its 60-day mean |
| 62 | `sa_lag_vs_TGT` | H-SA1 | WMT | log WMT/TGT ratio more than 1.5 sd below its 60-day mean |

Notes on specific definitions

* **Calendar conditions** use a rule-based NYSE calendar (`features/calendar.py`), not the price index, so
  "sessions left in the month" or "next session is an FOMC day" cannot leak future rows. Checked against the
  Cboe VIX history dates for 2000–2021: the only differences are the unscheduled closures nobody could have
  known in advance (11–14 September 2001, 2 January 2007, 29–30 October 2012, 5 December 2018).
* **Pre-earnings window** (`ev_pre_earn_window`) is a proxy: 51–60 sessions after the previous release.
  Actual announcement dates are not used because they are only known with certainty after the fact.
* **Earnings surprise** has two proxies, as planned: the market-adjusted reaction itself, and a
  seasonal-random-walk SUE on net income dated by the first filing. SUE coverage starts in 2009, so in the
  train partition it will almost certainly fail the 30-independent-occurrence floor; it is tested anyway and
  reported as under-powered rather than dropped.
* **Yield and oil conditions** carry the one-session publication lag set in the data catalogue.
* **Pairs** are long-only (buy the lagging leg); nothing is shorted.

## 3. How often the gates fire when there is nothing to find

Before pointing the scanner at real prices it was run on synthetic universes with **zero** predictability:
random-walk prices (i.i.d. Gaussian, and GARCH(1,1) with Student-t shocks) plus placeholder macro and event
series, pushed through exactly the same panel → conditions → G1 → G2 code
(`python -m quantlab.research.null_calibration --n 100 --power 60`; 100 universes of each kind).

Share of HAC difference tests with p < 0.05 (should be 5 %):

| Horizon | 1 | 2 | 3 | 5 | 10 | 20 | 60 | 120 |
|---|---|---|---|---|---|---|---|---|
| i.i.d. Gaussian | 5.4 % | 6.5 % | 7.1 % | 7.0 % | 6.5 % | 6.5 % | 6.4 % | 6.3 % |
| GARCH, fat tails | 5.7 % | 7.4 % | 7.5 % | 7.9 % | 7.2 % | 6.6 % | 6.3 % | 6.3 % |

Per synthetic stock (about 425 tests each), share of universes in which **at least one** test passes:

| Gate | i.i.d. | GARCH | Implied for six stocks (GARCH) |
|---|---|---|---|
| G1 as registered | 17 % | 21 % | ≈ 76 % |
| G2 as registered | 10 % | 13 % | ≈ 57 % |
| G2-strict (Amendment 1) | 2 % | 2 % | ≈ 11 % |

Reading: under the registered protocol, **even with no edge anywhere, better than even odds that at least
one of the six stocks shows a "replicated" pattern.** When it happens it is usually a cluster — one condition
passing at several neighbouring horizons (up to 19 tests in one universe) — which looks more convincing than
it is.

Where the false positives come from:

1. *Overlapping returns.* The pre-registered Newey–West estimator with *h* − 1 lags down-weights
   autocovariances that are genuinely present in overlapping *h*-session returns, so standard errors are a
   little too small for *h* ≥ 2 (6–8 % rejections instead of 5 %).
2. *Persistent conditions built from past prices.* Trend and regime indicators account for roughly half of the
   false G1 passes. This is the predictive-regression (Stambaugh) bias: an "above the moving average" flag is
   mechanically correlated with past return shocks, which biases its estimated forward-return difference
   negative in finite samples. Expect spurious "avoid the uptrend" findings from this source.
3. *Dependence across tests.* The same condition at horizons 5, 10 and 20 is nearly one test, but
   Benjamini–Hochberg counts it as three and relaxes its threshold accordingly.

What the stricter tier costs in power (planted effect on a Monday-close signal, one-session horizon, GARCH
universes, 60 each):

| True excess per trade | G1 | G2 as registered | G2-strict |
|---|---|---|---|
| 10 bps (zero after the 10 bps round trip) | 8 % | 5 % | 0 % |
| 20 bps | 78 % | 75 % | 53 % |
| 30 bps | 97 % | 97 % | 95 % |

An effect that only just covers costs is invisible to every version of the gate — the data cannot resolve it.
At 20 bps the strict tier misses about one real effect in two instead of one in four; at 30 bps there is no
meaningful loss.

## 4. Amendment 1 to the validation framework (made blind)

`02_validation_framework.md` is left as written. The following is added, before any price data:

1. **G1 and G2 are computed and reported exactly as registered.**
2. **A stricter tier, G2-strict, is reported alongside:** G2, plus BHY-adjusted q ≤ 0.10 in train (the
   dependence-robust adjustment the framework already reports), plus a one-sided HAC test in validation in
   the train direction at p < 0.10.
3. **Only G2-strict survivors may seed a strategy at gate G3.** Plain G2 survivors are listed as unconfirmed.
   This is a subset of what the framework already allows, so nothing registered is loosened.
4. **Every stock's discovery table is read against the null rates above.** A stock with one or two G2
   survivors and no G2-strict survivor is reported as "consistent with no edge".
5. A negative-excess finding on a trend or regime condition at horizons ≥ 20 is treated as the bias in point 2
   unless it also appears at short horizons.

Reason for acting now rather than after the scan: once real results exist, choosing between "G2" and
"G2-strict" would itself be a forking path.

## 5. Other things measured without price data

* **Daily-bar spread estimators cannot calibrate costs for these stocks.** On simulated intraday paths with a
  known spread, the pooled Corwin–Schultz and Abdi–Ranaldo estimators recover a 40 bp spread but can read up to
  about 18 bps when the true spread is zero, and the usual clip-then-average variant reads 45–85 bps. The catalogue's plan
  to estimate historical spreads from highs and lows is therefore downgraded: the estimators are reported in
  the behavioural profile only as an order-of-magnitude check for the early 2000s, and the cost model stands
  on its stated assumption (5 bps a side) and the ×2 / ×4 stresses.
