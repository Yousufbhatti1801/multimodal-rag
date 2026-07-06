"""Precedent-retrieval evaluation (ARCHITECTURE §4.9): recall@k of
same-severity-band precedents on held-out synthetic claims, plus an ablation
hook for the Phase 8 end-to-end eval (pipeline with vs. without precedent
context). Requires the ``duplicate`` extra (reused embedding infra).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..precedent import PrecedentStore


def evaluate_recall_at_k(
    store: PrecedentStore,
    held_out: list[tuple[str, str, str]],  # (claim_id, form_text, expected_band)
    k: int = 3,
) -> dict[str, Any]:
    """For each held-out (claim_id, form_text, expected_band) triple, retrieve
    k precedents and check whether at least one shares ``expected_band``
    (proxied here via ``final_decision`` matching, since the synthetic seed
    rule keys decision off severity). Reports recall@k and per-query detail."""
    hits_at_k = 0
    detail = []
    for claim_id, form_text, expected in held_out:
        precedents = store.search(claim_id=claim_id, form_text=form_text, image_paths=[], k=k)
        matched = any(p.final_decision == expected for p in precedents)
        hits_at_k += int(matched)
        detail.append(
            {
                "claim_id": claim_id,
                "expected": expected,
                "retrieved": [p.final_decision for p in precedents],
                "matched": matched,
            }
        )

    recall = hits_at_k / len(held_out) if held_out else 0.0
    return {"k": k, "recall_at_k": recall, "num_queries": len(held_out), "detail": detail}


def write_report(report: dict[str, Any], out_path: Path | str) -> None:
    with Path(out_path).open("w") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
