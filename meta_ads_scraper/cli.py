from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .config import ScraperConfig
from .exceptions import ScraperError
from .exporters import exporter_for
from .scraper import MetaAdsScraper
from .search import SearchMode


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="meta-ads-scraper",
        description="Scrape ads from the Meta Ads Library by keyword, page URL, or page slug.",
    )
    p.add_argument("query", help="Keyword, Facebook page URL, or page slug.")
    p.add_argument(
        "--mode",
        choices=[m.value for m in SearchMode],
        default=SearchMode.KEYWORD.value,
        help="Interpret the query as a keyword, page URL, or page slug. Default: keyword.",
    )
    p.add_argument("--limit", type=int, default=50, help="Max ads to collect. Default: 50.")
    p.add_argument("--country", default="ALL", help="ISO country filter. Default: ALL.")
    p.add_argument(
        "--ad-type",
        default="all",
        help="Ad category filter (e.g. 'all', 'political_and_issue_ads'). Default: all.",
    )
    p.add_argument(
        "--format",
        choices=["csv", "json"],
        default="json",
        help="Output format. Default: json.",
    )
    p.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output file path. Defaults to ./output/<mode>-<query>.<format>.",
    )
    p.add_argument(
        "--headful",
        action="store_true",
        help="Run the browser with a visible window (useful for the Loom walkthrough).",
    )
    p.add_argument(
        "-v", "--verbose", action="count", default=0,
        help="Increase logging verbosity (-v for INFO, -vv for DEBUG).",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _configure_logging(args.verbose)

    mode = SearchMode(args.mode)
    out_path = args.output or _default_output_path(args.query, mode, args.format)
    config = _config_from_args(args)

    try:
        with MetaAdsScraper(config=config) as scraper:
            ads = scraper.search(
                args.query,
                mode=mode,
                limit=args.limit,
                country=args.country,
                ad_type=args.ad_type,
            )
    except ScraperError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    exporter = exporter_for(args.format)
    count = exporter.export(ads, out_path)
    print(f"Wrote {count} ad(s) to {out_path}")
    return 0


def _configure_logging(verbosity: int) -> None:
    level = logging.WARNING
    if verbosity == 1:
        level = logging.INFO
    elif verbosity >= 2:
        level = logging.DEBUG
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _config_from_args(args: argparse.Namespace) -> ScraperConfig:
    base = ScraperConfig.from_env()
    if args.headful:
        base = ScraperConfig(
            headful=True,
            nav_timeout_ms=base.nav_timeout_ms,
            scroll_pause_ms=base.scroll_pause_ms,
            max_retries=base.max_retries,
            user_agent=base.user_agent,
        )
    return base


def _default_output_path(query: str, mode: SearchMode, fmt: str) -> Path:
    safe = "".join(c if c.isalnum() else "_" for c in query)[:50] or "results"
    return Path("output") / f"{mode.value}-{safe}.{fmt}"


if __name__ == "__main__":
    raise SystemExit(main())
