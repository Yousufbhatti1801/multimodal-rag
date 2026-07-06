from __future__ import annotations

from insurance_pipeline.claim.constants import SIG_DAMAGE_DETECTED
from insurance_pipeline.claim.policy import RoutingPolicy, decide, score_signals
from insurance_pipeline.claim.schema import ConsistencyResult, PrecedentHit

CONSISTENT = ConsistencyResult(overall_consistent=True)
INCONSISTENT = ConsistencyResult(overall_consistent=False)
UNDECIDED = ConsistencyResult.undecided("not run")


def _policy(**overrides) -> RoutingPolicy:
    return RoutingPolicy(**overrides)


# -- ordering of fail-safe overrides -----------------------------------------


def test_precheck_failure_overrides_everything_first():
    policy = _policy()
    rec, score, reasons = decide(
        policy,
        fraud_signals=["exif_software_editor"],  # would also be a hard signal
        stage_failures=["detection: boom"],  # would also be a stage failure
        precheck_failures=["no photos submitted"],
        consistency=CONSISTENT,
    )
    assert rec == "review"
    assert score == 0.0
    assert any("pre-check failed" in r for r in reasons)
    # No scoring/hard-signal/stage-failure reasons leaked through.
    assert not any("component failure" in r for r in reasons)
    assert not any("hard signal" in r for r in reasons)


def test_stage_failure_overrides_scoring_and_hard_signals():
    policy = _policy()
    rec, score, reasons = decide(
        policy,
        fraud_signals=["exif_software_editor"],
        stage_failures=["detection: boom"],
        precheck_failures=[],
        consistency=CONSISTENT,
    )
    assert rec == "review"
    assert score == 0.0
    assert any("component failure: detection: boom" in r for r in reasons)
    assert not any("hard signal" in r for r in reasons)


def test_hard_signal_overrides_scoring_even_with_perfect_score():
    policy = _policy()
    rec, score, reasons = decide(
        policy,
        fraud_signals=[SIG_DAMAGE_DETECTED, "exif_software_editor"],
        stage_failures=[],
        precheck_failures=[],
        consistency=CONSISTENT,
    )
    assert rec == "review"
    assert any("hard signal" in r and "exif_software_editor" in r for r in reasons)


def test_undecided_consistency_overrides_a_high_score():
    policy = _policy()
    rec, score, reasons = decide(
        policy,
        fraud_signals=[SIG_DAMAGE_DETECTED],
        stage_failures=[],
        precheck_failures=[],
        consistency=UNDECIDED,
    )
    assert rec == "review"
    assert any("missing evidence" in r for r in reasons)


def test_low_confidence_overrides_before_score_cutoffs():
    # neutral(0.5) + consistency_agrees(0.3) = 0.8 — would clear approve_score
    # (0.8) but not this policy's raised confidence_floor.
    policy = _policy(confidence_floor=0.9)
    rec, score, reasons = decide(
        policy,
        fraud_signals=[],
        stage_failures=[],
        precheck_failures=[],
        consistency=CONSISTENT,
    )
    assert rec == "review"
    assert any("below floor" in r for r in reasons)


# -- score-based recommendation reachability ---------------------------------


def test_approve_reachable_with_clear_signals_and_high_score():
    policy = _policy()
    rec, score, reasons = decide(
        policy,
        fraud_signals=[SIG_DAMAGE_DETECTED],
        stage_failures=[],
        precheck_failures=[],
        consistency=CONSISTENT,
    )
    assert rec == "approve"
    assert score >= policy.approve_score
    assert any("clears approve threshold" in r for r in reasons)


def test_reject_reachable_with_strong_negative_signal():
    policy = _policy()
    rec, confidence, reasons = decide(
        policy,
        fraud_signals=[],
        stage_failures=[],
        precheck_failures=[],
        consistency=INCONSISTENT,
    )
    assert rec == "reject"
    assert confidence >= policy.confidence_floor  # confident, just in the reject direction
    assert any("reject threshold" in r for r in reasons)


def test_inconclusive_score_routes_to_review():
    # damage_detected alone (no consistency stage run — CONSISTENT is not
    # used here to avoid also scoring consistency_agrees) lands the score
    # strictly inside the reject/approve band while clearing the floor.
    policy = _policy(signal_weights={"damage_detected": 0.15})
    rec, confidence, reasons = decide(
        policy,
        fraud_signals=[SIG_DAMAGE_DETECTED],
        stage_failures=[],
        precheck_failures=[],
        consistency=CONSISTENT,
    )
    score = 0.5 + 0.15 + policy.signal_weights.get("consistency_agrees", 0.0)
    assert policy.reject_score < score < policy.approve_score
    assert confidence >= policy.confidence_floor
    assert rec == "review"
    assert any("inconclusive" in r for r in reasons)


# -- no path auto-finalizes on a lone signal ---------------------------------


def test_lone_damage_signal_without_consistency_never_auto_finalizes():
    """damage_detected alone, with no consistency check run, must never
    reach approve/reject — missing evidence always wins first."""
    policy = _policy()
    rec, _, _ = decide(
        policy,
        fraud_signals=[SIG_DAMAGE_DETECTED],
        stage_failures=[],
        precheck_failures=[],
        consistency=UNDECIDED,
    )
    assert rec == "review"


def test_lone_hard_signal_never_auto_rejects():
    """A hard signal alone must never produce reject — it forces review,
    per ARCHITECTURE §4.5's 'never auto-reject on a signal'."""
    policy = _policy()
    rec, _, _ = decide(
        policy,
        fraud_signals=["duplicate_phash_hit"],
        stage_failures=[],
        precheck_failures=[],
        consistency=INCONSISTENT,  # would otherwise reject
    )
    assert rec == "review"


# -- precedent as a soft signal only ------------------------------------------


def test_precedent_alone_below_similarity_bar_is_inert():
    policy = _policy()
    weak_precedent = [PrecedentHit("old-1", similarity=0.1, final_decision="approved", rationale="")]
    score_with, _ = score_signals(policy, [], CONSISTENT, weak_precedent)
    score_without, _ = score_signals(policy, [], CONSISTENT, [])
    assert score_with == score_without


def test_precedent_support_nudges_score_up_but_cannot_alone_reach_approve():
    policy = _policy()
    strong_precedent = [
        PrecedentHit("old-1", similarity=0.9, final_decision="approved", rationale="")
    ]
    score, reasons = score_signals(policy, [], UNDECIDED, strong_precedent)
    assert score > 0.5
    assert any("precedent_support" in r for r in reasons)
    # Still gated: undecided consistency forces review regardless of score.
    rec, _, _ = decide(policy, [], [], [], UNDECIDED, strong_precedent)
    assert rec == "review"


def test_precedent_conflict_pulls_score_down():
    policy = _policy()
    conflicting = [PrecedentHit("old-1", similarity=0.9, final_decision="rejected", rationale="")]
    score_with, _ = score_signals(policy, [], CONSISTENT, conflicting)
    score_without, _ = score_signals(policy, [], CONSISTENT, [])
    assert score_with < score_without


# -- RoutingPolicy round-trip / defaults -------------------------------------


def test_policy_json_roundtrip_preserves_hard_signals(tmp_path):
    policy = RoutingPolicy()
    path = tmp_path / "policy.json"
    policy.to_json(path)
    loaded = RoutingPolicy.from_json(path)
    assert loaded == policy
    assert loaded.hard_signals  # never silently empties out


def test_policy_from_dict_ignores_unknown_fields():
    policy = RoutingPolicy.from_dict({"version": "v2", "made_up_field": 123})
    assert policy.version == "v2"
    assert not hasattr(policy, "made_up_field")
