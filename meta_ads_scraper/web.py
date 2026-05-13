"""Flask web UI for the Meta Ads Library scraper.

UX model: the server scrapes, writes the result to a per-process scratch
directory, and returns a one-time download token. The browser then triggers
its native download dialog — which honors the user's existing "save where?"
preference (auto-save to Downloads, or prompt for location). This matches
the standard cross-platform pattern; no typed paths, no native file picker.
"""
from __future__ import annotations

import argparse
import logging
import secrets
import tempfile
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request, send_file

from .config import ScraperConfig
from .exceptions import InvalidSearchInputError, ScraperError
from .exporters import exporter_for
from .scraper import MetaAdsScraper
from .search import SearchMode

log = logging.getLogger(__name__)

_SCRATCH_DIR = Path(tempfile.gettempdir()) / "meta_ads_scraper"
_DOWNLOAD_TOKENS: dict[str, Path] = {}


def create_app() -> Flask:
    app = Flask(__name__)
    _SCRATCH_DIR.mkdir(parents=True, exist_ok=True)

    @app.get("/")
    def index():
        return render_template("index.html", modes=[m.value for m in SearchMode])

    @app.post("/api/scrape")
    def scrape():
        data = request.get_json(silent=True) or {}
        try:
            params = _parse_request(data)
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

        try:
            ads = _run_scrape(params)
        except InvalidSearchInputError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        except ScraperError as exc:
            log.warning("Scraper error: %s", exc)
            return jsonify({"ok": False, "error": str(exc)}), 502
        except Exception as exc:  # noqa: BLE001 — surface to the UI
            log.exception("Unexpected scraper failure")
            return jsonify({"ok": False, "error": f"{type(exc).__name__}: {exc}"}), 500

        out_path = _SCRATCH_DIR / f"{secrets.token_hex(4)}-{params['filename']}"
        exporter = exporter_for(params["format"])
        count = exporter.export(ads, out_path)

        token = secrets.token_urlsafe(16)
        _DOWNLOAD_TOKENS[token] = out_path

        return jsonify({
            "ok": True,
            "count": count,
            "filename": params["filename"],
            "download_url": f"/api/download/{token}",
        })

    @app.get("/api/download/<token>")
    def download(token: str):
        path = _DOWNLOAD_TOKENS.get(token)
        if path is None or not path.is_file():
            abort(404, "expired or unknown download")
        return send_file(path, as_attachment=True, download_name=path.name.split("-", 1)[-1])

    return app


def _parse_request(data: dict) -> dict:
    query = (data.get("query") or "").strip()
    if not query:
        raise ValueError("Query is required.")

    mode_raw = data.get("mode") or "keyword"
    try:
        mode = SearchMode(mode_raw)
    except ValueError as exc:
        raise ValueError(f"Invalid mode: {mode_raw!r}") from exc

    try:
        limit = int(data.get("limit") or 50)
    except (TypeError, ValueError) as exc:
        raise ValueError("Limit must be an integer.") from exc
    if limit < 1 or limit > 1000:
        raise ValueError("Limit must be between 1 and 1000.")

    fmt = (data.get("format") or "json").lower()
    if fmt not in {"csv", "json"}:
        raise ValueError(f"Format must be 'csv' or 'json' (got {fmt!r}).")

    country = (data.get("country") or "ALL").strip() or "ALL"
    ad_type = (data.get("ad_type") or "all").strip() or "all"
    headful = bool(data.get("headful"))

    safe = "".join(c if c.isalnum() else "_" for c in query)[:50] or "results"
    filename = f"{mode.value}-{safe}.{fmt}"

    return {
        "query": query,
        "mode": mode,
        "limit": limit,
        "country": country,
        "ad_type": ad_type,
        "format": fmt,
        "filename": filename,
        "headful": headful,
    }


def _run_scrape(params: dict) -> list:
    base = ScraperConfig.from_env()
    config = ScraperConfig(
        headful=params["headful"] or base.headful,
        nav_timeout_ms=base.nav_timeout_ms,
        scroll_pause_ms=base.scroll_pause_ms,
        max_retries=base.max_retries,
        user_agent=base.user_agent,
    )
    with MetaAdsScraper(config=config) as scraper:
        return scraper.search(
            params["query"],
            mode=params["mode"],
            limit=params["limit"],
            country=params["country"],
            ad_type=params["ad_type"],
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="meta-ads-scraper-web",
        description="Run the Meta Ads Library scraper as a local web UI.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=5005, help="Bind port (default: 5005).")
    parser.add_argument("--debug", action="store_true", help="Enable Flask debug mode.")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    app = create_app()
    print(f"\n  Meta Ads Library Scraper — open http://{args.host}:{args.port} in your browser\n")
    app.run(host=args.host, port=args.port, debug=args.debug, threaded=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
