# Phase 0 report: FNSPID corpus acquisition probe

**Status: STOP AND REPORT, per brief. Timebox was 2 hours; this took ~3.5 hours, almost entirely network/tooling debugging, not analysis. Waiting for confirmation before Phase 1.**

## 1. Source chosen

`Zihan1004/FNSPID` on Hugging Face Hub (dataset repo). Verified canonical: author matches the paper (Zihan Dong), and the repo's `arxiv:2402.06698` tag matches the brief's own citation exactly. 41 other repos on HF matched a search for "FNSPID" — all forks/derivatives, all far behind on downloads (6,487 vs. next-highest 588) and likes (121 vs. next-highest 9).

License: **CC BY-NC-4.0** — non-commercial only. Fine for this FYP; would block any future commercial framing without contacting the authors.

Repo contains 4 files (listed via HF Hub API, no download needed for this step):

| File | Size |
|---|---|
| `Stock_news/nasdaq_exteral_data.csv` | 23.23 GB |
| `Stock_news/All_external.csv` | 5.73 GB |
| `Stock_price/full_history.zip` | 589.5 MB |
| `README.md` | 2 KB |

Both CSVs carry `Date`, `Article_title`, `Stock_symbol` — the minimum required columns. `All_external.csv` is the smaller file that meets the minimum, so it was the first one fully processed, per the brief's instruction to identify "the smallest file that contains, at minimum" those columns.

## 2. Size pulled

`All_external.csv` was streamed and filtered **in full** — 13,057,514 rows scanned, all 5,731,397,037 bytes accounted for (byte count matches the upstream `content-length` exactly), 5,494 rows matched AAPL/NVDA/TSLA. Never held more than one ~1MB buffer in memory; matched rows checkpointed to disk incrementally.

`nasdaq_exteral_data.csv` was only **sampled** — 6 range requests of 50MB each (~300MB, ~1.3% of the file) at different offsets. A full scan was not attempted; see §6.

## 3. Timestamp granularity — the single most important fact, and it's bad news

For our 3 actual tickers, in the fully-scanned file:

| Ticker | Rows | Fraction at exactly 00:00:00 UTC |
|---|---|---|
| AAPL | 473 | **97.9%** |
| NVDA | 3,146 | **99.7%** |
| TSLA | 1,875 | **99.5%** |

The 6 samples from the larger file show the same pattern across whichever tickers happened to land in-sample: 94.5–100% midnight.

Two files, independently sourced (one Benzinga-only by publisher names, one broader), and the pattern holds in both: **the overwhelming majority of `Date` values in FNSPID are date-only, truncated or defaulted to midnight UTC.** Genuine intraday timestamps exist — real, varied times like `07:33:26` and `04:14:08` show up — but they're a small minority (roughly 0.3–5% depending on ticker/sample), and the same publishers appear in both buckets, which rules out "some sources only give dates" as the explanation. This looks like a data-quality property of the corpus itself, not a source-specific gap.

**Consequence for the spike:** the brief's 16:00 ET session-cutoff rule, and the `E_SAMEBAR_TEXT` leak arm that depends on knowing whether a headline landed before or after the close, are only meaningfully testable on the small slice of rows that carry a real timestamp. Building the full harness against the other ~95-99% would be building against a fact the data doesn't actually contain — exactly the kind of quiet, structural leakage risk this spike exists to catch, just showing up one layer earlier than expected (in the corpus, not the pipeline).

## 4. Per-ticker coverage

Full scan of `All_external.csv`:

| Ticker | Date range | Rows | 2018-2023 window |
|---|---|---|---|
| AAPL | 2020-03-09 → 2020-06-10 | 473 | Only a 3-month slice of 2020 |
| NVDA | 2011-03-03 → 2020-06-10 | 3,146 | 2018: 526, 2019: 508, 2020: 309. **Nothing 2021-2023.** |
| TSLA | 2019-07-01 → 2020-06-10 | 1,875 | 2019: 733, 2020: 1,142. **Nothing 2021-2023.** |

**All three tickers stop in June 2020.** None of them reach the brief's committed 2018–2023 window beyond mid-2020. This file alone cannot support the spike as scoped.

Samples from `nasdaq_exteral_data.csv` (not ticker-specific — see caveat above) show dates reaching **2023-12-16**, the most recent observed. This file appears to carry the 2021-2023 coverage `All_external.csv` lacks, but this hasn't been confirmed for AAPL/NVDA/TSLA specifically — no rows for our 3 tickers landed in any of the 6 samples (23GB file, thousands of tickers, low density per random sample — expected, not a bad sign, just means a full scan is needed for a real answer).

## 5. What this changes

Two separate problems, not one:

1. **Coverage**: `All_external.csv` alone doesn't reach 2018–2023 for any of the 3 tickers. `nasdaq_exteral_data.csv` looks more promising on date range but is unverified for our tickers and would take an estimated 2.5–3 hours to fully scan at the throughput observed tonight (see §6) — not a small ask against a Friday deadline.
2. **Granularity**: even where data exists, real intraday timestamps are rare. This isn't fixed by picking the other file — the pattern held in both.

Given both, the honest read is: **the corpus, as currently understood, does not straightforwardly support the same-bar-vs-next-bar leak arm across the full universe the brief committed to.** This is the kind of finding the brief explicitly says is worth more than a clean confirmation — but it does mean a scope decision is needed before Phase 1 starts, not after.

## 6. Process notes (why this took 3.5 hours, not 2)

- HF's backing storage for this dataset throttled to ~1–2.3 MB/s regardless of method tried: single connection, 8-way parallel range requests (worse than single — 0.9 MB/s aggregate, likely per-client throttling), and `pandas.read_csv(url, ...)` via its own urllib-based streaming (which stalled almost completely for reasons not fully diagnosed — abandoned in favor of a working method rather than debugged further).
- The first working full-file attempt crashed at 75% (~37 minutes in) on a CSV parsing bug: manually splitting the byte buffer on the last newline occasionally cut a quoted multi-line field in half. Fixed by routing the network stream through a proper file-like adapter directly into pandas' own C tokenizer (correctness verified against a synthetic adversarial test before the real rerun), plus incremental checkpointing so a repeat crash wouldn't lose completed work again.
- A full scan of `nasdaq_exteral_data.csv` (23GB) at the observed ~2.3 MB/s would take roughly 170 minutes. Not attempted tonight given the timebox already blown; flagged as the next step if the user wants ticker-specific confirmation rather than the file-level sample evidence above.

## Not yet done (next steps, pending your call)

- Full scan of `nasdaq_exteral_data.csv` restricted to AAPL/NVDA/TSLA, to get real per-ticker coverage and granularity numbers for the file that might actually reach 2021-2023.
- Evaluating non-FNSPID alternatives (GDELT, live yfinance/RSS headlines) per the brief's instructions for when a source proves unworkable — not started, since FNSPID isn't conclusively unworkable yet, just conclusively imperfect on the file examined so far.
