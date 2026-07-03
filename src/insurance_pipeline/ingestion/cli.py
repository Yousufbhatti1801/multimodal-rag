"""Command-line interface: ``insurance-ingest {stats,manifest,peek}``.

Behavior mirrors the original prototype. Presentation lives here; aggregation and
I/O live in :mod:`stats` and :mod:`manifest`.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Optional

from .config import SOURCES, load_all, resolve_data_root
from .manifest import write_manifest
from .stats import collect_stats


def _cmd_stats(args: argparse.Namespace) -> None:
    st = collect_stats(args.data_root, args.sources)
    print(f"Total unified samples: {st.total_samples}")
    print(f"Total detections:      {st.total_detections}")
    print(f"Missing image files:   {st.missing_files}")
    print("\nPer source:")
    for k, v in sorted(st.per_source.items()):
        print(f"  {k:16} {v}")
    print("\nPer source/split:")
    for (src, sp), v in sorted(st.per_source_split.items()):
        print(f"  {src:16} {sp:6} {v}")
    if st.severities:
        print("\nSeverity labels:")
        for k, v in sorted(st.severities.items()):
            print(f"  {k:10} {v}")
    if st.damage_types:
        print("\nDamage types (box count):")
        for k, v in st.damage_types.most_common():
            print(f"  {k:14} {v}")
    if st.parts:
        print("\nParts (box count):")
        for k, v in st.parts.most_common():
            print(f"  {k:14} {v}")


def _cmd_manifest(args: argparse.Namespace) -> None:
    n = write_manifest(args.out, args.data_root, args.sources, read_sizes=args.read_sizes)
    print(f"Wrote {n} records to {args.out}")


def _cmd_peek(args: argparse.Namespace) -> None:
    n = 0
    for s in load_all(args.data_root, args.sources, read_sizes=args.read_sizes):
        print(json.dumps(s.to_dict(), indent=2))
        n += 1
        if n >= args.n:
            break


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="insurance-ingest",
        description="Unified data ingestion for Multimodal Insurance Claim Verification.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "--data-root",
        default=None,
        help="Path to the data/ directory (default: auto-resolved, "
        "override via $INSURANCE_DATA_ROOT).",
    )
    p.add_argument(
        "--sources",
        default=None,
        help="Comma-separated subset of sources (default: all). "
        f"Choices: {', '.join(SOURCES)}",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("stats", help="Print counts per dataset/split/label").set_defaults(
        func=_cmd_stats
    )

    m = sub.add_parser("manifest", help="Write unified JSONL manifest")
    m.add_argument("--out", default="unified_manifest.jsonl")
    m.add_argument(
        "--read-sizes",
        action="store_true",
        help="Read image dims for the ImageFolder source (needs Pillow).",
    )
    m.set_defaults(func=_cmd_manifest)

    pk = sub.add_parser("peek", help="Print first N unified records as JSON")
    pk.add_argument("--n", type=int, default=3)
    pk.add_argument("--read-sizes", action="store_true")
    pk.set_defaults(func=_cmd_peek)

    return p


def main(argv: Optional[list[str]] = None) -> int:
    p = build_parser()
    args = p.parse_args(argv)

    if args.data_root is not None:
        args.data_root = resolve_data_root(args.data_root)

    if args.sources:
        args.sources = [s.strip() for s in args.sources.split(",") if s.strip()]
        bad = [s for s in args.sources if s not in SOURCES]
        if bad:
            p.error(f"unknown source(s): {', '.join(bad)} (choose from {', '.join(SOURCES)})")

    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
