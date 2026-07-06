"""Command-line interface: ``insurance-claim {assess,demo}``.

Presentation lives here; the pipeline lives in :mod:`orchestrator` (mirroring
how ``ingestion.cli`` delegates to ``stats``/``manifest``). Later phases add
``eval``, ``index``, ``precedent``, ``policy``, and ``audit`` subcommands.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .audit import AuditLog, read_audit
from .config import STAGES, build_precedent_stage, build_stages, precedent_available
from .constants import STAGE_PRECEDENT
from .duplicate import DuplicateIndex
from .orchestrator import assess
from .policy import RoutingPolicy
from .precedent import PrecedentStore
from .schema import Claim, ClaimForm, ClaimPhoto

DEFAULT_AUDIT_LOG = "audit_log.jsonl"
DEFAULT_DUPLICATE_DB = "stores/duplicates.sqlite"
DEFAULT_PRECEDENT_DB = "stores/precedents.sqlite"
# Not a STAGES registry entry (PrecedentStage exposes search(), not run() —
# see config.build_precedent_stage), but selectable via --stages like one.
_VALID_STAGE_NAMES = set(STAGES) | {STAGE_PRECEDENT}


def _load_policy(path: Optional[str]) -> RoutingPolicy:
    if path is not None:
        return RoutingPolicy.from_json(path)
    default = Path("policies") / "v0-placeholder.json"
    if default.is_file():
        return RoutingPolicy.from_json(default)
    return RoutingPolicy()


def _run_assessment(claim: Claim, args: argparse.Namespace) -> None:
    policy = _load_policy(args.policy)
    requested_stages = args.stages
    want_precedent = requested_stages is None or STAGE_PRECEDENT in requested_stages
    registry_stages = (
        [s for s in requested_stages if s != STAGE_PRECEDENT]
        if requested_stages is not None
        else None
    )
    per_image, per_claim = build_stages(
        registry_stages, claim_id=claim.claim_id, incident_date=claim.form.incident_date
    )
    audit = AuditLog(args.audit_log)
    precedent_stage = (
        build_precedent_stage(k=policy.precedent_k, min_similarity=policy.precedent_min_similarity)
        if precedent_available() and want_precedent
        else None
    )
    result = assess(claim, per_image, per_claim, policy, audit, precedent_stage=precedent_stage)
    payload = json.dumps(result.to_dict(), indent=2)
    if args.out:
        Path(args.out).write_text(payload + "\n")
        print(f"Wrote assessment to {args.out} (audit_id={result.audit_id})")
    else:
        print(payload)


def _cmd_assess(args: argparse.Namespace) -> None:
    with open(args.claim) as f:
        claim = Claim.from_dict(json.load(f))
    _run_assessment(claim, args)


def _cmd_demo(args: argparse.Namespace) -> None:
    """Build a synthetic Claim from image paths so the pipeline is runnable
    before any real claim intake exists (the vehide test pool is the intended
    demo input)."""
    claim = Claim(
        claim_id="demo-claim",
        photos=[ClaimPhoto(image_path=str(Path(p).resolve())) for p in args.image],
        form=ClaimForm(
            policy_number="DEMO-0000",
            incident_date=datetime.now(timezone.utc).date().isoformat(),
            location="demo location",
            description=args.description,
        ),
        received_at=datetime.now(timezone.utc).isoformat(),
    )
    _run_assessment(claim, args)


def _cmd_index_add(args: argparse.Namespace) -> None:
    index = DuplicateIndex(args.db_path)
    index.add(claim_id=args.claim_id, image_path=str(Path(args.image).resolve()))
    index.close()
    print(f"added {args.image} (claim_id={args.claim_id!r}) to {args.db_path}")


def _cmd_index_stats(args: argparse.Namespace) -> None:
    index = DuplicateIndex(args.db_path)
    print(json.dumps(index.stats(), indent=2))
    index.close()


def _cmd_index_seed(args: argparse.Namespace) -> None:
    from insurance_pipeline.ingestion.config import load_all, resolve_data_root

    index = DuplicateIndex(args.db_path)
    data_root = resolve_data_root(args.data_root)
    count = 0
    for sample in load_all(data_root):
        index.add(claim_id=None, image_path=sample.image_path)
        count += 1
        if args.limit is not None and count >= args.limit:
            break
    index.close()
    print(f"seeded {count} known-source images into {args.db_path}")


def _cmd_precedent_record(args: argparse.Namespace) -> None:
    """Write an adjuster's final decision into the precedent store — the only
    place a human decision re-enters the system (ARCHITECTURE §4.9)."""
    store = PrecedentStore(args.db_path)
    with open(args.claim) as f:
        claim = Claim.from_dict(json.load(f))
    store.record(
        claim_id=claim.claim_id,
        form_text=claim.form.description,
        damage_types=args.damage_type or [],
        severity_band=args.severity_band,
        final_decision=args.decision,
        image_paths=[p.image_path for p in claim.photos],
        decided_at=datetime.now(timezone.utc).isoformat(),
    )
    store.close()
    print(f"recorded precedent for claim {claim.claim_id!r}: decision={args.decision!r}")


def _cmd_precedent_search(args: argparse.Namespace) -> None:
    store = PrecedentStore(args.db_path)
    with open(args.claim) as f:
        claim = Claim.from_dict(json.load(f))
    hits = store.search(
        claim_id=claim.claim_id,
        form_text=claim.form.description,
        image_paths=[p.image_path for p in claim.photos],
        k=args.k,
    )
    store.close()
    print(json.dumps([h.__dict__ for h in hits], indent=2))


def _cmd_precedent_stats(args: argparse.Namespace) -> None:
    store = PrecedentStore(args.db_path)
    print(json.dumps(store.stats(), indent=2))
    store.close()


def _cmd_precedent_seed(args: argparse.Namespace) -> None:
    from .precedent import seed_synthetic_precedents

    count = seed_synthetic_precedents(args.db_path, args.data_root, limit=args.limit)
    print(f"seeded {count} synthetic precedents into {args.db_path}")


def _cmd_policy_show(args: argparse.Namespace) -> None:
    policy = _load_policy(args.policy)
    print(json.dumps(policy.to_dict(), indent=2))


def _cmd_policy_validate(args: argparse.Namespace) -> None:
    """Sanity-check a policy file's internal consistency — not a business
    sign-off (ARCHITECTURE §9.8), just catching self-contradictory
    thresholds before they ship."""
    policy = RoutingPolicy.from_json(args.policy)
    problems = []
    if policy.reject_score >= policy.approve_score:
        problems.append(
            f"reject_score ({policy.reject_score}) must be < approve_score "
            f"({policy.approve_score})"
        )
    # The inconclusive review band (between reject_score and approve_score,
    # measured as distance from the neutral midpoint 0.5) must be reachable,
    # or every score either misses the floor or already clears a cutoff.
    max_reachable_confidence_in_band = (
        min(0.5 - policy.reject_score, policy.approve_score - 0.5) * 2
    )
    if policy.confidence_floor >= max_reachable_confidence_in_band:
        problems.append(
            f"confidence_floor ({policy.confidence_floor}) leaves no reachable "
            "inconclusive-review band between reject_score and approve_score"
        )
    if not policy.hard_signals:
        problems.append("hard_signals is empty — tamper/duplicate hits would not force review")

    if problems:
        for p in problems:
            print(f"INVALID: {p}")
        raise SystemExit(1)
    print(f"OK: {args.policy} (version={policy.version!r})")


def _cmd_audit_tail(args: argparse.Namespace) -> None:
    records = list(read_audit(args.audit_log))
    for record in records[-args.n :]:
        print(json.dumps(record, indent=2))


def _cmd_audit_show(args: argparse.Namespace) -> None:
    for record in read_audit(args.audit_log):
        if record["audit_id"] == args.audit_id:
            print(json.dumps(record, indent=2))
            return
    print(f"audit_id {args.audit_id!r} not found in {args.audit_log}")
    raise SystemExit(1)


def _cmd_eval_end_to_end(args: argparse.Namespace) -> None:
    from .eval.end_to_end import build_synthetic_labeled_claims, evaluate_with_ablation, write_report

    policy = _load_policy(args.policy)
    audit = AuditLog(args.audit_log)
    labeled_claims = build_synthetic_labeled_claims(args.data_root, limit=args.limit)
    # main() already normalizes --stages "a,b" into a list when present.
    stage_keys = args.stages

    report = evaluate_with_ablation(labeled_claims, policy, audit, stage_keys)
    print(json.dumps(report, indent=2))
    if args.out:
        write_report(report, args.out)
        print(f"Wrote report to {args.out}")


def _add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--policy", default=None, help="Path to a RoutingPolicy JSON file.")
    p.add_argument(
        "--audit-log",
        default=DEFAULT_AUDIT_LOG,
        help=f"Append-only audit JSONL (default: {DEFAULT_AUDIT_LOG}).",
    )
    p.add_argument("--out", default=None, help="Write the assessment JSON here.")
    p.add_argument(
        "--stages",
        default=None,
        help="Comma-separated subset of stages (default: all available). "
        f"Choices: {', '.join(_VALID_STAGE_NAMES)}",
    )


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="insurance-claim",
        description="Claim verification for Multimodal Insurance Claim Verification.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("assess", help="Assess one claim bundle (JSON file)")
    a.add_argument("--claim", required=True, help="Path to a Claim JSON file.")
    _add_common(a)
    a.set_defaults(func=_cmd_assess)

    d = sub.add_parser("demo", help="Assess a synthetic claim built from images")
    d.add_argument("--image", action="append", required=True, help="Repeatable image path.")
    d.add_argument(
        "--description",
        default="Exterior damage to the vehicle (demo claim).",
        help="Claimant description for the synthetic form.",
    )
    _add_common(d)
    d.set_defaults(func=_cmd_demo)

    idx = sub.add_parser("index", help="Manage the duplicate-detection index")
    idx_sub = idx.add_subparsers(dest="index_cmd", required=True)

    idx_add = idx_sub.add_parser("add", help="Add one image to the index")
    idx_add.add_argument("--image", required=True, help="Path to the image.")
    idx_add.add_argument(
        "--claim-id", default=None, help="Claim id (omit for a known-source seed row)."
    )
    idx_add.add_argument("--db-path", default=DEFAULT_DUPLICATE_DB)
    idx_add.set_defaults(func=_cmd_index_add)

    idx_stats = idx_sub.add_parser("stats", help="Show index counts")
    idx_stats.add_argument("--db-path", default=DEFAULT_DUPLICATE_DB)
    idx_stats.set_defaults(func=_cmd_index_stats)

    idx_seed = idx_sub.add_parser(
        "seed", help="Seed the index from the raw datasets as known-source photos"
    )
    idx_seed.add_argument("--data-root", default=None)
    idx_seed.add_argument("--db-path", default=DEFAULT_DUPLICATE_DB)
    idx_seed.add_argument("--limit", type=int, default=None)
    idx_seed.set_defaults(func=_cmd_index_seed)

    prec = sub.add_parser("precedent", help="Manage the precedent-retrieval store")
    prec_sub = prec.add_subparsers(dest="precedent_cmd", required=True)

    prec_record = prec_sub.add_parser(
        "record", help="Record an adjuster's final decision for a claim"
    )
    prec_record.add_argument("--claim", required=True, help="Path to a Claim JSON file.")
    prec_record.add_argument("--decision", required=True, help="e.g. approved, rejected, review.")
    prec_record.add_argument(
        "--damage-type", action="append", default=None, help="Repeatable damage-type label."
    )
    prec_record.add_argument("--severity-band", default=None, choices=["minor", "moderate", "severe"])
    prec_record.add_argument("--db-path", default=DEFAULT_PRECEDENT_DB)
    prec_record.set_defaults(func=_cmd_precedent_record)

    prec_search = prec_sub.add_parser("search", help="Search precedents for a claim")
    prec_search.add_argument("--claim", required=True, help="Path to a Claim JSON file.")
    prec_search.add_argument("--k", type=int, default=3)
    prec_search.add_argument("--db-path", default=DEFAULT_PRECEDENT_DB)
    prec_search.set_defaults(func=_cmd_precedent_search)

    prec_stats = prec_sub.add_parser("stats", help="Show precedent-store counts")
    prec_stats.add_argument("--db-path", default=DEFAULT_PRECEDENT_DB)
    prec_stats.set_defaults(func=_cmd_precedent_stats)

    prec_seed = prec_sub.add_parser(
        "seed", help="Seed the store with synthetic adjudicated claims (cold start)"
    )
    prec_seed.add_argument("--data-root", default=None)
    prec_seed.add_argument("--db-path", default=DEFAULT_PRECEDENT_DB)
    prec_seed.add_argument("--limit", type=int, default=None)
    prec_seed.set_defaults(func=_cmd_precedent_seed)

    pol = sub.add_parser("policy", help="Inspect/validate a RoutingPolicy file")
    pol_sub = pol.add_subparsers(dest="policy_cmd", required=True)

    pol_show = pol_sub.add_parser("show", help="Print the resolved policy as JSON")
    pol_show.add_argument("--policy", default=None, help="Path to a RoutingPolicy JSON file.")
    pol_show.set_defaults(func=_cmd_policy_show)

    pol_validate = pol_sub.add_parser(
        "validate", help="Check a policy file for self-contradictory thresholds"
    )
    pol_validate.add_argument("--policy", required=True, help="Path to a RoutingPolicy JSON file.")
    pol_validate.set_defaults(func=_cmd_policy_validate)

    aud = sub.add_parser("audit", help="Inspect the append-only audit log")
    aud_sub = aud.add_subparsers(dest="audit_cmd", required=True)

    aud_tail = aud_sub.add_parser("tail", help="Print the last N audit records")
    aud_tail.add_argument("--audit-log", default=DEFAULT_AUDIT_LOG)
    aud_tail.add_argument("-n", type=int, default=5)
    aud_tail.set_defaults(func=_cmd_audit_tail)

    aud_show = aud_sub.add_parser("show", help="Print one audit record by id")
    aud_show.add_argument("--audit-log", default=DEFAULT_AUDIT_LOG)
    aud_show.add_argument("--audit-id", required=True)
    aud_show.set_defaults(func=_cmd_audit_show)

    ev = sub.add_parser("eval", help="Evaluation harnesses")
    ev_sub = ev.add_subparsers(dest="eval_cmd", required=True)

    ev_e2e = ev_sub.add_parser(
        "end-to-end", help="Precision/recall + triage rate + precedent ablation"
    )
    ev_e2e.add_argument("--data-root", default=None)
    ev_e2e.add_argument("--policy", default=None)
    ev_e2e.add_argument("--audit-log", default="eval_audit_log.jsonl")
    ev_e2e.add_argument("--stages", default=None)
    ev_e2e.add_argument("--limit", type=int, default=None)
    ev_e2e.add_argument("--out", default=None)
    ev_e2e.set_defaults(func=_cmd_eval_end_to_end)

    return p


def main(argv: Optional[list[str]] = None) -> int:
    p = build_parser()
    args = p.parse_args(argv)

    if getattr(args, "stages", None):
        args.stages = [s.strip() for s in args.stages.split(",") if s.strip()]
        bad = [s for s in args.stages if s not in _VALID_STAGE_NAMES]
        if bad:
            p.error(
                f"unknown stage(s): {', '.join(bad)} "
                f"(choose from {', '.join(_VALID_STAGE_NAMES)})"
            )

    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
