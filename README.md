# Investify

A personalized, risk-conditioned stock investment advisor. A calibrated XGBoost model turns technical indicators, news/social sentiment and a user's risk profile into a Buy/Hold/Sell view; TreeSHAP attributes the decision; a deterministic verifier checks every claim in the generated explanation before the user sees it.

Two contributions carry the project, neither is the model itself:

1. A leakage-audited, point-in-time evaluation harness — text and price data align across incompatible calendars with no look-ahead, and the test suite is proven to detect leakage when it's deliberately introduced.
2. A deterministic verifier for generated explanations — every number, sign, ranking and feature name in an explanation is checked against the decision record that produced it.

FAST NUCES Islamabad, Software Engineering, Final Year Project (F26-003-QuantamentalAI). Stream A — research-derived.

---

## Proposal-defence spike

The repository currently holds the completed proposal-stage proof of concept. **Read [`POC_REPORT.md`](POC_REPORT.md) first** — it answers the five questions the university guide requires and states plainly what the spike does and does not establish.

**What it found, in three lines:**

- The leakage detector works. A deliberately future-peeking feature is caught at +0.183 (FNSPID) and +0.219 (Alpaca) against a 0.03 threshold, and an oracle-feature positive control registers +0.664.
- The spike's central arm — mapping text to the session it published in rather than the next — produces **no detectable leak** on a corpus that can actually measure it. On FNSPID it could not be measured at all: 26 of 11,708 headlines carry a real time of day.
- The clean pipeline has **no predictive signal**, and sits below chance at the 5-day horizon. Reported, not tuned away.

Scope: NVDA only, 2018-2023, two news corpora, seed 42, one fixed model configuration. 119 tests.

## Running it

```bash
make setup       # pinned environment via uv
make features    # build both feature matrices (offline after the first price fetch)
make spike       # the leakage harness, both corpora -> artifacts/
make engine      # train, calibrate, attribute -> decision records
make test        # full suite, including the leak canary
make app         # the two-tab demo
```

`make data` re-pulls the news corpora and needs the network; the Alpaca pull also needs `ALPACA_API_KEY` and `ALPACA_API_SECRET` in a gitignored `.env`. Everything else runs offline from `data/store/` and `.cache/`. The demo opens in about a second from cached artefacts.

## Layout

| Path | What's in it |
| --- | --- |
| `src/investify/` | calendars, ingest, features, store, labels, scaling |
| `src/investify/harness/` | splits, metrics, the arms, the spike runner |
| `src/investify/explain/` | template, verifier, corrupted fixtures, the emit seam |
| `src/investify/engine.py` | fixed XGBoost, isotonic calibration, TreeSHAP |
| `src/investify/decision_record.py` | the frozen, self-validating schema everything downstream reads |
| `app/` | the two-tab Streamlit demo |
| `artifacts/` | **committed evidence** — results, hashes, figures, phase reports |
| `docs/` | proposal, pitch deck, university FYP guide, the spike brief |

`artifacts/` is evidence, not scratch. `data/raw/`, `data/store/` and `.cache/` are gitignored and reproducible.

See `CLAUDE.md` for active work, hard constraints and repo conventions.
