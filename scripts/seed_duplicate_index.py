#!/usr/bin/env python3
"""Seed the duplicate-detection index with the three raw datasets as a
known-source pool (ARCHITECTURE §4.4): a claim photo lifted from a public
dataset is itself a strong reuse signal. Seeded rows use ``claim_id=None``.

Usage:
    python scripts/seed_duplicate_index.py [--limit N]

Requires the ``duplicate`` extra:
    pip install -e ".[duplicate]"
"""
from __future__ import annotations

import argparse

from insurance_pipeline.claim.duplicate import DuplicateIndex
from insurance_pipeline.ingestion.config import load_all, resolve_data_root


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", default=None)
    parser.add_argument("--db-path", default="stores/duplicates.sqlite")
    parser.add_argument("--limit", type=int, default=None, help="Cap the number of images seeded.")
    args = parser.parse_args()

    data_root = resolve_data_root(args.data_root)
    index = DuplicateIndex(args.db_path)

    count = 0
    for sample in load_all(data_root):
        index.add(claim_id=None, image_path=sample.image_path)
        count += 1
        if count % 200 == 0:
            print(f"seeded {count}...")
        if args.limit is not None and count >= args.limit:
            break

    index.close()
    print(f"seeded {count} known-source images into {args.db_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
