"""The curses interface."""

from __future__ import annotations

import curses
import locale
from pathlib import Path

from .actions import IgnoreList, move_entry, unique_destination
from .config import Config
from .fileinfo import describe
from .suggesters import Suggester, Suggestion, gather_suggestions

# Colour pairs.
TITLE, SEL, KEY, DIM, ERR, OK = range(1, 7)

_COLORS = {
    TITLE: (curses.COLOR_CYAN, -1),
    KEY: (curses.COLOR_YELLOW, -1),
    DIM: (curses.COLOR_WHITE, -1),
    ERR: (curses.COLOR_RED, -1),
    OK: (curses.COLOR_GREEN, -1),
}

# Actions returned by the per-entry screen.
QUIT, DONE = "quit", "done"


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #

def _init_colors() -> None:
    try:
        curses.start_color()
        curses.use_default_colors()
        for pair, (fg, bg) in _COLORS.items():
            curses.init_pair(pair, fg, bg)
        curses.init_pair(SEL, curses.COLOR_BLACK, curses.COLOR_CYAN)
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
# Per-entry decision screen
# --------------------------------------------------------------------------- #

def decide_entry(stdscr, entry: Path, index: int, total: int,
                 suggesters: list[Suggester], config: Config, ignore: IgnoreList) -> str:
    suggestions, serrors = gather_suggestions(entry, suggesters)
    details = describe(entry)  # computed once, not per keypress
    sel = 0

    while True:
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        tag = "DIR " if entry.is_dir() else "FILE"
        addstr(stdscr, 0, 0, f" org-assistant  [{index + 1}/{total}]  {tag}".ljust(w - 1),
               cp(TITLE) | curses.A_BOLD)
        addstr(stdscr, 1, 1, entry.name, curses.A_BOLD)
        addstr(stdscr, 2, 1, str(details.path), cp(DIM))  # printed for terminal preview/open
        addstr(stdscr, 3, 1, f"{details.kind} · {details.size} · {details.modified}", cp(DIM))
        y = 4
        for line in details.preview:
            addstr(stdscr, y, 3, line, cp(DIM))
            y += 1

        y += 1
        addstr(stdscr, y, 1, "Suggested locations:", cp(KEY))
        y += 1
        if suggestions:
            for i, sug in enumerate(suggestions):
                attr = cp(SEL) if i == sel else 0
                addstr(stdscr, y, 1, f"{'> ' if i == sel else '  '}{i + 1}. {sug.label}", attr)
                addstr(stdscr, y, w - len(sug.source) - 3, f"[{sug.source}]", cp(DIM))
                y += 1
        else:
            addstr(stdscr, y, 3, "(no suggestions from any script)", cp(DIM))
            y += 1

        y += 1
        for text in (
            "Actions:",
            "  [Enter] accept highlighted suggestion",
            "  [m] choose a folder manually",
            "  [i] ignore (remember, never ask again)",
            "  [s] skip (this run only)",
            "  [q] quit",
        ):
            addstr(stdscr, y, 1, text, cp(KEY) if text == "Actions:" else 0)
            y += 1

        if serrors:
            y += 1
            addstr(stdscr, y, 1, "Suggester errors:", cp(ERR))
            for e in serrors[:3]:
                y += 1
                addstr(stdscr, y, 3, e, cp(ERR))

        addstr(stdscr, h - 1, 0,
               " Up/Down select  1-9 quick-pick  m manual  i ignore  s skip  q quit", cp(KEY))
        stdscr.refresh()

        ch = stdscr.getch()
        if ch in (curses.KEY_UP, ord("k")) and suggestions:
            sel = (sel - 1) % len(suggestions)
        elif ch in (curses.KEY_DOWN, ord("j")) and suggestions:
            sel = (sel + 1) % len(suggestions)
        elif ord("1") <= ch <= ord("9"):
            n = ch - ord("1")
            if n < len(suggestions) and _move_to(stdscr, entry, suggestions[n]):
                return DONE
        elif ch in (curses.KEY_ENTER, 10, 13):
            if suggestions and _move_to(stdscr, entry, suggestions[sel]):
                return DONE
        elif ch in (ord("m"), ord("M")):
            target = browse_for_folder(stdscr, config.manual_root)
            if target is not None and _move(stdscr, entry, target / entry.name):
                return DONE
        elif ch in (ord("i"), ord("I")):
            ignore.add(entry)
            return DONE
        elif ch in (ord("s"), ord("S")):
            return DONE
        elif ch in (ord("q"), ord("Q")):
            return QUIT


def _move_to(stdscr, entry: Path, suggestion: Suggestion) -> bool:
    return _move(stdscr, entry, suggestion.target_path)


def _move(stdscr, entry: Path, dest: Path) -> bool:
    """Move *entry* to *dest*, handling collisions. Returns success."""
    h, _ = stdscr.getmaxyx()
    if dest.exists():
        if not confirm(stdscr, h - 2, f"'{dest}' exists. Move alongside as a renamed copy?"):
            return False
        dest = unique_destination(dest)
    try:
        final = move_entry(entry, dest)
    except OSError as exc:
        addstr(stdscr, h - 2, 0, f"Move failed: {exc}", cp(ERR))
        stdscr.clrtoeol()
        stdscr.refresh()
        stdscr.getch()
        return False
    addstr(stdscr, h - 2, 0, f"Moved -> {final}", cp(OK))
    stdscr.clrtoeol()
    stdscr.refresh()
    return True


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #

def run(root: Path, suggesters: list[Suggester], config: Config,
        ignore: IgnoreList, load_errors: list[str]) -> int:
    locale.setlocale(locale.LC_ALL, "")  # so non-ASCII glyphs render under curses
    try:
        curses.wrapper(_main_loop, root, suggesters, config, ignore, load_errors)
    except KeyboardInterrupt:
        return 130
    return 0


def _main_loop(stdscr, root, suggesters, config, ignore, load_errors) -> None:
    curses.curs_set(0)
    _init_colors()

    if load_errors:
        stdscr.erase()
        addstr(stdscr, 0, 0, "Some suggester scripts failed to load:", cp(ERR) | curses.A_BOLD)
        for i, e in enumerate(load_errors[:10]):
            addstr(stdscr, 2 + i, 2, e, cp(ERR))
        addstr(stdscr, curses.LINES - 1, 0, "Press any key to continue...", cp(KEY))
        stdscr.getch()

    entries = sorted(
        (p for p in root.iterdir() if p not in ignore),
        key=lambda p: (not p.is_dir(), p.name.lower()),
    )
    for i, entry in enumerate(entries):
        if decide_entry(stdscr, entry, i, len(entries), suggesters, config, ignore) == QUIT:
            break

    stdscr.erase()
    addstr(stdscr, 0, 0, "Done. Press any key to exit.", cp(OK) | curses.A_BOLD)
    stdscr.getch()
