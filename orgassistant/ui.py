"""The curses interface."""

from __future__ import annotations

import curses
import locale
import os
from dataclasses import dataclass
from pathlib import Path

from . import __version__
from .actionlog import ActionLog
from .actions import IgnoreList, move_entry, send_to_trash, unique_destination
from .config import Config
from .decision import Choice, DecisionTree
from .fileinfo import describe
from .suggesters import Suggester, Suggestion, gather_suggestions

# Colour-pair ids, and the config role name each maps to.
TITLE, SEL, KEY, DIM, ERR, OK, ACCENT, BAR = range(1, 9)
_ROLE_IDS = {
    "title": TITLE, "selected": SEL, "key": KEY, "dim": DIM,
    "error": ERR, "ok": OK, "accent": ACCENT, "bar": BAR,
}

# Default palette (role -> "fg[ on bg]"). Override any of these from a [colors]
# table in the config file. "default" means the terminal's own fg/bg.
_DEFAULT_PALETTE = {
    "title": "cyan",
    "selected": "black on blue",
    "key": "yellow",
    "dim": "white",
    "error": "red",
    "ok": "green",
    "accent": "magenta",
    "bar": "black on cyan",
}

_COLOR_NAMES = {
    "default": -1,
    "black": curses.COLOR_BLACK, "red": curses.COLOR_RED, "green": curses.COLOR_GREEN,
    "yellow": curses.COLOR_YELLOW, "blue": curses.COLOR_BLUE, "magenta": curses.COLOR_MAGENTA,
    "cyan": curses.COLOR_CYAN, "white": curses.COLOR_WHITE,
}

# Actions returned by the per-entry screen. REFRESH is internal (re-read the
# entry after descending into a folder) and never returned to the caller.
QUIT, DONE, REFRESH, ASCEND = "quit", "done", "refresh", "ascend"


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #

def _parse_color(spec: str) -> tuple[int, int]:
    """Parse a "fg" or "fg on bg" spec into a (fg, bg) pair. Unknowns -> default."""
    parts = str(spec).lower().split(" on ")
    fg = _COLOR_NAMES.get(parts[0].strip(), curses.COLOR_WHITE)
    bg = _COLOR_NAMES.get(parts[1].strip(), -1) if len(parts) > 1 else -1
    return fg, bg


def _init_colors(overrides: dict | None = None) -> None:
    palette = dict(_DEFAULT_PALETTE)
    for role, spec in (overrides or {}).items():
        if role.lower() in _ROLE_IDS:
            palette[role.lower()] = spec
    try:
        curses.start_color()
        curses.use_default_colors()
        for role, pair_id in _ROLE_IDS.items():
            fg, bg = _parse_color(palette[role])
            curses.init_pair(pair_id, fg, bg)
    except curses.error:
        pass


def cp(pair: int) -> int:
    return curses.color_pair(pair)


def addstr(win, y: int, x: int, text: str, attr: int = 0) -> None:
    """addstr that clips to the window instead of raising."""
    h, w = win.getmaxyx()
    if not (0 <= y < h) or x >= w:
        return
    try:
        win.addstr(y, x, text[: w - x - 1], attr)
    except curses.error:
        pass


def prompt_line(stdscr, y: int, label: str) -> str | None:
    """Read a line of input. Returns None on Esc."""
    curses.curs_set(1)
    _, w = stdscr.getmaxyx()
    buf, x0 = "", len(label)
    while True:
        addstr(stdscr, y, 0, " " * (w - 1))
        addstr(stdscr, y, 0, label, cp(KEY))
        addstr(stdscr, y, x0, buf)
        stdscr.move(y, min(x0 + len(buf), w - 1))
        stdscr.refresh()
        ch = stdscr.getch()
        if ch in (curses.KEY_ENTER, 10, 13):
            break
        if ch == 27:  # Esc
            buf = None
            break
        if ch in (curses.KEY_BACKSPACE, 127, 8):
            buf = buf[:-1]
        elif 32 <= ch < 256:
            buf += chr(ch)
    curses.curs_set(0)
    return buf


def confirm(stdscr, y: int, message: str) -> bool:
    addstr(stdscr, y, 0, message + " (y/n) ", cp(KEY))
    stdscr.clrtoeol()
    stdscr.refresh()
    while True:
        ch = stdscr.getch()
        if ch in (ord("y"), ord("Y")):
            return True
        if ch in (ord("n"), ord("N"), 27):
            return False


# --------------------------------------------------------------------------- #
# Manual folder browser
# --------------------------------------------------------------------------- #

def browse_for_folder(stdscr, start: Path) -> Path | None:
    """Navigate the filesystem and pick a directory (None if cancelled)."""
    current = start.resolve() if start.is_dir() else Path.home()
    idx = top = 0

    while True:
        parent = [current.parent] if current.parent != current else []
        try:
            subdirs = sorted(
                (p for p in current.iterdir() if p.is_dir()), key=lambda p: p.name.lower()
            )
        except OSError:
            subdirs = []
        listing = parent + subdirs
        has_parent = bool(parent)

        stdscr.erase()
        h, w = stdscr.getmaxyx()
        addstr(stdscr, 0, 0, " Select a target folder ".center(w - 1), cp(TITLE) | curses.A_BOLD)
        addstr(stdscr, 1, 0, f" {current}", cp(DIM))
        addstr(stdscr, h - 1, 0,
               " [Enter] open  [d] drop here  [n] new subfolder  [Backspace] up  [Esc] cancel",
               cp(KEY))

        list_h = h - 4
        top = min(top, idx)
        top = max(top, idx - list_h + 1)
        for row, i in enumerate(range(top, min(len(listing), top + list_h))):
            name = ".." if has_parent and i == 0 else listing[i].name + "/"
            attr = cp(SEL) if i == idx else 0
            addstr(stdscr, 3 + row, 0, ("> " if i == idx else "  ") + name, attr)
        if not listing:
            addstr(stdscr, 3, 2, "(no subfolders)", cp(DIM))
        stdscr.refresh()

        ch = stdscr.getch()
        if ch in (curses.KEY_UP, ord("k")):
            idx = max(0, idx - 1)
        elif ch in (curses.KEY_DOWN, ord("j")) and listing:
            idx = min(len(listing) - 1, idx + 1)
        elif ch in (curses.KEY_ENTER, 10, 13, curses.KEY_RIGHT) and listing:
            current, idx, top = listing[idx].resolve(), 0, 0
        elif ch in (curses.KEY_BACKSPACE, 127, 8, curses.KEY_LEFT):
            if current.parent != current:
                current, idx, top = current.parent, 0, 0
        elif ch in (ord("d"), ord("D")):
            return current
        elif ch in (ord("n"), ord("N")):
            name = prompt_line(stdscr, h - 2, "New folder name: ")
            if name and name.strip():
                newdir = current / name.strip()
                try:
                    newdir.mkdir(parents=True, exist_ok=True)
                    current, idx, top = newdir, 0, 0
                except OSError:
                    pass
        elif ch == 27:  # Esc
            return None


# --------------------------------------------------------------------------- #
# Decision-screen rendering
# --------------------------------------------------------------------------- #

def progress_fill(done: int, total: int, width: int) -> int:
    """Columns to fill for a `done`/`total` progress bar of `width`. Pure."""
    if total <= 0 or width <= 0:
        return 0
    return max(0, min(width, round(done / total * width)))


def _accent(selected: bool) -> int:
    # Emphasis for a hotkey char: keep the row's background, add bold+underline.
    # (Two colour pairs can't be OR-ed, so on a selected row we reuse SEL's bg.)
    return (cp(SEL) if selected else cp(ACCENT)) | curses.A_BOLD | curses.A_UNDERLINE


def _addhl(stdscr, y: int, x: int, text: str, key: str, base: int, accent: int) -> int:
    """Draw `text` at (y, x) in `base`, emphasising the first `key` char. Returns end x."""
    addstr(stdscr, y, x, text, base)
    pos = text.lower().find(key.lower()) if key else -1
    if pos >= 0:
        addstr(stdscr, y, x + pos, text[pos], accent)
    return x + len(text)


def _draw_top(stdscr, w: int, index: int, total: int, config: Config) -> None:
    app = f"org-assistant v{__version__}"
    addstr(stdscr, 0, 1, app, cp(ACCENT) | curses.A_BOLD)
    cfg = config.source.name if config.source else "(defaults)"
    addstr(stdscr, 0, max(len(app) + 3, w - len(cfg) - 1), cfg, cp(DIM) | curses.A_DIM)

    counter = f"[{index + 1}/{total}]"
    line = counter.ljust(w - 1)
    filled = progress_fill(index + 1, total, w - 1)
    addstr(stdscr, 1, 0, line[:filled], cp(BAR))
    addstr(stdscr, 1, filled, line[filled:], 0)


def _draw_path(stdscr, y: int, path: Path) -> None:
    parent = str(path.parent)
    prefix = parent if parent.endswith(os.sep) else parent + os.sep
    addstr(stdscr, y, 1, prefix, cp(DIM) | curses.A_DIM)
    addstr(stdscr, y, 1 + len(prefix), path.name, cp(ACCENT) | curses.A_BOLD)


def _draw_option(stdscr, y: int, w: int, label: str, hotkey: str, selected: bool,
                 *, number: int | None = None, right: str = "") -> None:
    base = cp(SEL) if selected else 0
    marker = "> " if selected else "  "
    if number is not None:
        text, key = f"{marker}{number}. {label}", str(number)
    else:
        text, key = f"{marker}{label}", hotkey
    if selected:
        addstr(stdscr, y, 1, text.ljust(w - 2), base)  # fill the row background
    _addhl(stdscr, y, 1, text, key, base, _accent(selected))
    if right:
        addstr(stdscr, y, w - len(right) - 2, right, base if selected else cp(DIM) | curses.A_DIM)


def _draw_legend(stdscr, y: int, w: int, can_ascend: bool = False) -> None:
    base = cp(KEY)
    accent = cp(ACCENT) | curses.A_BOLD | curses.A_UNDERLINE
    x = 1

    def seg(text: str, attr: int = base) -> None:
        nonlocal x
        addstr(stdscr, y, x, text, attr)
        x += len(text)

    seg(" ↑/↓ move · Enter accept · ")
    seg("Del", accent)
    seg(" delete")
    if can_ascend:
        seg(" · ")
        seg("Backspace", accent)
        seg(" up")
    seg(" · ")
    x = _addhl(stdscr, y, x, "ignore", "i", base, accent)
    seg(" · ")
    _addhl(stdscr, y, x, "quit", "q", base, accent)


# --------------------------------------------------------------------------- #
# Per-entry decision screen
# --------------------------------------------------------------------------- #

@dataclass
class _Option:
    type: str                       # 'suggestion' | 'manual' | 'help' | 'skip'
    label: str
    hotkey: str
    number: int | None = None
    suggestion: Suggestion | None = None
    source: str = ""


def decide_entry(stdscr, entry: Path, index: int, total: int,
                 suggesters: list[Suggester], tree: DecisionTree | None,
                 config: Config, ignore: IgnoreList, log: ActionLog,
                 run_all: bool = False, can_ascend: bool = False) -> str:
    sel = 0
    message = ""

    def gather():
        """(Re)compute the entry's suggestions, details, and option list."""
        suggestions, serrors = gather_suggestions(entry, suggesters, config, run_all)
        details = describe(entry)
        options = [
            _Option("suggestion", s.label, str(i + 1), number=i + 1, suggestion=s, source=s.source)
            for i, s in enumerate(suggestions)
        ]
        if entry.is_dir():
            options.append(_Option("descend", "Descend into folder", "d"))
        options += [
            _Option("manual", "Choose a folder manually", "m"),
            _Option("help", "Help me decide", "h"),
            _Option("skip", "Skip this run", "s"),
        ]
        return suggestions, serrors, details, options

    suggestions, serrors, details, options = gather()

    def activate(opt: _Option) -> str | None:
        nonlocal message
        if opt.type == "suggestion":
            s = opt.suggestion
            if s.action == "delete":
                if _delete(stdscr, entry):
                    log.record_delete(f"suggester:{s.source}", entry)
                    return DONE
                return None
            final = _move_to(stdscr, entry, s)
            if final:
                log.record_move(f"suggester:{s.source}", entry, final,
                                confidence=s.confidence.name.lower())
                return DONE
            return None
        if opt.type == "manual":
            target = browse_for_folder(stdscr, config.base_dir)
            if target is not None:
                final = _move(stdscr, entry, target / entry.name)
                if final:
                    log.record_move("manual", entry, final)
                    return DONE
            return None
        if opt.type == "descend":
            if _process_directory(stdscr, entry, suggesters, tree, config,
                                  ignore, log, run_all, can_ascend=True) == QUIT:
                return QUIT
            return REFRESH  # organized its contents (or ascended); refresh this screen
        if opt.type == "skip":
            return DONE
        if opt.type == "help":
            if tree is None:
                message = "No decision tree configured — set decision_tree in your config"
                return None
            return run_decision(stdscr, entry, details, tree, config, log)
        return None

    def apply(opt: _Option) -> str | None:
        """Run an option; return QUIT/DONE to leave, or None to stay (refreshing)."""
        nonlocal suggestions, serrors, details, options, sel
        result = activate(opt)
        if result in (QUIT, DONE):
            return result
        if result == REFRESH:
            suggestions, serrors, details, options = gather()
            sel = 0
        return None

    def find(kind: str) -> _Option:
        return next(o for o in options if o.type == kind)

    while True:
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        _draw_top(stdscr, w, index, total, config)

        y = 3  # row 2 left blank
        _draw_path(stdscr, y, details.path)
        y += 1
        addstr(stdscr, y, 1, f"{details.kind} · {details.size} · {details.modified}",
               cp(DIM) | curses.A_DIM)
        y += 1
        for line in details.preview:
            addstr(stdscr, y, 3, line, cp(DIM) | curses.A_DIM)
            y += 1

        y += 1
        addstr(stdscr, y, 1, "Suggested locations:", cp(KEY))
        y += 1
        indexed = list(enumerate(options))
        if suggestions:
            for i, opt in indexed:
                if opt.type == "suggestion":
                    tag = f"[{opt.source} · {opt.suggestion.confidence.name.lower()}]"
                    _draw_option(stdscr, y, w, opt.label, opt.hotkey, i == sel,
                                 number=opt.number, right=tag)
                    y += 1
        else:
            addstr(stdscr, y, 3, "(no suggestions from any script)", cp(DIM) | curses.A_DIM)
            y += 1

        y += 1
        for i, opt in indexed:
            if opt.type != "suggestion":
                _draw_option(stdscr, y, w, opt.label, opt.hotkey, i == sel)
                y += 1

        if serrors:
            y += 1
            addstr(stdscr, y, 1, "Suggester errors:", cp(ERR))
            for e in serrors[:3]:
                y += 1
                addstr(stdscr, y, 3, e, cp(ERR))

        if message:
            addstr(stdscr, h - 2, 1, message, cp(ERR))
        _draw_legend(stdscr, h - 1, w, can_ascend)
        stdscr.refresh()

        ch = stdscr.getch()
        if ch in (curses.KEY_UP, ord("k")):
            sel = (sel - 1) % len(options)
        elif ch in (curses.KEY_DOWN, ord("j")):
            sel = (sel + 1) % len(options)
        elif ord("1") <= ch <= ord("9"):
            n = ch - ord("1")
            if n < len(suggestions):
                r = apply(options[n])
                if r:
                    return r
        elif ch in (curses.KEY_ENTER, 10, 13):
            r = apply(options[sel])
            if r:
                return r
        elif ch in (ord("m"), ord("M")):
            r = apply(find("manual"))
            if r:
                return r
        elif ch in (ord("d"), ord("D")) and entry.is_dir():
            r = apply(find("descend"))
            if r:
                return r
        elif ch in (ord("h"), ord("H")):
            r = apply(find("help"))
            if r:
                return r
        elif ch == curses.KEY_DC:  # Del -> recycle bin (legend-only)
            if _delete(stdscr, entry):
                return DONE
        elif ch in (curses.KEY_BACKSPACE, 127, 8) and can_ascend:
            return ASCEND
        elif ch in (ord("s"), ord("S")):
            return DONE
        elif ch in (ord("i"), ord("I")):
            ignore.add(entry)
            return DONE
        elif ch in (ord("q"), ord("Q")):
            return QUIT


def _move_to(stdscr, entry: Path, suggestion: Suggestion) -> Path | None:
    return _move(stdscr, entry, suggestion.target_path)


def _move(stdscr, entry: Path, dest: Path) -> Path | None:
    """Move *entry* to *dest*, handling collisions. Returns the final path or None."""
    h, _ = stdscr.getmaxyx()
    if dest.exists():
        if not confirm(stdscr, h - 2, f"'{dest}' exists. Move alongside as a renamed copy?"):
            return None
        dest = unique_destination(dest)
    try:
        final = move_entry(entry, dest)
    except OSError as exc:
        addstr(stdscr, h - 2, 0, f"Move failed: {exc}", cp(ERR))
        stdscr.clrtoeol()
        stdscr.refresh()
        stdscr.getch()
        return None
    addstr(stdscr, h - 2, 0, f"Moved -> {final}", cp(OK))
    stdscr.clrtoeol()
    stdscr.refresh()
    return final


def _delete(stdscr, entry: Path) -> bool:
    """Send *entry* to the OS recycle bin after confirmation. Returns success."""
    h, _ = stdscr.getmaxyx()
    if not confirm(stdscr, h - 2, f"Move '{entry.name}' to the recycle bin?"):
        return False
    try:
        send_to_trash(entry)
    except Exception as exc:  # noqa: BLE001 - missing package or OS error
        addstr(stdscr, h - 2, 0, f"Delete failed: {exc}", cp(ERR))
        stdscr.clrtoeol()
        stdscr.refresh()
        stdscr.getch()
        return False
    addstr(stdscr, h - 2, 0, f"Sent to recycle bin: {entry.name}", cp(OK))
    stdscr.clrtoeol()
    stdscr.refresh()
    return True


# --------------------------------------------------------------------------- #
# "Help me decide" — walk the decision tree
# --------------------------------------------------------------------------- #

def _nearest_existing(path: Path) -> Path:
    """The path itself if it exists, else its closest existing ancestor."""
    p = path
    while not p.exists() and p.parent != p:
        p = p.parent
    return p


def run_decision(stdscr, entry: Path, details, tree: DecisionTree,
                 config: Config, log: ActionLog) -> str | None:
    """Walk the tree by asking questions. Returns DONE after a move, else None."""
    stack: list[str] = []       # visited node ids, for Back
    current = tree.root
    sel = 0

    def take(choice: Choice) -> str | None:
        nonlocal current, sel
        if choice.goto:                       # descend to the next question
            stack.append(current)
            current, sel = choice.goto, 0
            return None
        start = _nearest_existing(choice.target)   # leaf: hand off to the browser
        target = browse_for_folder(stdscr, start)
        if target is not None:
            final = _move(stdscr, entry, target / entry.name)
            if final:
                log.record_move("help", entry, final)
                return DONE
        return None

    while True:
        node = tree.nodes.get(current)
        if node is None:                      # shouldn't happen (validated on load)
            return None
        choices = node.choices

        stdscr.erase()
        h, w = stdscr.getmaxyx()
        addstr(stdscr, 0, 1, "Help me decide", cp(ACCENT) | curses.A_BOLD)
        _draw_path(stdscr, 2, details.path)
        addstr(stdscr, 3, 1, f"{details.kind} · {details.size} · {details.modified}",
               cp(DIM) | curses.A_DIM)

        y = 5
        addstr(stdscr, y, 1, node.question, cp(KEY))
        y += 1
        for i, choice in enumerate(choices):
            hint = "" if choice.goto else f"→ {choice.target}"
            _draw_option(stdscr, y, w, choice.label, str(i + 1), i == sel,
                         number=i + 1, right=hint)
            y += 1

        addstr(stdscr, h - 1, 0,
               " ↑/↓ move  Enter choose  1-9 quick-pick  Backspace back  Esc cancel", cp(KEY))
        stdscr.refresh()

        ch = stdscr.getch()
        if ch in (curses.KEY_UP, ord("k")):
            sel = (sel - 1) % len(choices)
        elif ch in (curses.KEY_DOWN, ord("j")):
            sel = (sel + 1) % len(choices)
        elif ord("1") <= ch <= ord("9"):
            n = ch - ord("1")
            if n < len(choices):
                r = take(choices[n])
                if r:
                    return r
        elif ch in (curses.KEY_ENTER, 10, 13):
            r = take(choices[sel])
            if r:
                return r
        elif ch in (curses.KEY_BACKSPACE, 127, 8, curses.KEY_LEFT):
            if stack:
                current, sel = stack.pop(), 0
            else:
                return None
        elif ch == 27:  # Esc
            return None


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #

def run(root: Path, suggesters: list[Suggester], tree: DecisionTree | None,
        config: Config, ignore: IgnoreList, log: ActionLog, load_errors: list[str],
        run_all: bool = False) -> int:
    locale.setlocale(locale.LC_ALL, "")  # so non-ASCII glyphs render under curses
    try:
        curses.wrapper(_main_loop, root, suggesters, tree, config, ignore, log,
                       load_errors, run_all)
    except KeyboardInterrupt:
        return 130
    return 0


def _process_directory(stdscr, directory: Path, suggesters, tree, config,
                       ignore, log, run_all, can_ascend: bool = False) -> str:
    """Run the decision screen over every entry directly under *directory*.

    Called for the root and, recursively, when the user descends into a folder.
    *can_ascend* enables Backspace to stop this listing early (used for descended
    folders, not the root). Returns QUIT if the user quit, else DONE.
    """
    try:
        entries = sorted(
            (p for p in directory.iterdir() if p not in ignore),
            key=lambda p: (not p.is_dir(), p.name.lower()),
        )
    except OSError:
        return DONE
    for i, entry in enumerate(entries):
        result = decide_entry(stdscr, entry, i, len(entries), suggesters, tree, config,
                              ignore, log, run_all, can_ascend)
        if result == QUIT:
            return QUIT
        if result == ASCEND:  # user backed out of this folder — hand back to caller
            return DONE
    return DONE


def _main_loop(stdscr, root, suggesters, tree, config, ignore, log, load_errors, run_all) -> None:
    curses.curs_set(0)
    _init_colors(config.colors)

    if load_errors:
        stdscr.erase()
        addstr(stdscr, 0, 0, "Some scripts/config failed to load:", cp(ERR) | curses.A_BOLD)
        for i, e in enumerate(load_errors[:10]):
            addstr(stdscr, 2 + i, 2, e, cp(ERR))
        addstr(stdscr, curses.LINES - 1, 0, "Press any key to continue...", cp(KEY))
        stdscr.getch()

    _process_directory(stdscr, root, suggesters, tree, config, ignore, log, run_all)

    stdscr.erase()
    addstr(stdscr, 0, 0, "Done. Press any key to exit.", cp(OK) | curses.A_BOLD)
    stdscr.getch()
