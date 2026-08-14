"""Command-line entry point for org-assistant."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .actionlog import ActionLog, read_records, summarize_manual
from .actions import IgnoreList
from .config import CWD_CONFIG_DIRNAME, Config, os_default_config_dir
from .decision import load_tree
from .suggesters import load_suggesters


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Interactively organize an inbox directory.")
    parser.add_argument("root", type=Path, nargs="?", default=None,
                        help="Root directory to process (the inbox).")
    parser.add_argument("--config-folder", "-c", type=Path, default=None,
                        help="Config folder to use. Defaults to "
                             f"./{CWD_CONFIG_DIRNAME} if present, otherwise this OS's "
                             f"default config location ({os_default_config_dir()}). "
                             "Duplicate cfgs/example to make your own.")
    parser.add_argument("--list-suggesters", "-ls", action="store_true",
                        help="List loaded suggester scripts and exit.")
    parser.add_argument("--summary", "-s", action="store_true",
                        help="Print a summary of manual actions (from the logs) and exit.")
    parser.add_argument("--ignore-certain", action="store_true",
                        help="Ignore the CERTAIN short-circuit - run every suggester "
                             "even after one is certain (default: stop at the first).")
    args = parser.parse_args(argv)

    config = Config.load(args.config_folder)
    if config.used_os_default:
        print(f"No --config-folder given and no ./{CWD_CONFIG_DIRNAME} here - "
              f"using the OS default config folder: {config.source}", file=sys.stderr)

    if args.summary:
        print(f"config folder: {config.source}")
        print(summarize_manual(read_records(config.logs_dir / "manual.jsonl")))
        n = len(read_records(config.logs_dir / "suggester.jsonl"))
        print(f"\nSuggester actions logged: {n}  (see {config.logs_dir / 'suggester.jsonl'})")
        return 0

    suggesters, load_errors = load_suggesters(config.suggesters_dir)

    if args.list_suggesters:
        print(f"config folder: {config.source}")
        print(f"suggesters dir: {config.suggesters_dir}")
        for s in suggesters:
            print(f"  {s.name}  (handles: {', '.join(sorted(s.handles))})")
        for e in load_errors:
            print(f"  [error] {e}")
        return 0

    if args.root is None:
        parser.error("the following argument is required: root")
    root = args.root.expanduser().resolve()
    if not root.is_dir():
        parser.error(f"root is not a directory: {root}")

    from . import ui  # imported here so non-UI commands need no curses

    tree, tree_errors = load_tree(config.decision_tree)
    ignore = IgnoreList(config.ignore_file)
    log = ActionLog(config.logs_dir)
    return ui.run(root, suggesters, tree, config, ignore, log, load_errors + tree_errors,
                  run_all=args.ignore_certain)


if __name__ == "__main__":
    sys.exit(main())
