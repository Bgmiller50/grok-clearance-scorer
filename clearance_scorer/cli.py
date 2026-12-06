from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .config import load_config
from .grok import build_assistant
from .models import ScanItem, ScoreResult
from .pipeline import score_item


def load_items(path: Path) -> tuple[list[ScanItem], date | None]:
    """Accepts a JSON list of {listing, comps} items, or {"as_of": ..., "items": [...]}."""
    data = json.loads(path.read_text())
    if isinstance(data, list):
        return [ScanItem.model_validate(i) for i in data], None
    as_of = date.fromisoformat(data["as_of"]) if data.get("as_of") else None
    return [ScanItem.model_validate(i) for i in data["items"]], as_of


def format_table(results: list[ScoreResult]) -> str:
    header = f"{'VERDICT':<7}  {'BUY $':>7}  {'SELL $':>7}  {'NET $':>7}  {'MARGIN':>6}  "
    header += f"{'CHANNEL':<7}  {'COMPS':>5}  TITLE"
    lines = [header, "-" * len(header)]
    for r in results:
        b = r.best
        sell, net, margin = (
            (f"{b.sell_price:.2f}", f"{b.net:.2f}", f"{b.margin:.1%}")
            if b and b.comps_used
            else ("-", "-", "-")
        )
        channel = b.channel if b else "-"
        comps = f"{r.comps_matched}/{r.comps_matched + r.comps_rejected}"
        lines.append(
            f"{r.verdict.value:<7}  {r.listing.price:>7.2f}  {sell:>7}  {net:>7}  {margin:>6}  "
            f"{channel:<7}  {comps:>5}  {r.listing.title[:48]}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="clearance_scorer",
        description="Score clearance deals against resale comps. Research only; never buys.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    score = sub.add_parser("score", help="score a JSON file of listings + comps")
    score.add_argument("path", type=Path)
    score.add_argument("--out", type=Path, default=Path("results.json"))
    score.add_argument("--config", type=Path, help="JSON file overriding scoring thresholds")
    score.add_argument("--as-of", type=date.fromisoformat, help="scoring date (YYYY-MM-DD)")
    args = parser.parse_args(argv)

    config = load_config(args.config)
    items, file_as_of = load_items(args.path)
    as_of = args.as_of or file_as_of or date.today()
    assistant = build_assistant(config.match_threshold)

    results = [score_item(item, assistant, config, as_of) for item in items]
    print(f"Mode: {assistant.mode}")
    print(f"As of: {as_of.isoformat()}  |  research only, never auto-buys\n")
    print(format_table(results))
    print()
    for r in results:
        print(f"- {r.listing.title}\n  {r.rationale}")
    payload = {
        "as_of": as_of.isoformat(),
        "mode": assistant.mode,
        "results": [r.model_dump(mode="json") for r in results],
    }
    args.out.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"\nWrote {len(results)} results to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
