"""Append-only audit log (ARCHITECTURE §4.8).

One JSON object per line, opened in append mode, never truncated. A record is
written on **every** assessment run — including pre-check failures and stage
exceptions — so every automated recommendation is reconstructable after the
fact (SCOPE §3.4/§6). Mirrors the JSONL pattern of ``ingestion.manifest``.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def new_audit_id() -> str:
    return uuid.uuid4().hex


class AuditLog:
    """Appends immutable assessment records to a JSONL file."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    def append(
        self,
        audit_id: str,
        claim_id: str,
        policy_version: str,
        status: str,
        stage_outputs: dict[str, Any],
        assessment: dict[str, Any] | None = None,
        errors: list[str] | None = None,
    ) -> str:
        """Write one record; returns the ``audit_id`` for cross-linking."""
        record = {
            "audit_id": audit_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "claim_id": claim_id,
            "policy_version": policy_version,
            "status": status,
            "stage_outputs": stage_outputs,
            "assessment": assessment,
            "errors": errors or [],
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f:
            f.write(json.dumps(record) + "\n")
        return audit_id


def read_audit(path: Path | str) -> Iterator[dict[str, Any]]:
    """Stream audit records back from a JSONL audit log."""
    with Path(path).open() as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)
