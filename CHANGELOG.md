# Changelog

All notable changes to this project are documented here. Format loosely
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.9] - 2026-08-14

- Packaged as an installable CLI (`pyproject.toml`, `pipx install -e .` /
  `pip install -e .`), with the app itself moved into `org_assistant/cli.py`
  and `org_assistant/__main__.py` (so `python -m org_assistant` still works
  uninstalled). The package was renamed `orgassistant` → `org_assistant`.
- Config-folder resolution reworked: `--config-folder` / `-c`, else
  `./.org-assistant` in the current directory, else this OS's default config
  location (via `platformdirs`) - printed when it's the one used. `config.toml`
  can now override `suggesters_dir`, `decision_tree`, `ignore_file`, and
  `logs_dir` independently of the config folder's own location.
- `-sm` renamed to `-s`; `-ic` shorthand for `--ignore-certain` removed.
- Added a `LICENSE` (MIT), this changelog, a GitHub Actions test workflow, and
  a project icon.
- Substantially expanded the test suite (actions, suggesters, fileinfo,
  decision, actionlog, and cli modules all near 100% coverage).

## [0.8] - 2026-07-29

- Log every move and deletion as JSON Lines under the config folder's `logs/`,
  split into `manual.jsonl` and `suggester.jsonl` by who decided.
- `--summary` / `-sm`: print manual actions grouped by destination folder, to
  surface recurring patterns worth turning into new suggester scripts.

## [0.7] - 2026-07-29

- Config folders became fully self-contained: `config.toml`, `suggesters/`,
  `decision_tree.toml`, `ignored.json`, and `logs/` all live together under one
  directory, selected with `--config-folder` / `-cf`.
- CLI and layout cleanup.

## [0.6] - 2026-07-29

- `Backspace` ascends back out of a descended folder.
- `Del` sends an entry to the OS recycle bin (via the optional `Send2Trash`
  dependency), with confirmation.
- Configurable colors via `config.toml`'s `[colors]` table.
- Added the `unittest` test suite.

## [0.5] - 2026-07-26

- "Descend into folder": organize a directory's contents item-by-item instead
  of moving the whole folder as one unit.

## [0.4] - 2026-07-26

- Suggesters can read `Config` (declare a second parameter) to build
  destinations relative to `base_dir`.
- Suggestion confidence levels (`low`/`medium`/`high`/`certain`); `certain`
  short-circuits the remaining suggesters unless `--ignore-certain` is passed.
- Suggesters can propose deletions (`{"delete": True}`), not just moves.

## [0.3] - 2026-07-24

- Configurable decision tree ("Help me decide"), driven by
  `decision_tree.toml`.

## [0.2] - 2026-07-24

- Reworked the decision-screen UI.

## [0.1] - 2026-07-24

- Initial version: curses TUI that walks an inbox directory, offers
  suggestions from pluggable suggester scripts, and a manual folder browser.
