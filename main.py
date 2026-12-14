#!/usr/bin/env python3
"""Canonical portable and freezer entry point for Sbooqydoo."""
from __future__ import annotations

import sys

APP_NAME = "Sbooqydoo"
APP_VERSION = "0.1.5"


def main(argv: list[str] | None = None) -> int:
    """Handle dependency-free metadata queries, then enter the application."""
    args = list(sys.argv[1:] if argv is None else argv)
    if "--version" in args:
        print(f"{APP_NAME} {APP_VERSION}")
        return 0

    # Import the real application only after dependency-free CLI handling.
    # This keeps `python -S main.py --version` independent of PyQt6/requests
    # while leaving root main.py as the freezer's genuine analysis entry.
    from sbooqydoo.sbooqydoo import main as application_main

    return application_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
