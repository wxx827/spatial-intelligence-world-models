from __future__ import annotations

import argparse
import json
from typing import Sequence

from .config import load_settings
from .pipeline import Pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="world-paper-miner",
        description="Discover and legally download open-access world-model papers.",
    )
    parser.add_argument(
        "--config", default="config/world_models.yaml", help="YAML configuration path"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    discover = sub.add_parser("discover")
    discover.add_argument("--per-query", type=int, default=40)
    discover.add_argument("--no-expand", action="store_true")
    enrich = sub.add_parser("enrich")
    enrich.add_argument("--limit", type=int)
    sub.add_parser("rank")
    download = sub.add_parser("download")
    download.add_argument("--limit", type=int)
    download.add_argument(
        "--backfill",
        action="store_true",
        help="download ranked review papers until the PDF corpus reaches target_count",
    )
    sub.add_parser("verify")
    sub.add_parser("report")
    summarize = sub.add_parser("summarize")
    summarize.add_argument("--limit", type=int)
    summarize.add_argument("--llm", action="store_true")
    summarize.add_argument("--force", action="store_true")
    sub.add_parser("build-site")
    sub.add_parser("review-report")
    review_all = sub.add_parser("review-all")
    review_all.add_argument("--per-query", type=int, default=100)
    review_all.add_argument("--llm", action="store_true")
    all_parser = sub.add_parser("all")
    all_parser.add_argument("--per-query", type=int, default=40)
    all_parser.add_argument("--download-limit", type=int)
    smoke = sub.add_parser("smoke")
    smoke.add_argument("--download-limit", type=int, default=25)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    pipeline = Pipeline(load_settings(args.config))
    if args.command == "discover":
        result = pipeline.discover(args.per_query, expand=not args.no_expand)
    elif args.command == "enrich":
        result = {"enriched_pdf_urls": pipeline.enrich(args.limit)}
    elif args.command == "rank":
        result = pipeline.rank()
    elif args.command == "download":
        result = pipeline.download(args.limit, backfill=args.backfill)
    elif args.command == "verify":
        result = pipeline.verify()
    elif args.command == "report":
        result = {"report": str(pipeline.report())}
    elif args.command == "summarize":
        result = pipeline.summarize(args.limit, use_llm=args.llm, force=args.force)
    elif args.command == "build-site":
        result = {"site": str(pipeline.build_site())}
    elif args.command == "review-report":
        result = {"review_report": str(pipeline.review_report())}
    elif args.command == "review-all":
        result = pipeline.run_review_update(
            limit_per_query=args.per_query, use_llm=args.llm
        )
    elif args.command == "smoke":
        result = pipeline.run_all(
            limit_per_query=2, download_limit=args.download_limit
        )
    else:
        result = pipeline.run_all(
            limit_per_query=args.per_query, download_limit=args.download_limit
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
