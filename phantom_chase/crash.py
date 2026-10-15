"""Crash reports: one file per crash, written so a tester can send it without being asked
anything, and kept until the next launch has asked for it.

A report carries the error, what the game was doing (from whatever the game registers with
watch()), the machine, and the end of the display log.  A fault below Python -- in SDL or a
driver -- kills the process before any handler runs, so faulthandler writes those to
NATIVE_FILE, and the next launch files that as a report like any other.
"""

import datetime
import faulthandler
import os
import platform
import sys
import traceback
from pathlib import Path

NATIVE_FILE = "native-crash.txt"
SEEN_FILE = "asked.txt"          # the reports the player has already been asked to send
LOG_LINES = 30

_context = None                  # a callable giving {name: value}: what the game was doing
_native = None                   # the file faulthandler writes into, held open


def watch(context):
    """Have every report say what *context()* says the game was doing."""
    global _context
    _context = context


def _versions():
    parts = [f"Python {platform.python_version()}"]
    try:
        import pygame
        parts.append(f"pygame-ce {pygame.version.ver}")
        parts.append("SDL {}.{}.{}".format(*pygame.get_sdl_version()))
    except Exception:            # noqa: BLE001 - a report without them is still a report
        parts.append("pygame-ce ? SDL ?")
    return "   ".join(parts)


def _what_was_happening():
    if _context is None:
        return ["  (nothing registered)"]
    try:
        return [f"  {name}: {value}" for name, value in _context().items()]
    except Exception as exc:     # noqa: BLE001 - a game too broken to describe still crashed
        return [f"  (the game's state could not be read: {type(exc).__name__}: {exc})"]


def _log_tail(log_file):
    try:
        lines = Path(log_file).read_text(encoding="utf-8", errors="replace").splitlines()
    except (OSError, TypeError):
        return ["  (none)"]
    return ["  " + line for line in lines[-LOG_LINES:]] or ["  (empty)"]


def _new_path(folder, now, suffix=""):
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"crash-{now:%Y%m%d-%H%M%S}{suffix}"
    path, n = folder / f"{stem}.txt", 2
    while path.exists():         # two in the same second: both kept
        path, n = folder / f"{stem}-{n}.txt", n + 1
    return path


def write_report(folder, exc_type, exc, tb, version, log_file=None, now=None):
    """Write one crash down as a report of its own, and return where it went."""
    now = now or datetime.datetime.now()
    build = "installed build" if getattr(sys, "frozen", False) else "from source"
    text = "\n".join([
        "Phantom Chase crash report",
        "==========================",
        f"When:     {now:%Y-%m-%d %H:%M:%S}",
        f"Version:  {version} ({build})",
        f"System:   {platform.platform()} ({platform.machine()})",
        f"Runtime:  {_versions()}",
        "",
        "What was happening",
        *_what_was_happening(),
        "",
        "The error",
        "".join(traceback.format_exception(exc_type, exc, tb)).rstrip(),
        "",
        f"Display log (last {LOG_LINES} lines)",
        *_log_tail(log_file),
        "",
    ])
    path = _new_path(Path(folder), now)
    path.write_text(text, encoding="utf-8")
    return path


def install_native(folder):
    """Catch faults below Python into a file; file one left by the last run as a report."""
    global _native
    folder = Path(folder)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        left = folder / NATIVE_FILE
        if left.exists() and left.stat().st_size > 0:
            when = datetime.datetime.fromtimestamp(left.stat().st_mtime)
            left.replace(_new_path(folder, when, "-native"))
        stop_native()
        _native = open(left, "w", encoding="utf-8")
        faulthandler.enable(_native, all_threads=True)
    except OSError:              # a read-only folder is no reason not to start
        _native = None


def stop_native():
    global _native
    if _native is not None:
        faulthandler.disable()
        _native.close()
        _native = None


def unseen(folder):
    """The reports the player has not yet been asked to send, oldest first."""
    folder = Path(folder)
    try:
        asked = set((folder / SEEN_FILE).read_text(encoding="utf-8").split("\n"))
    except OSError:
        asked = set()
    return sorted(p for p in folder.glob("crash-*.txt") if p.name not in asked)


def mark_asked(folder, reports):
    folder = Path(folder)
    try:
        with open(folder / SEEN_FILE, "a", encoding="utf-8") as f:
            f.write("".join(p.name + "\n" for p in reports))
    except OSError:
        pass


def copy_text(text):
    """Put *text* on the clipboard (Windows).  False if it could not be done."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
        kernel32.GlobalLock.restype = wintypes.LPVOID
        kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        data = text.encode("utf-16-le") + b"\0\0"
        handle = kernel32.GlobalAlloc(0x0002, len(data))            # GMEM_MOVEABLE
        if not handle:
            return False
        ctypes.memmove(kernel32.GlobalLock(handle), data, len(data))
        kernel32.GlobalUnlock(handle)
        if not user32.OpenClipboard(None):
            return False
        try:
            user32.EmptyClipboard()
            return bool(user32.SetClipboardData(13, handle))         # CF_UNICODETEXT
        finally:
            user32.CloseClipboard()
    except Exception:  # noqa: BLE001 - asking for the report must never crash again
        return False


def open_url(url):
    try:
        if os.name == "nt":
            os.startfile(url)                          # noqa: S606 - a mailto: we built
        else:
            import webbrowser
            webbrowser.open(url)
    except OSError:
        pass


def send_report(report, version, to):
    """Ask for *report* by email: copied to the clipboard, and an email opened to paste it into.

    An email cannot carry an attachment from a link, and a whole report is too long for one,
    so the report goes on the clipboard and the email says where the file is as well.  The
    game itself sends nothing anywhere: the player's own email program does, if they choose.
    """
    from urllib.parse import quote, urlencode
    from phantom_chase import paths
    report = Path(report)
    try:
        text = report.read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""
    where = paths.shown(report)
    if text and copy_text(text):
        body = ("The crash report is on your clipboard: paste it here (Ctrl+V).\n\n"
                f"It is also saved as {where}")
    else:
        body = f"Please attach the crash report saved as:\n{where}"
    body += "\n\nWhat were you doing when it happened? (optional)\n"
    query = urlencode({"subject": f"Phantom Chase {version} crash report", "body": body}, quote_via=quote)
    open_url(f"mailto:{to}?{query}")


def open_folder(folder):
    """Show the reports in the file manager, where they can be dragged into a message."""
    from phantom_chase import paths
    folder = paths.shown(folder)
    try:
        if os.name == "nt":
            os.startfile(str(folder))                  # noqa: S606 - our own folder
        else:
            import subprocess
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])
    except OSError:
        pass
