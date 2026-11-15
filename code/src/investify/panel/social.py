"""Reddit titles to per-session social features and the two divergence features, exactly as
code/config/protocols/c3_divergence_20261115_v1.yaml fixes them.

Titles are matched to companies by the rule file's matching rule, scored with the Mid-1
Cardiff checkpoint (polarity = P(positive) - P(negative)), mapped to sessions with the
actual-close rule and joined to each row from the prior session only, as the news features
are. Raw titles stay local; only per-session aggregates leave this module.
"""
import hashlib
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd

from investify.features.assembly import add_backward_only_momentum, aggregate_session_sentiment, asof_join_features
from investify.sentiment_inference import preprocess

DROPPED_TITLES = {"", "[deleted]", "[removed]"}
CARDIFF_REVISION = "3216a57f2a0d9c45a2e6c20157c20c49fb4bf9c7"
CARDIFF = Path("E:/AI-Tools/Cache/social-models-original/20261012_run01/cardiff") / CARDIFF_REVISION
SOCIAL_FEATURES = ["social_polarity", "social_volume_z", "social_mom_3d"]

_TICKERS = {"NVDA": ["NVDA"], "AAPL": ["AAPL"], "TSLA": ["TSLA"], "MSFT": ["MSFT"], "META": ["FB", "META"],
            "AMD": ["AMD"], "PLTR": ["PLTR"]}
_NAMES = {"NVDA": ["nvidia"], "AAPL": ["apple"], "TSLA": ["tesla"], "MSFT": ["microsoft"],
          "META": ["facebook", "meta platforms"], "AMD": ["advanced micro devices"], "PLTR": ["palantir"]}
PATTERNS = {company: re.compile("|".join(
    [rf"(?<![A-Za-z0-9])\$?{symbol}(?![A-Za-z0-9])" for symbol in _TICKERS[company]]
    + [rf"(?i:\b{re.escape(name)}\b)" for name in _NAMES[company]])) for company in _TICKERS}


def read_snapshot(snapshot: Path) -> pd.DataFrame:
    """Every saved post once, with how it was found (title search or full listing)."""
    rows = []
    for page in sorted(Path(snapshot).rglob("page-*.json")):
        record = json.loads(page.read_text(encoding="utf-8"))
        found_by = "listing" if page.parent.name == "_listing" else "title_search"
        for post in record["posts"]:
            rows.append({"id": post["id"], "subreddit": post["subreddit"], "created_utc": int(post["created_utc"]),
                         "title": post.get("title") or "", "found_by": found_by})
    frame = pd.DataFrame(rows)
    if frame.empty:
        raise ValueError(f"No posts in {snapshot}")
    frame = frame.sort_values(["found_by", "id"]).drop_duplicates("id", keep="last")   # 'title_search' sorts last
    return frame.sort_values(["created_utc", "id"]).reset_index(drop=True)


def match_companies(posts: pd.DataFrame, companies) -> pd.DataFrame:
    """One row per (company, post) whose title mentions the company under the rule file's rule."""
    kept = posts[~posts["title"].str.strip().isin(DROPPED_TITLES)]
    parts = []
    for company in companies:
        mask = kept["title"].map(lambda title: bool(PATTERNS[company].search(title))).astype(bool)
        hit = kept.loc[mask].copy()
        hit.insert(0, "ticker", company)
        parts.append(hit)
    matched = pd.concat(parts, ignore_index=True)
    matched["event_ts"] = pd.to_datetime(matched["created_utc"], unit="s", utc=True)
    return matched


def doc_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class CardiffScorer:
    """Batch scoring with an on-disk cache keyed by the preprocessed title's SHA-256."""

    def __init__(self, cache_dir: Path, threads: int = 10, max_length: int = 128):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        torch.set_num_threads(threads)
        self.torch, self.max_length = torch, max_length
        self.tokenizer = AutoTokenizer.from_pretrained(str(CARDIFF), local_files_only=True)
        self.model = AutoModelForSequenceClassification.from_pretrained(str(CARDIFF), local_files_only=True).eval()
        labels = {name.lower(): index for index, name in self.model.config.id2label.items()}
        self.positive, self.negative = int(labels["positive"]), int(labels["negative"])
        self.cache_path = Path(cache_dir) / "cardiff_scores.parquet"
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache = (pd.read_parquet(self.cache_path) if self.cache_path.exists()
                      else pd.DataFrame(columns=["doc_hash", "polarity"]))

    def score(self, titles: pd.Series, batch_size: int = 64, save_every: int = 200) -> pd.Series:
        texts = titles.map(lambda title: preprocess(title, "tweet_mentions_urls"))
        hashes = texts.map(doc_hash)
        known = set(self.cache["doc_hash"])
        todo = pd.DataFrame({"text": texts, "doc_hash": hashes}).drop_duplicates("doc_hash")
        todo = todo[~todo["doc_hash"].isin(known)]
        new_rows = []
        for batch_number, start in enumerate(range(0, len(todo), batch_size), 1):
            batch = todo.iloc[start:start + batch_size]
            with self.torch.no_grad():
                encoded = self.tokenizer(list(batch["text"]), truncation=True, max_length=self.max_length,
                                         padding=True, return_tensors="pt")
                probs = self.torch.softmax(self.model(**encoded).logits, dim=-1).numpy()
            new_rows.append(pd.DataFrame({"doc_hash": batch["doc_hash"].to_numpy(),
                                          "polarity": probs[:, self.positive] - probs[:, self.negative]}))
            if batch_number % save_every == 0:
                self._save(new_rows)
                new_rows = []
                print(f"  Cardiff: {start + len(batch)}/{len(todo)} titles scored", flush=True)
        self._save(new_rows)
        lookup = self.cache.set_index("doc_hash")["polarity"]
        return hashes.map(lookup)

    def _save(self, new_rows):
        if new_rows:
            self.cache = pd.concat([self.cache, *new_rows], ignore_index=True).drop_duplicates("doc_hash")
            self.cache.to_parquet(self.cache_path, index=False)


def social_session_features(scored: pd.DataFrame, calendar) -> pd.DataFrame:
    """Per (company, session): social polarity, volume z-score and 3-session momentum, computed
    backward-only with the same functions as the news features."""
    frame = scored.copy()
    frame["session"] = frame["event_ts"].map(calendar.session_for)
    sessions = add_backward_only_momentum(aggregate_session_sentiment(frame))
    renamed = sessions.rename(columns={"mean_polarity": "social_polarity", "volume_z": "social_volume_z",
                                       "mom_3d": "social_mom_3d", "mention_volume": "social_posts"})
    return renamed[["ticker", "session", "social_polarity", "social_volume_z", "social_mom_3d", "social_posts"]]


def add_c3_features(matrix: pd.DataFrame, social: pd.DataFrame, max_lookback_days: int) -> pd.DataFrame:
    """Join the prior session's social features to every row and add both divergence features."""
    base = matrix.drop(columns=[c for c in SOCIAL_FEATURES + ["social_posts"] if c in matrix], errors="ignore")
    joined = asof_join_features(base, social, max_lookback_days=max_lookback_days)
    joined = joined.sort_values(["date", "ticker"], kind="mergesort").reset_index(drop=True)
    if not joined[["ticker", "date"]].equals(matrix[["ticker", "date"]].reset_index(drop=True)):
        raise ValueError("Joining social features changed the rows")
    joined["div_news_social"] = joined["mean_polarity"] - joined["social_polarity"]
    by_company = joined.groupby("ticker", group_keys=False)
    r5 = by_company["close"].transform(lambda close: close / close.shift(5) - 1)
    sigma20 = by_company["close"].transform(lambda close: close.pct_change().rolling(20, min_periods=20).std())
    joined["div_news_tech"] = joined["mean_polarity"] - np.tanh(r5 / (sigma20 * np.sqrt(5)))
    return joined
