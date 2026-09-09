# Investify

A personalized, risk-conditioned stock investment advisor. A calibrated XGBoost model turns technical indicators, news/social sentiment and a user's risk profile into a Buy/Hold/Sell view; TreeSHAP attributes the decision; a deterministic verifier checks every claim in the generated explanation before the user sees it.

Two contributions carry the project, neither is the model itself:

1. A leakage-audited, point-in-time evaluation harness — text and price data align across incompatible calendars with no look-ahead, and the test suite is proven to detect leakage when it's deliberately introduced.
2. A deterministic verifier for generated explanations — every number, sign, ranking and feature name in an explanation is checked against the decision record that produced it.

FAST NUCES Islamabad, Software Engineering, Final Year Project (F26-003-QuantamentalAI). Stream A — research-derived.

See `CLAUDE.md` for active work, hard constraints and repo conventions. See `docs/` for the full proposal, pitch deck, university FYP guide, and the current proposal-defence spike brief.
