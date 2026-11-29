# Phase One — Review of Quantitative Trading Methodologies

**Status:** complete (desk review). **Scope:** what the published and practitioner evidence says about each
methodology, how reliable it is likely to be for *long-only timing of six individual U.S. mega-cap stocks*, and
which concrete hypotheses it contributes to this project.

> **Provenance note.** This review is written from the researcher's working knowledge of the literature.
> Bibliographic details were not re-downloaded in this session; verify citations before external circulation.
> Published performance figures are treated as *priors*, never as evidence that an effect is tradable today.

## 1. Three facts that shape everything else

1. **Most documented anomalies are cross-sectional.** Momentum, reversal, PEAD, value and low-risk effects were
   established on long–short portfolios of hundreds or thousands of stocks. Diversification is what turns a
   tiny per-stock signal into a measurable portfolio Sharpe ratio. Applying the same idea to *one* stock keeps
   the tiny signal and discards the diversification. Expected single-name information ratios are therefore
   low, and several thousand daily observations are needed to distinguish them from zero.
2. **Published effects decay.** McLean & Pontiff (2016, *J. Finance*) find anomaly returns are roughly a
   quarter lower out-of-sample and more than half lower after publication. Harvey, Liu & Zhu (2016, *RFS*)
   argue that, given the number of factors tried, a new finding needs |t| > 3, not 2. Hou, Xue & Zhang (2020,
   *RFS*) fail to replicate a majority of anomalies once micro-caps are down-weighted.
3. **The six names are among the most liquid, most-analysed securities in the world.** Limits-to-arbitrage
   explanations (illiquidity, short-sale constraints, neglect) do not apply. Any surviving edge is more likely
   to be a *risk premium that varies with conditions* (e.g. liquidity provision in stressed markets, Nagel 2012)
   than a pricing mistake.

The practical implication: the null hypothesis "buy-and-hold, possibly volatility-scaled, is the best long-only
policy for this stock" is a strong one, and the framework in `02_validation_framework.md` is built to let it win.

## 2. Methodology-by-methodology assessment

Reliability grade for *this* use case: **A** = robust and economically grounded; **B** = real but small / regime
dependent; **C** = weak, decayed or mostly a data-mining artefact for large caps.

| # | Methodology | Core evidence | Strengths | Limitations / failure modes | Implementation needs | Grade | Hypotheses carried forward |
|---|---|---|---|---|---|---|---|
| 1 | **Time-series momentum / trend** | Moskowitz, Ooi & Pedersen (2012, *JFE*); Hurst, Ooi & Pedersen (2017); Faber (2007) 10-month SMA; Brock, Lakonishok & LeBaron (1992) | Cuts left tail in protracted bear markets; simple; low turnover | Evidence is on diversified futures, not single stocks; whipsaw in V-shaped recoveries (2019, 2020, 2023); Sullivan, Timmermann & White (1999) show rule profits vanish after data-snooping correction; usually *lowers* return vs buy-and-hold on trending names | Daily closes | B (risk), C (return) | H-TR1 price>SMA(n); H-TR2 12-1m return>T-bill; H-TR3 Donchian breakout |
| 2 | **Cross-sectional momentum / relative strength** | Jegadeesh & Titman (1993, *J. Finance*); George & Hwang (2004) 52-week high; Daniel & Moskowitz (2016) crashes | Among the most replicated anomalies | Cross-sectional by construction; six names give no breadth; crash risk after market rebounds | Peer / sector / index returns | C alone, B as filter | H-RS1 stock vs SPY 6-12m; H-RS2 stock vs sector ETF |
| 3 | **Short-horizon mean reversion** | Lehmann (1990, *QJE*); Jegadeesh (1990); Lo & MacKinlay (1988, 1990); Nagel (2012, *RFS*) "Evaporating Liquidity"; practitioner RSI(2)/IBS rules (Connors & Alvarez 2008) | Economically grounded as compensation for liquidity provision; many independent trades → testable; returns rise with VIX | Strongest in small/illiquid names; shrank materially after decimalisation and the growth of electronic market-making; highly sensitive to execution timing (same-close vs next-open) and to costs; negative skew ("catching knives") | Daily OHLC; realistic fill model | B | H-MR1 RSI(2) dips in uptrend; H-MR2 IBS; H-MR3 n-day losing streak; H-MR4 5-day z-score; H-MR5 dips conditioned on VIX |
| 4 | **Volatility timing / expansion–contraction** | Engle (1982) ARCH; Moreira & Muir (2017, *J. Finance*) volatility-managed portfolios; critique in Cederburg, O'Doherty, Wang & Yan (2020, *JFE*) | Volatility is genuinely forecastable (unlike returns); scaling improves risk control mechanically | Sharpe improvement is not robust out-of-sample; scaling down after spikes misses rebounds; adds turnover | Realised vol, VIX | A (risk forecasting), C (return) | H-VOL1 vol-targeted hold; H-VOL2 low-vol-regime exposure; H-VOL3 range-contraction breakouts |
| 5 | **Market-regime detection** | Hamilton (1989, *Econometrica*); Ang & Bekaert (2002, *RFS*); Ang & Timmermann (2012) | Regimes in volatility are persistent and identifiable in real time | Regimes in *mean* are identified late; HMMs fitted on full samples leak the future; state labels are unstable across refits | Expanding-window fits, filtered (not smoothed) probabilities | B | H-RG1 rule-based trend×vol grid; H-RG2 HMM vs rules; H-RG3 regime-gating of other signals |
| 6 | **Post-earnings-announcement drift** | Ball & Brown (1968); Bernard & Thomas (1989, 1990); Chordia et al. (2009) liquidity dependence; Martineau (2022) documents its disappearance in large caps | Classic under-reaction story; discrete, datable events | Concentrated in small, illiquid, low-coverage stocks; largely gone for large caps since mid-2000s; ~4 events/yr/stock → ≤ 90 observations per name | Point-in-time earnings timestamps, surprise measure | C | H-EV1 drift after ± announcement reaction; H-EV2 SUE-based drift |
| 7 | **Earnings-announcement premium / pre-earnings run-up** | Beaver (1968); Frazzini & Lamont (2007); Barber, De George, Lehavy & Trueman (2013, *JFE*) | Risk-based (announcement risk is priced); persistent internationally | Small per-event edge with event-day jump risk; dates must be known *in advance* (expected, not realised, dates) | Expected announcement dates | B | H-EV3 hold through window; H-EV4 run-up D-10…D-1 |
| 8 | **Calendar / seasonality** | Ariel (1987), Lakonishok & Smidt (1988) turn-of-month; Bouman & Jacobsen (2002) Halloween; Heston & Sadka (2008) same-month; Lucca & Moench (2015, *J. Finance*) pre-FOMC drift; Hartzmark & Solomon (2013) dividend month | Cheap to test; exogenous timing (no parameter fitting) | Classic data-mining territory; several weakened after publication (pre-FOMC drift faded post-2015); index-level effects need not hold per stock | Exchange calendar, FOMC calendar, ex-dividend dates | C–B | H-CAL1 turn-of-month; H-CAL2 Nov–Apr; H-CAL3 day-of-week; H-CAL4 pre-FOMC; H-CAL5 pre-holiday; H-CAL6 ex-dividend month |
| 9 | **Overnight vs intraday decomposition** | Cooper, Cliff & Gulen (2008); Lou, Polk & Skouras (2019, *JFE*) | Large, persistent split: most equity premium has accrued overnight | Capturing it needs two trades a day → costs dominate; opening-auction slippage | Daily open and close | B (descriptive), C (tradable) | H-MS1 overnight-only hold; H-MS2 gap continuation / fade |
| 10 | **Statistical arbitrage / pairs** | Gatev, Goetzmann & Rouwenhorst (2006, *RFS*); Avellaneda & Lee (2010); decline documented by Do & Faff (2010) | Market-neutral logic; clear economic link for V–MA, XOM–CVX | Requires shorting (outside the long-only baseline); profits have decayed; spreads can diverge permanently | Peer prices, borrow costs | C as stand-alone; B as long-only timing input | H-SA1 buy the laggard leg only (V vs MA, XOM vs CVX, WMT vs COST/TGT) |
| 11 | **Cross-asset lead–lag** | Driesprong, Jacobsen & Maat (2008, *JFE*) oil → stocks; rates/dollar/credit linkages | Economically motivated per stock (oil→XOM, yields→BRK/V, Nasdaq→AAPL) | Relations are overwhelmingly *contemporaneous*; lead–lag at daily horizon is small and unstable; sign flips across regimes (e.g. stock–bond correlation) | Commodity, rate, FX, sector series with correct publication timing | C–B | H-XA1 oil momentum→XOM; H-XA2 yield changes→BRK.B/V; H-XA3 QQQ trend→AAPL; H-XA4 credit/VIX stress→all |
| 12 | **Event-driven (non-earnings)** | Large literature on drug approvals, product launches, M&A, index events | Returns around events are large | Event *outcomes* are unpredictable from public data; pre-event positioning is a volatility bet; no systematic point-in-time event database is available here (LLY trial/FDA dates, AAPL launch dates) | Curated event calendar with as-of timestamps | C (un-testable here) | H-EV5 flagged as **not testable** with available data |
| 13 | **Behavioural finance** | Barberis, Shleifer & Vishny (1998); Daniel, Hirshleifer & Subrahmanyam (1998); Hong & Stein (1999) | Explains under-reaction (momentum, PEAD) and over-reaction (reversal) | Explanatory, not a signal generator; least applicable to heavily-arbitraged mega caps | — | n/a | Informs H-MR, H-EV, 52-week-high anchoring (H-BH1) |
| 14 | **Market microstructure / liquidity** | Corwin & Schultz (2012), Abdi & Ranaldo (2017) spread estimators; Amihud (2002) illiquidity; closing-auction growth | Determines *costs*, which decide whether small edges survive | No historical quote data available; spreads must be estimated from daily bars | High/low/close, volume | A (for cost modelling) | Cost model; H-MS3 volume-shock reversals |
| 15 | **Institutional behaviour** | Window dressing and quarter-end flows; index rebalancing; buyback blackout windows; Frazzini, Kabiller & Pedersen (2018) on Berkshire | Predictable calendar of flows | Mostly small, crowded, or index-level; buyback data is quarterly and lagged | Filings, calendar | C | H-CAL7 quarter-end; buyback intensity as slow feature |
| 16 | **Conditional return distributions / probabilistic forecasting** | Brier (1950); Gneiting & Raftery (2007) proper scoring | Right framing: estimate the whole distribution given state, abstain when uninformative | Calibration needs many events per bucket; overlapping labels inflate apparent sample size | Purged, embargoed evaluation | A (as framework) | Phase Seven engine |
| 17 | **Machine learning** | Gu, Kelly & Xiu (2020, *RFS*); López de Prado (2018); Bailey, Borwein, López de Prado & Zhu (2017) PBO | Captures interactions and non-linearity in large cross-sections | Signal-to-noise in single-stock daily returns is extremely low; a few thousand rows cannot support flexible models; easy to overfit, hard to audit | Purged walk-forward CV, strict feature timing | C for single names unless it beats logistic regression OOS | H-ML1 logistic vs GBM vs base rate |
| 18 | **Adaptive systems** | Walk-forward re-optimisation; online learning | Tracks slow structural change | Re-optimisation chases noise; adds a hidden layer of parameters (window length, refit cadence) | Walk-forward harness | B | Evaluated as a *process*, not a strategy |
| 19 | **Position sizing** | Kelly (1956); fractional Kelly (MacLean, Thorp & Ziemba) | Growth-optimal in theory | Full Kelly is ruinous under estimation error; inputs are the least certain numbers in the system | Robust EV and variance estimates | B | Phase Twelve allocators |

## 3. What this implies for the research design

* **Expectations are deliberately modest.** For names with strong secular drift (AAPL, LLY, V over most of
  their histories) a long-only timing rule that is out of the market 30–70 % of the time must be *right about
  when* by a wide margin just to match buy-and-hold. The honest comparison is against an **exposure-matched
  passive benchmark**, so that "being less invested" is not mistaken for skill.
* **Mean reversion is the family with the best chance of a statistically testable edge** (hundreds of
  short trades, economic rationale), and also the most fragile to execution assumptions — so every result is
  reported at next-open fills, with same-close fills shown only as a labelled sensitivity.
* **Trend and volatility rules are evaluated primarily as risk-management overlays**, judged on drawdown and
  Sharpe versus exposure-matched holding, not on raw return.
* **Events, fundamentals and cross-asset inputs are tested as conditioning variables** with full awareness
  that event counts per stock (≈ 90 earnings releases since 2004) cannot support fine-grained modelling.
* **Complexity must earn its place.** HMMs must beat a two-variable rule grid; gradient boosting must beat
  logistic regression, which must beat the unconditional base rate — out of sample, on proper scoring rules.
* **Multiple testing is the main enemy.** With six stocks × ~40 conditions × several thresholds × eight
  horizons, thousands of nominal tests will be run. Every test is logged, FDR-controlled, and the count of
  trials feeds the Deflated Sharpe Ratio and Reality Check on the final candidates.

## 4. Hypotheses that cannot be tested with the data obtainable here

| Hypothesis from the brief | Why it is not testable | What would be needed |
|---|---|---|
| Earnings *surprise vs analyst consensus*, earnings revisions | No point-in-time consensus history (I/B/E/S, Zacks, Visible Alpha are licensed) | Licensed estimates feed. Proxy used instead: announcement-day abnormal return and seasonal-random-walk SUE from XBRL |
| Management guidance changes | Unstructured text in 8-K exhibits; no reliable structured history | NLP over EDGAR exhibits or a guidance database |
| LLY clinical-trial read-outs, FDA decisions; AAPL product events | No timestamped, point-in-time event database | Curated event calendar (e.g. BioPharmCatalyst, FDA PDUFA archive) with as-of dates |
| Stock-level implied volatility / skew | Only index-level VIX history is public | OptionMetrics / Cboe DataShop |
| Bid–ask spreads, order-flow, institutional accumulation | No historical quotes or 13F-timed flow data ingested | TAQ / vendor quotes; 13F parsing (quarterly, 45-day lag) |
| Intraday patterns over long history | Free intraday history is ≤ 2 years | Licensed minute bars |

These are recorded as open research directions rather than silently dropped.
