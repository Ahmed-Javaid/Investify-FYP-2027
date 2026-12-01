"""Load the audited panel's inputs and score its headlines, identically for every Iteration 2 run.

Prices are the split- and dividend-adjusted daily bars (adjustment=all); news is each
admitted company's headlines with event time max(created_at, updated_at). Headlines are
scored with the local FinBERT checkpoint once and cached by text hash; NVDA's October
scores seed the cache, whose source file is never changed.
"""
from pathlib import Path
import hashlib
import shutil

import pandas as pd

from investify.panel.data import bars_frame, news_frame, read_pages

FINBERT = Path("E:/AI-Tools/Cache/models/ProsusAI_finbert_0bc2ac10dda6929bcb1f77ccc43c7ec5c424f031")
FINBERT_REVISION = "0bc2ac10dda6929bcb1f77ccc43c7ec5c424f031"
OCTOBER_SCORES = Path("E:/AI-Tools/Cache/finbert_scores/alpaca_revision_conservative_20261012_run01/finbert_scores.parquet")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_audited_inputs(audit: dict, rule: dict):
    """Prices and news for every company the audit admitted, checked against the audit's counts.

    The news window is the audit rule's (each candidate's window_start, else the rule window),
    exactly as scripts/audit_panel_companies.py read it, so holiday headlines that map to the
    first session are kept.
    """
    snapshot = Path(audit["snapshot"])
    starts = {candidate["ticker"]: candidate.get("window_start", rule["window"]["start"])
              for candidate in rule["candidates"]}
    starts.setdefault(rule["reference_company"]["ticker"], rule["window"]["start"])
    prices, news, inputs = {}, {}, {}
    for ticker in audit["admitted"]:
        company = audit["companies"][ticker]
        folder = Path(company["news_source"])
        symbols = ["FB", "META"] if ticker == "META" else [ticker]
        frame, counts = news_frame(read_pages(folder), ticker=ticker, symbols=symbols,
                                   start=starts[ticker], end=rule["window"]["end"])
        if counts["kept_rows"] != company["news_counts"]["kept_rows"]:
            raise ValueError(f"{ticker}: news rows differ from the audit")
        bars = bars_frame(read_pages(snapshot / ticker / "prices" / "all"), ticker)
        prices[ticker] = bars[["ticker", "date", "open", "high", "low", "close", "volume"]].copy()
        news[ticker] = frame
        inputs[ticker] = {"news_pages": str(folder), "news_rows": int(len(frame)),
                          "price_pages": str(snapshot / ticker / "prices" / "all"), "price_rows": int(len(bars)),
                          "price_adjustment": "all (split and cash dividend)"}
    return prices, news, inputs


def score_headlines(news: dict[str, pd.DataFrame], cache_dir: Path, threads: int):
    """Attach FinBERT polarity to every headline, scoring only texts not already cached."""
    import torch
    from investify.features.sentiment import FinBERTScorer

    torch.set_num_threads(threads)
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / "finbert_scores.parquet"
    seeded = False
    if not cache_file.exists() and OCTOBER_SCORES.exists():
        shutil.copyfile(OCTOBER_SCORES, cache_file)
        seeded = True
    scorer = FinBERTScorer(str(cache_dir), device="cpu", model_path=FINBERT)
    texts = pd.concat([frame[["headline"]] for frame in news.values()], ignore_index=True).drop_duplicates()
    scorer.score(texts, text_col="headline", batch_size=64)
    scored = {}
    for ticker, frame in news.items():
        merged = scorer.score(frame, text_col="headline")
        if merged["polarity"].isna().any():
            raise ValueError(f"{ticker}: headlines without a score")
        scored[ticker] = merged
    return scored, {"cache": str(cache_file), "cache_sha256": sha256_file(cache_file),
                    "seeded_from_october_cache": seeded, "model_path": str(FINBERT), "revision": FINBERT_REVISION,
                    "unique_headlines": int(len(texts)), "threads": threads}
