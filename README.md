# Six-Stock Quantitative Research (AAPL · BRK.B · V · WMT · LLY · XOM)

Evidence-first research into whether statistically defensible, long-only trading systems can be built for six
U.S. mega caps — with "no validated edge, hold the stock" treated as a legitimate outcome.

> Research software only. Nothing here is investment advice, nothing connects to a broker, and backtested
> results are not evidence of future or live profitability.

## Current state

| Phase | Status |
|---|---|
| 1 Methodology review | done — `reports/01_phase1_methodology_review.md` |
| 2 Data acquisition | official sources ingested and cleaned; **prices: Tiingo chosen, still not downloadable — the credential is not reaching Tiingo's data endpoints** — `reports/03_data_catalogue.md` |
| Validation framework / pre-registration | done — `reports/02_validation_framework.md` (+ Amendment 1) |
| Hypothesis registry and gate calibration | done, before any price data — `reports/04_hypothesis_registry.md` |
| Core framework (engine, features, statistics, seal) | done |
| 3 Behavioural profiles, 4 edge discovery | code written and tested on synthetic data (44 tests passing); **not run on market data** |
| 5–13 Regimes → strategies → sealed test → portfolio | not started (blocked on prices) |

`RESEARCH_LOG.md` is the running audit trail.

## Layout

```
config/data.yaml            price provider, partitions, universe
src/quantlab/data/          ingestion (official sources + pluggable price provider), point-in-time tables, sealed store
src/quantlab/features/      causal feature library, rule-based exchange calendar
src/quantlab/signals/       the hypothesis registry (every condition tested, one threshold each)
src/quantlab/research/      per-stock panel, behavioural profile, edge discovery (gates G1/G2), null calibration
src/quantlab/backtest/      execution-explicit engines, performance metrics
src/quantlab/analytics/     bootstrap, HAC, FDR, deflated Sharpe, PBO, reality check
tests/                      execution correctness, look-ahead guards, seal
reports/                    research documents and committed reference tables
```

## Reproduce

```bash
pip install -r requirements.txt
```

```bash
PYTHONPATH=src python -m quantlab.data.ingest --only sec
```

```bash
PYTHONPATH=src python -m quantlab.data.ingest --only macro
```

```bash
PYTHONPATH=src python -m quantlab.data.official
```

```bash
python -m pytest tests -q
```

Once Tiingo accepts the credential (header `Authorization: Token <key>`, held by the environment or in
`TIINGO_API_KEY`):

```bash
PYTHONPATH=src python -m quantlab.data.ingest --only prices
```

```bash
PYTHONPATH=src python -m quantlab.data.normalize
```

```bash
PYTHONPATH=src python -m quantlab.research.profile
```

```bash
PYTHONPATH=src python -m quantlab.research.discovery
```

The gates' false-positive rate on synthetic no-edge data can be re-measured with:

```bash
PYTHONPATH=src python -m quantlab.research.null_calibration --n 100 --power 60
```

Market data is not committed; raw downloads are hashed in a manifest.
