"""The frozen decision record (brief section 7).

Everything downstream -- the template explainer, the verifier, the demo --
reads ONLY this record. That is the whole point of the design: because the
explainer's input is entirely structured and numeric, whether an
explanation is grounded is decidable by code rather than by another
model's opinion.

Two consequences the rest of the codebase depends on:

1. The record is frozen. Nothing downstream may mutate it, so a claim
   verified against the record stays verified.
2. The record is self-validating. A record that cannot exist (probabilities
   that do not sum to 1, a decision that is not the argmax, a top-k list
   that disagrees with the SHAP vector it was derived from) raises at
   construction rather than flowing into an explanation.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

DECISION_CLASSES = ("Buy", "Hold", "Sell")
RISK_TIERS = ("Conservative", "Balanced", "Aggressive")

PROB_SUM_TOL = 1e-6
SHAP_ADDITIVITY_TOL = 1e-4

NON_ADVICE_NOTICE = (
    "Research and educational output only. Not investment advice, not a "
    "recommendation to buy or sell any security."
)


@dataclass(frozen=True)
class FeatureContribution:
    """One feature's contribution to the predicted class."""

    name: str
    value: float
    shap_value: float
    rank: int
    direction: str  # "supports" | "opposes"

    def __post_init__(self) -> None:
        if self.direction not in ("supports", "opposes"):
            raise ValueError(
                f"FeatureContribution.direction must be 'supports' or 'opposes', "
                f"got {self.direction!r}"
            )
        if self.rank < 1:
            raise ValueError(f"FeatureContribution.rank is 1-based, got {self.rank}")
        # direction must agree with the sign it was derived from, or every
        # downstream directional check is verifying against a lie
        if self.shap_value > 0 and self.direction != "supports":
            raise ValueError(
                f"{self.name}: positive shap_value {self.shap_value} but "
                f"direction={self.direction!r}"
            )
        if self.shap_value < 0 and self.direction != "opposes":
            raise ValueError(
                f"{self.name}: negative shap_value {self.shap_value} but "
                f"direction={self.direction!r}"
            )


@dataclass(frozen=True)
class DecisionRecord:
    """The single source of truth for one decision.

    `shap_values` and `base_value` are for the PREDICTED class only
    (path-dependent TreeSHAP, no interaction values). Additivity --
    base_value + sum(shap_values) == raw model output for that class --
    is asserted at construction and again by tests/test_shap_additivity.py.
    """

    ticker: str
    session_date: str  # ISO date of the session the decision is FOR
    horizon_days: int
    decision: str
    probabilities: dict[str, float]
    feature_vector: dict[str, float]
    shap_values: dict[str, float]
    base_value: float
    raw_model_output: float
    top_k: tuple[FeatureContribution, ...]
    risk_tier: str
    model_version: str
    data_hashes: dict[str, str]
    seed: int
    created_utc: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    non_advice_notice: str = NON_ADVICE_NOTICE

    def __post_init__(self) -> None:
        if self.decision not in DECISION_CLASSES:
            raise ValueError(
                f"decision must be one of {DECISION_CLASSES}, got {self.decision!r}"
            )
        if self.risk_tier not in RISK_TIERS:
            raise ValueError(
                f"risk_tier must be one of {RISK_TIERS}, got {self.risk_tier!r}"
            )
        if set(self.probabilities) != set(DECISION_CLASSES):
            raise ValueError(
                f"probabilities must cover exactly {DECISION_CLASSES}, "
                f"got {sorted(self.probabilities)}"
            )

        total = sum(self.probabilities.values())
        if abs(total - 1.0) > PROB_SUM_TOL:
            raise ValueError(f"probabilities sum to {total}, not 1.0")

        argmax = max(self.probabilities, key=lambda c: self.probabilities[c])
        if argmax != self.decision:
            raise ValueError(
                f"decision {self.decision!r} is not the argmax of the "
                f"probabilities (argmax is {argmax!r})"
            )

        # the SHAP vector must describe the features that actually exist
        unknown = sorted(set(self.shap_values) - set(self.feature_vector))
        if unknown:
            raise ValueError(f"shap_values names absent from feature_vector: {unknown}")

        additive = self.base_value + sum(self.shap_values.values())
        if abs(additive - self.raw_model_output) > SHAP_ADDITIVITY_TOL:
            raise ValueError(
                f"SHAP additivity violated: base_value + sum(shap) = {additive}, "
                f"raw_model_output = {self.raw_model_output}"
            )

        # top_k must be a faithful, correctly-ordered view of shap_values --
        # the verifier's rank-consistency check depends on this holding
        for contribution in self.top_k:
            if contribution.name not in self.shap_values:
                raise ValueError(f"top_k names {contribution.name!r}, absent from shap_values")
            recorded = self.shap_values[contribution.name]
            if abs(recorded - contribution.shap_value) > SHAP_ADDITIVITY_TOL:
                raise ValueError(
                    f"top_k[{contribution.name}] shap_value {contribution.shap_value} "
                    f"disagrees with shap_values[{contribution.name}] {recorded}"
                )
        ranks = [c.rank for c in self.top_k]
        if ranks != list(range(1, len(self.top_k) + 1)):
            raise ValueError(f"top_k ranks must be 1..n in order, got {ranks}")
        magnitudes = [abs(c.shap_value) for c in self.top_k]
        if magnitudes != sorted(magnitudes, reverse=True):
            raise ValueError(
                f"top_k must be ordered by descending |shap_value|, got {magnitudes}"
            )

    @property
    def confidence(self) -> float:
        """Calibrated probability of the decided class."""
        return self.probabilities[self.decision]

    @property
    def feature_names(self) -> tuple[str, ...]:
        """The closed vocabulary the verifier validates feature mentions against."""
        return tuple(self.feature_vector)

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self, **kwargs) -> str:
        return json.dumps(self.to_dict(), **kwargs)

    @classmethod
    def from_dict(cls, payload: dict) -> DecisionRecord:
        data = dict(payload)
        data["top_k"] = tuple(FeatureContribution(**c) for c in data.get("top_k", ()))
        return cls(**data)


def rank_contributions(
    shap_values: dict[str, float],
    feature_vector: dict[str, float],
    k: int = 5,
) -> tuple[FeatureContribution, ...]:
    """Top-k contributors by absolute SHAP magnitude, ranked 1..k.

    A feature with exactly zero contribution is excluded: it did not push
    the decision either way, and admitting it would let an explanation
    cite a feature that contributed nothing.
    """
    if k < 1:
        raise ValueError(f"k must be >= 1, got {k}")
    missing = sorted(set(shap_values) - set(feature_vector))
    if missing:
        raise ValueError(f"shap_values names absent from feature_vector: {missing}")

    ordered = sorted(shap_values.items(), key=lambda kv: abs(kv[1]), reverse=True)
    contributions = []
    for rank, (name, shap_value) in enumerate(ordered[:k], start=1):
        if shap_value == 0:
            break
        contributions.append(
            FeatureContribution(
                name=name,
                value=feature_vector[name],
                shap_value=shap_value,
                rank=rank,
                direction="supports" if shap_value > 0 else "opposes",
            )
        )
    return tuple(contributions)
