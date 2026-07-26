#!/usr/bin/env python3
"""Command-line entry point for org-assistant."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from orgassistant.actions import IgnoreList
from orgassistant.config import DEFAULT_CONFIG_PATH, Config
from orgassistant.decision import load_tree
from orgassistant.suggesters import load_suggesters


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Interactively organize an inbox directory.")
    parser.add_argument("root", type=Path, help="Root directory to process (the inbox).")
    parser.add_argument("--config", type=Path, default=None,
                        help=f"Config file (default: {DEFAULT_CONFIG_PATH}).")
    parser.add_argument("--list-suggesters", action="store_true",
                        help="List loaded suggester scripts and exit.")
    parser.add_argument("--all-suggesters", action="store_true",
                        help="Run every suggester even after one is CERTAIN "
                             "(default: stop at the first certain suggestion).")
    args = parser.parse_args(argv)

    root = args.root.expanduser().resolve()
    if not root.is_dir():
        parser.error(f"root is not a directory: {root}")

    config = Config.load(args.config)
    suggesters, load_errors = load_suggesters(config.suggesters_dir)

    if args.list_suggesters:
        print(f"suggesters dir: {config.suggesters_dir}")
        for s in suggesters:
            print(f"  {s.name}  (handles: {', '.join(sorted(s.handles))})")
        for e in load_errors:
            print(f"  [error] {e}")
        return 0

    from orgassistant import ui  # imported here so non-UI commands need no curses

    tree, tree_errors = load_tree(config.decision_tree)
    ignore = IgnoreList(config.ignore_file)
    return ui.run(root, suggesters, tree, config, ignore, load_errors + tree_errors,
                  run_all=args.all_suggesters)


if __name__ == "__main__":
    sys.exit(main())
