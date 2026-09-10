"""Tab 2 — Decision.

One decision, end to end: the risk profile, the decision and its calibrated
probability, what drove it, the deterministic explanation, and the per-claim
verifier report. Then the control that matters most for the defence — corrupt
the explanation and watch the verifier reject it and the template take over.

This tab states plainly that the model is degenerate. Every one of the 186
emitted decisions is Buy. A panel member should learn that from the page, not
by clicking through dates and noticing.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

REPO_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT))

from app import risk_quiz, theme  # noqa: E402
from investify.decision_record import DecisionRecord  # noqa: E402
from investify.explain.fixtures import CORRUPTION_KINDS, corrupt  # noqa: E402
from investify.explain.pipeline import emit  # noqa: E402
from investify.explain.template import render as render_template  # noqa: E402

ARTIFACTS = REPO_ROOT / "artifacts"

# Alpaca first: it is the corpus with genuine publication times, so it is the
# one the decision path should demonstrate. FNSPID stays selectable because
# both are reported -- neither replaces the other.
CORPUS_RECORDS = {
    "alpaca": ("Alpaca / Benzinga", ARTIFACTS / "decision_records_alpaca.json"),
    "fnspid": ("FNSPID", ARTIFACTS / "decision_records.json"),
}

# The five the verifier rejects outright. vague_unverifiable is kept
# selectable but is honestly a non-rejection -- see the note rendered below.
DETECTABLE_KINDS = [k for k in CORRUPTION_KINDS if k != "vague_unverifiable"]

KIND_LABELS = {
    "wrong_probability": "State the wrong probability",
    "wrong_shap_magnitude": "State the wrong contribution size",
    "flipped_direction": "Flip a contribution's direction",
    "promoted_minor_feature": "Promote a minor feature to a headline cause",
    "invented_feature_name": "Invent a feature that does not exist",
    "vague_unverifiable": "Add a vague, unverifiable sentence",
}


@st.cache_data
def load_records(path_str: str) -> dict:
    return json.loads(Path(path_str).read_text())


def _available_corpora() -> list[str]:
    return [k for k, (_, path) in CORPUS_RECORDS.items() if path.exists()]


def _metric_row(verification) -> None:
    metrics = [
        ("Numeric fidelity", verification.numeric_fidelity, 0.98, "≥ 0.98"),
        ("Directional consistency", verification.directional_consistency, 0.95, "≥ 0.95"),
        ("Claim recall", verification.claim_recall, 0.80, "≥ 0.80"),
        ("Unverifiable rate", verification.unverifiable_rate, 0.15, "≤ 0.15"),
    ]
    cols = st.columns(4)
    for col, (label, value, _threshold, rule) in zip(cols, metrics):
        col.metric(label, f"{value:.3f}", help=f"Pass condition {rule}")


def _round_for_display(claims: pd.DataFrame) -> pd.DataFrame:
    """Round numeric-looking claim values for projector legibility.

    Display only -- verification already happened at full precision, and the
    tolerances it applied (0.5 percentage points on probabilities, 1e-3 on
    SHAP values) are far coarser than the rounding here, so nothing that was
    checked is hidden by it.
    """
    def fmt(value):
        try:
            return f"{float(value):.4f}"
        except (TypeError, ValueError):
            return value

    out = claims.copy()
    for column in ("claimed", "actual"):
        if column in out.columns:
            out[column] = out[column].map(fmt)
    return out


def render() -> None:
    theme.inject()

    available = _available_corpora()
    if not available:
        st.error(
            "No decision records found. Run "
            "`uv run python scripts/build_decision_records.py --corpus alpaca` "
            "to generate `artifacts/decision_records_alpaca.json`."
        )
        return

    if len(available) > 1:
        corpus = st.radio(
            "News corpus",
            available,
            format_func=lambda k: CORPUS_RECORDS[k][0],
            horizontal=True,
            help="The decision, its attribution and its explanation are all "
                 "rebuilt from the selected corpus.",
        )
    else:
        corpus = available[0]

    payload = load_records(str(CORPUS_RECORDS[corpus][1]))
    records = [DecisionRecord.from_dict(r) for r in payload["decision_records"]]
    provenance = payload["provenance"]
    by_date = {r.session_date: r for r in records}
    horizon = records[0].horizon_days

    decisions = pd.Series([r.decision for r in records]).value_counts().to_dict()
    only_class = len(decisions) == 1

    # read from this corpus's own run rather than hardcoding one corpus's figures
    metrics = provenance.get("metrics", {})
    brier_before = f"{metrics['brier_before']:.3f}" if "brier_before" in metrics else "—"
    brier_after = f"{metrics['brier_after']:.3f}" if "brier_after" in metrics else "—"

    if only_class:
        st.markdown(
            f"""
            <div class="caveat">
              <b>This model is degenerate, and the demo shows it on purpose.</b>
              All {len(records)} decisions in the evaluation fold are
              <b>{next(iter(decisions))}</b>. Isotonic calibration improved the Brier
              score ({brier_before} → {brier_after}) while collapsing the classifier
              into a constant predictor. This happens on <b>both</b> news corpora, so
              it is a property of the model and the calibration set size, not of the
              text. The clean pipeline has no predictive signal at this horizon —
              see the Leakage Lab tab.
              <br><br>
              What this tab demonstrates is the <b>decision plumbing</b> — attribution,
              deterministic explanation, and claim-level verification — not a
              usable trading signal.
            </div>
            """,
            unsafe_allow_html=True,
        )

    left, right = st.columns([1, 2], gap="large")

    with left:
        st.markdown("## Risk profile")
        st.caption(
            "Display only. The model takes technical indicators and sentiment "
            "features as inputs — the risk tier conditions nothing in this spike."
        )
        capacity, tolerance, tier = risk_quiz.render_quiz()
        st.markdown(
            f"Capacity **{capacity}**, tolerance **{tolerance}** → "
            f"profile **{tier}** (the more restrictive of the two)."
        )

    with right:
        st.markdown("## Decision")
        dates = sorted(by_date)
        chosen = st.select_slider(
            f"Session date ({len(dates)} sessions in the evaluation fold)",
            options=dates,
            value=dates[len(dates) // 2],
        )
        record = by_date[chosen]

        head = st.columns([1, 1, 2])
        head[0].metric(f"{record.ticker} — {horizon}-day view", record.decision)
        head[1].metric("Calibrated probability", f"{record.confidence:.1%}")
        head[2].markdown(
            "Probability breakdown  \n"
            + "  \n".join(
                f"`{cls:<5}` {p:.1%}" for cls, p in record.probabilities.items()
            )
        )

        st.markdown("### What drove it")
        contributions = pd.DataFrame(
            [
                {
                    "feature": c.name,
                    "contribution": c.shap_value,
                    "value": c.value,
                    "direction": c.direction,
                }
                for c in record.top_k
            ]
        )
        st.caption(
            f"TreeSHAP contributions toward the predicted class "
            f"(**{record.decision}**), ranked by magnitude. Base value "
            f"{record.base_value:+.4f}; contributions and base value sum to the "
            f"raw model output {record.raw_model_output:+.4f}."
        )
        st.bar_chart(
            contributions.set_index("feature")["contribution"],
            horizontal=True,
            color=theme.VERDICT_COLORS["PASS"],
        )
        st.dataframe(contributions, hide_index=True, use_container_width=True)

    st.divider()

    # --- explanation + verification
    st.markdown("## Explanation, and whether it can be trusted")

    corrupt_it = st.toggle(
        "Corrupt this explanation",
        help="Injects a specific error and runs it through the same emit path.",
    )

    if corrupt_it:
        kind = st.selectbox(
            "Error to inject",
            CORRUPTION_KINDS,
            index=CORRUPTION_KINDS.index(DETECTABLE_KINDS[2])
            if DETECTABLE_KINDS[2] in CORRUPTION_KINDS
            else 0,
            format_func=lambda k: KIND_LABELS.get(k, k),
        )
        clean = render_template(record)
        corrupted = corrupt(record, clean, kind, np.random.default_rng(record.seed))
        emitted = emit(record, candidate=corrupted.explanation)

        if emitted.replaced_by_template:
            st.markdown(
                f"<span style='color:{theme.VERDICT_COLORS['LEAK']};font-weight:600'>"
                f"Rejected.</span> The corrupted explanation failed verification "
                f"({', '.join(emitted.verification.failed_metrics) or 'claim-level checks'}) "
                f"and was replaced by the deterministic template. The user never sees it.",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"<span style='color:{theme.VERDICT_COLORS['BELOW_CHANCE']};font-weight:600'>"
                f"Not rejected — and this is a real limitation, shown honestly.</span> "
                f"The injected sentence <i>is</i> correctly classified as an unverifiable "
                f"claim, but one vague line against ~19 correct concrete claims gives an "
                f"unverifiable rate of {emitted.verification.unverifiable_rate:.2f}, under "
                f"the 0.15 threshold. The verifier bounds how much of an explanation can be "
                f"ungrounded; it does not certify that every sentence earns its place.",
                unsafe_allow_html=True,
            )

        with st.expander("The corrupted text that was checked", expanded=False):
            st.code(corrupted.explanation.text, language=None)
    else:
        emitted = emit(record)

    st.markdown("### What is shown to the user")
    st.code(emitted.text, language=None)

    st.markdown("### Verifier report")
    _metric_row(emitted.verification)
    st.caption(
        "All four are reported, never a single headline score. An explanation "
        "vague enough to make every claim unverifiable would score perfect "
        "groundedness while saying nothing — the unverifiable rate is what "
        "catches that."
    )

    table = emitted.verification.as_table()
    claims = pd.DataFrame(table) if not isinstance(table, pd.DataFrame) else table
    st.dataframe(
        _round_for_display(claims),
        hide_index=True,
        use_container_width=True,
        height=320,
    )

    st.caption(
        f"Model {provenance.get('model_version', 'unknown')}, seed {record.seed}. "
        f"{record.non_advice_notice}"
    )
