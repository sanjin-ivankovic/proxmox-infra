"""Command-line flags shared by the bootstrap scripts.

Without a flag these scripts change the live system, so an unknown or misspelt
flag must stop the run.
"""

from __future__ import annotations

import argparse


def parse(doc: str | None, rotate: bool = False) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=doc, formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="print what would change")
    mode.add_argument("--doctor", action="store_true", help="exit 1 if live state differs")
    if rotate:
        parser.add_argument("--rotate-token", action="store_true", help="resend the ntfy token")
    return parser.parse_args()
