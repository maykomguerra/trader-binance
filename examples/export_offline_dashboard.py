"""TB-004 local JSON export. Never accesses network or exchange APIs.

From repository root:
    python examples/export_offline_dashboard.py --write
    python examples/export_offline_dashboard.py --check
"""

from argparse import ArgumentParser
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from trader_binance.offline_export import render_offline_payload  # noqa: E402

OUTPUT = ROOT / "frontend" / "src" / "generated" / "tb004-indicators.json"


def main() -> int:
    parser = ArgumentParser(description="Export or verify the local-only TB-004 fixture")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="Overwrite generated synthetic JSON")
    mode.add_argument("--check", action="store_true", help="Compare bytes without modifying files")
    args = parser.parse_args()
    expected = render_offline_payload()
    if args.write:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(expected, encoding="utf-8", newline="\n")
        print(f"Wrote deterministic synthetic fixture: {OUTPUT.relative_to(ROOT)}")
        return 0
    if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != expected:
        print("TB-004 fixture missing or stale: run python examples/export_offline_dashboard.py --write", file=sys.stderr)
        return 1
    print("TB-004 fixture verified: deterministic, local-only, matches Python calculations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
