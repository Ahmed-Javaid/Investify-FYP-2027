# Investify research reference

Consolidated model inventory, datasets, results, explanation design and domain
limits. Implementation/setup: [engineering](ENGINEERING.md). Acceptance and
proposal responses: [requirements](REQUIREMENTS.md).

## Contribution and models

The project builds temporal evaluation controls and explanations checked against
recorded evidence. Pretrained sentiment, XGBoost and TreeSHAP provide components;
using them alone is not a novelty claim. The intended LLM communicates the
decision/evidence rather than determining the class or certifying an outcome.

| Component | Role and state |
| --- | --- |
| ProsusAI/FinBERT | Financial-news sentiment; polarity is positive minus negative probability. Genuine fresh headline inference completed with the original pinned checkpoint. |
| CryptoBERT/Cardiff | Social candidates, both executed on the same frozen MSFT references. Cardiff leads (macro-F1 0.6016 against 0.2564) and is the chosen social model; human labels and Cohen's kappa check that choice in Iteration 3. |
| XGBoost | Project-trained classifier over eleven technical/news features; raw predictions vary; original isotonic decisions are all Buy. New temperature records preserve classes but confidence is near one-third. |
| Isotonic calibration | Held-out probability mapping improves Brier while collapsing the emitted class. |
| TreeSHAP | Attribution of raw predicted-class score, not probabilities, causes or expected returns. |
| Template/verifier | Deterministic explanation, independent prose/JSON checks and checked fallback. |
| OpenAI GPT-6 assistant teacher | Six actual controlled-prose examples; deterministic factual JSON is disclosed hybrid supervision. |
| Original Phi-3-mini | Planned student: the exact checkpoint and runtime are chosen and the prompted baseline is scored in Iteration 3; QLoRA adaptation follows in Iteration 4. |
| Mistral | Mistral-7B-Instruct-v0.3, used in Iteration 3 only if Phi-3-mini misses the explanation targets (Gate C). |

Use original publisher models and publisher-issued quantizations for baselines.
Project adapters (the Iteration 4 QLoRA student) are versioned and disclosed separately. Earlier third-party
variant scores are withdrawn; Qwen entries are inactive history, not required
teacher downloads. The assistant service reports no serving revision, token use
or latency, so its six outputs themselves are saved and checked.

## Data and experiment versions

NVDA decision window: 2018-2023. Each selection contains 186 final evaluation
decisions from 29 March-21 December 2023 at a five-session horizon. Prices reach
29 December; outcome-label availability determines the earlier final decision
date. Earlier periods train/calibrate. The prototype works on this recorded
window; the service's data ingestion and its live-versus-backtest parity test
come in Iterations 2 and 3.

| Selection | Meaning |
| --- | --- |
| Fresh Alpaca, frozen classifier | New October-2026 historical acquisition/execution; the same classifier/scaler serves calibration and evaluation. |
| Fresh Alpaca, refit classifier | Same fresh data; later retrained classifier receives earlier fitted calibration mappings. |
| Archived Alpaca | Preserved earlier Alpaca-news experiment. |
| Archived FNSPID | Preserved earlier financial-news corpus experiment. |

Fresh means newly executed historical work. The new run consumed 1,509 complete
NYSE price sessions and 6,768 news rows containing 5,748 distinct headlines,
scored with original FinBERT revision `0bc2ac10dda6929bcb1f77ccc43c7ec5c424f031`.
Price basis is current-vintage SIP split adjustment without cash-dividend
adjustment; Iteration 2 settles the dividend adjustment. News availability uses
`max(created_at, updated_at)`, the cautious choice, because the vendor's records
are its current copy rather than an archive; the October run is a new acquisition,
not a byte-for-byte copy of the September inputs. FNSPID was not downloaded again
because its audit had already ruled it out.

The earlier corpus audit found extensive midnight-only timestamps and gaps for
other tickers. NVDA-only was the proof of concept's choice, because NVDA's news
times could be checked; Iteration 2 adds companies whose sources pass the same
audit. MSFT social posts are a separate benchmark; social features join the model
with the Iteration 2 divergence study.

## Executed prediction and calibration

Six arms at one/five sessions used shared rows, six folds, fixed seed and model
settings. Clean five-session macro-F1 is **0.2843** against stratified-random
**0.3287**, lift **-0.0444**. The deliberately centred Bollinger canary gives
lift **+0.2104**, fold-bootstrap interval **[+0.1698,+0.2421]**. This is a labelled
leakage failure, not useful prediction. The same-bar text arm compares two lag
rules and uses no future news.

| Mode | Rows | Raw macro-F1 | Calibrated macro-F1 | Brier before/after |
| --- | ---: | ---: | ---: | --- |
| Frozen | 186 | 0.3182 | 0.2238 | 0.7929 / 0.6105 |
| Refit transfer | 186 | 0.3116 | 0.2238 | 0.7760 / 0.6078 |

Five unavailable calibration outcomes were excluded, leaving 181 rows. Both
modes emit 186 Buy decisions. Buy mapping minimum 0.5344828 exceeds Hold maximum
0.2500000 and Sell maximum 0.3139535; common positive normalization preserves
ordering. These maps force Buy: the collapse comes from the calibration maps,
not the classifier, so retraining does not remove it. The viewer gives Observe
for every isotonic record and uses the 13 October temperature records as its
main cases (below).

Retained-model replay reproduces scores/probabilities. Native TreeSHAP matches
exported contributions, with maximum frozen residual about 1.02e-6 against the
unchanged 1e-4 tolerance. All 372 new guided records verify separately from the
372 archived records in portable CI. The recovered runtime meets declared
ranges; the October run is recorded under its own identity rather than as a
byte-for-byte restoration of the September inputs and lock file.

[Execution/replay summary](../evidence/fresh_alpaca_science_summary_20261012_run01.json) ·
[Calibration bounds](../evidence/calibration_global_bounds_20261013.json).

## Social comparison

Two hundred real MSFT posts produced 117 usable references and 83 exclusions.
Labels: 31 positive, 67 neutral, 19 negative. Chronological split: 93 development,
24 held out; held-out labels: 7 positive, 15 neutral, 2 negative. Single AI reference-construction pass, disclosed in report Chapter 7; human
labels and Cohen's kappa follow in Iteration 3.

| Candidate | Macro-F1 agreement | Exact agreement | Limit |
| --- | ---: | ---: | --- |
| CryptoBERT | 0.256410 | 15/24 | All neutral; positive/negative recall zero. |
| Cardiff | 0.601587 | 16/24 | Positive recall 4/7; negative 1/2. |

CryptoBERT's crypto-social domain does not automatically transfer to equity
tweets; Cardiff is a Twitter alternative. Both original classifiers completed
the same frozen sample. Cardiff leads this exploratory comparison. One prediction
changes exact agreement by 4.17 points; negative recall moves in fifty-point
steps. This is reference-label agreement, not deployment accuracy, significance,
NVDA transfer or return prediction. Raw logits, preprocessing/class mappings,
checkpoint/tokenizer identities and failed attempts are retained.

[Paired study](../evidence/social_study_review_20261013.json) ·
[CryptoBERT publisher](https://huggingface.co/ElKulako/cryptobert) ·
[Cardiff publisher](https://huggingface.co/cardiffnlp/twitter-roberta-base-sentiment-latest) ·
[FinBERT publisher](https://huggingface.co/ProsusAI/finbert).

## Explanation design and teacher pilot

Context supplies identity, horizon, probabilities, all eleven features, SHAP,
maintained definitions, coverage and limits. It invents no social observations
or classifier personalization. The guard checks supported claims/definitions,
not unrestricted semantic/causal validity. Strict mode refuses unparsed
sentences; default mode accepts them as unverifiable and says so, which the
unverifiable-rate target (<=0.15) measures.

Six actual assistant explanations pass strict checking: four train, two
validation. JSON is deterministically assembled, not a teacher completion.
Grouped dates retain 118 training, 30 validation and 38 test dates; actual pilot
examples exclude test dates. The six examples come from all-Buy records with
controlled wording, so they show that the pipeline works, not class coverage,
QLoRA-ready data or user benefit. Phi-3-mini is scored as a prompted baseline in
Iteration 3 and trained with QLoRA in Iteration 4; user benefit is tested in the
Iteration 4 sessions.

The Iteration 3 and 4 comparisons score raw prompted, student and teacher output
before gating and the emitted output separately. Measure numeric/directional/rank/vocabulary errors,
recall, unverifiable rate, retries/fallback and user interpretation. Preserve
evaluation freezes; do not tune on held-out results.

## Domain interpretation and next steps

Indicator meanings and model effects differ. RSI describes momentum; MACD
histogram momentum components; SMA200 distance/Bollinger position price relative
to trailing statistics; OBV slope price-associated volume. SHAP describes use
by this fitted model, not a market cause. News dispersion is trailing variation
of session-average polarity, not disagreement among individual headlines.

The baseline uses a fixed 16:00 New York cutoff, including early-close days;
Iteration 2 moves the cutoff to each session's actual close and settles the
dividend adjustment. Iteration 2 also audits each added company's news
timestamps and corporate actions, and Iteration 4 reports quiet and volatile
periods separately; until then the project makes no broad timing or prediction
claim. The rest of the whole-FYP work is scheduled: social divergence,
multi-company evaluation and the first deployment in Iteration 2; the prompted
explainer, performance tests and serving parity in Iteration 3; student
adaptation, the full evaluation and participant acceptance in Iteration 4. The
risk questions' wording is reviewed in Iteration 2; suitability advice for real
investors is outside an educational tool's scope.

## Multiclass and profile revision, 14 October 2026

The new temperature experiment retains the original model/trace bytes, fits one positive parameter on 181 earlier outcomes and preserves raw classes. Its upper-bound fit approaches uniform confidence (Brier about 0.6667), so it is a no-signal diagnosis: temperature reaches T = 1000 and Brier rounds to 0.6667, the constant one-third forecast. Frozen class counts are 40/51/95; refit 37/50/99. The primary UI abstains on insufficient confidence and rejects directional use of archived failed calibration. Complete tolerance scoring now has thirteen items plus five capacity questions; allowance controls confidence requirements without changing direction. CryptoBERT sanity probes produce positive/negative outputs; the neutral probe is negative. Reference labels remain unchanged and their single-pass construction is disclosed in the report methods.

## Audit revision: baselines, gates and explanation schedule

Saved `provenance.metrics` in both recovery01 engine modes gives XGBoost CV
macro-F1 **0.2843234954**, fold SD **0.0536851075**, and linear **0.2796068787**,
SD **0.0559261189**. The modes share this training CV result. On the final 186
cases, isotonic XGBoost is **0.2238095238** in both; linear frozen is
**0.1800094720**, refit **0.1896191338**. The **0.3182123510** frozen raw result
is a separate final-case score, not the six-fold **0.2843** CV mean.

Gate A is partly met: causal/unit controls and the centred canary are supported;
the one-session clean arm is PASS, but the five-session arm is BELOW_CHANCE, so
the chance-level condition is not met at that horizon. Iteration 2 repeats the
controls and the five-session clean test on the multi-company data. Gate B is not
passed: a small CV lift over linear and final-case isotonic improvement do not
meet the combined out-of-sample prediction/calibration conditions; Iteration 2
re-evaluates it with more companies and the divergence features.

Real temperature records all remain Observe even at maximum allowance (50%
threshold versus about 33% confidence). Controlled 0.70-confidence fixtures
exercise the policy separately. The implemented explainer is a deterministic
template plus grammar-based verifier. Prompted LLM prose with constrained claims
is scheduled for Mid-2 / Iteration 3; QLoRA is Iteration 4.

C1 is the timing harness/permanent canary, C2 the deterministic verifier that
keeps its rejection report and shows a checked fallback, and C3 the news/social
divergence ablation, whose test plan is fixed before it runs in Iteration 2. Novelty in imported sentiment/XGBoost/SHAP/QLoRA
and profit are not claimed. See report Chapters 2 and 5 for the primary-source
comparison, market formulas, LLM design and illustrative example.

Executed revisions: FinBERT `0bc2ac10dda6929bcb1f77ccc43c7ec5c424f031`,
CryptoBERT `9e37c910fe87727cb842a9ac55c6388256fe0f15`,
Cardiff `3216a57f2a0d9c45a2e6c20157c20c49fb4bf9c7`. Current publisher cards
state FinBERT weights CC BY-NC-SA 4.0, CryptoBERT MIT and Cardiff CC BY 4.0.
The recorded teacher family is OpenAI GPT-6; the service reports no serving
revision, so its outputs are saved. The exact Phi-3-mini checkpoint (MIT) is
chosen and verified in Iteration 3, and Mistral-7B-Instruct-v0.3 (Apache 2.0)
is used only if Phi-3-mini misses the explanation targets.
