#!/usr/bin/env python3
"""Cold-start the precedent store with SYNTHETIC adjudicated claims built
from ``severity_folder`` via a simple severity-band rule (ARCHITECTURE §4.9 —
no real adjuster history exists yet). This is a demo/eval fixture, not real
data — real precedents only enter via ``insurance-claim precedent record``.

Usage:
    python scripts/seed_precedent_store.py [--limit N]

Requires the ``duplicate`` extra (reused embedding infra):
    pip install -e ".[duplicate]"
"""
from __future__ import annotations

import argparse

from insurance_pipeline.claim.precedent import seed_synthetic_precedents


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", default=None)
    parser.add_argument("--db-path", default="stores/precedents.sqlite")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    count = seed_synthetic_precedents(args.db_path, args.data_root, limit=args.limit)
    print(f"seeded {count} SYNTHETIC precedents into {args.db_path} (not real adjuster history)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
