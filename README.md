# Six-Stock Quantitative Research (AAPL · BRK.B · V · WMT · LLY · XOM)

Evidence-first research into whether statistically defensible, long-only trading systems can be built for six
U.S. mega caps — with "no validated edge, hold the stock" treated as a legitimate outcome.

> Research software only. Nothing here is investment advice, nothing connects to a broker, and backtested
> results are not evidence of future or live profitability.

## Current state

| Phase | Status |
|---|---|
| 1 Methodology review | done — `reports/01_phase1_methodology_review.md` |
| 2 Data acquisition | official sources ingested; **prices: Tiingo chosen, awaiting `TIINGO_API_KEY` in the environment** — `reports/03_data_catalogue.md` |
| Validation framework / pre-registration | done — `reports/02_validation_framework.md` |
| Core framework (engine, features, statistics, seal) | done, 25 tests passing |
| 3–13 Behavioural profiles → strategies → sealed test → portfolio | not started (blocked on prices) |

`RESEARCH_LOG.md` is the running audit trail.

## Layout

```
config/data.yaml            price provider, partitions, universe
src/quantlab/data/          ingestion (official sources + pluggable price provider), point-in-time tables, sealed store
src/quantlab/features/      causal feature library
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

Price ingestion (`--only prices`) runs only after `price_provider` is set in `config/data.yaml`.
Market data is not committed; raw downloads are hashed in a manifest.
