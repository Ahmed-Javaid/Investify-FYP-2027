"""The emit path: nothing reaches a user unverified (brief section 7).

The rule is "any explanation failing verification is replaced by the
deterministic template, so an unverified explanation is never emitted."
In this spike the template is also the only generator, so the fallback
can never actually fire -- and that is exactly why this module exists as
a real, tested seam rather than a comment: the full project swaps a
QLoRA-distilled model in as the candidate generator, and at that point
this is the only thing standing between a hallucinated explanation and
the user.

`emit()` therefore takes an optional `candidate` explanation. Given one,
it verifies it and falls back to the template if it fails. Given none,
it renders and verifies the template itself, which must always pass --
if the template ever fails its own verifier, something is wrong with one
of them, and that is raised rather than quietly returned.
"""
from dataclasses import dataclass

from investify.decision_record import DecisionRecord
from investify.explain.template import Explanation, render
from investify.explain.verifier import VerificationResult, verify


@dataclass(frozen=True)
class EmittedExplanation:
    """What the demo renders: the text, the per-claim verifier report
    behind it, and whether a candidate was rejected on the way."""

    explanation: Explanation
    verification: VerificationResult
    replaced_by_template: bool
    rejected_candidate: Explanation | None = None

    @property
    def text(self) -> str:
        return self.explanation.text


def emit(record: DecisionRecord, candidate: Explanation | None = None) -> EmittedExplanation:
    """Verify `candidate` and emit it, or fall back to the deterministic
    template. With no candidate, emit the verified template directly."""
    if candidate is not None:
        result = verify(record, candidate.text, candidate.payload)
        if result.passed:
            return EmittedExplanation(
                explanation=candidate,
                verification=result,
                replaced_by_template=False,
            )
        fallback = render(record)
        fallback_result = verify(record, fallback.text, fallback.payload)
        _assert_template_verifies(record, fallback_result)
        return EmittedExplanation(
            explanation=fallback,
            verification=fallback_result,
            replaced_by_template=True,
            rejected_candidate=candidate,
        )

    explanation = render(record)
    result = verify(record, explanation.text, explanation.payload)
    _assert_template_verifies(record, result)
    return EmittedExplanation(
        explanation=explanation,
        verification=result,
        replaced_by_template=False,
    )


def _assert_template_verifies(record: DecisionRecord, result: VerificationResult) -> None:
    """The deterministic template is grounded by construction. If it fails
    its own verifier, one of the two is broken and the failure must be
    loud -- silently emitting it would defeat the entire mechanism."""
    if not result.passed:
        raise ValueError(
            f"the deterministic template failed verification for "
            f"{record.ticker} {record.session_date}: failed metrics "
            f"{result.failed_metrics}. The template is grounded by construction, "
            f"so this indicates a bug in template.py or verifier.py, not a bad "
            f"explanation."
        )
