"""Crash reports: one file per crash saying what the game was doing, and a next launch
that asks for it.

A crash used to add a bare traceback to one log in a folder no tester ever opens, and a
crash inside SDL itself left nothing at all.  The report is what a tester sends, so it has
to say what they were doing without being asked, and the game has to ask for it.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from phantom.headless import game
from phantom_chase import crash

pg = game.pygame


@pytest.fixture
def quiet(monkeypatch):
    monkeypatch.setattr(game, "crash_dialog", lambda message, ask: False)   # no dialog in a test run
    monkeypatch.setattr(pg.display, "quit", lambda: None)


def _crash(message="the phantom ate the frame"):
    try:
        raise ValueError(message)
    except ValueError:
        game.report_crash(*sys.exc_info())                   # must not raise


def _reports():
    return sorted(Path(game.CRASH_DIR).glob("crash-*.txt"))


def test_a_crash_mid_run_writes_a_report_saying_what_was_going_on(quiet, capsys):
    g = game.Game()
    g.set_mode("hunter")
    g.start_game()
    g.state = game.STATE_PLAYING
    g.sim.player.distance = 420 * game.PX_PER_M
    _crash()
    (report,) = _reports()
    text = report.read_text(encoding="utf-8")
    assert "ValueError: the phantom ate the frame" in text and "Traceback" in text
    assert f"Version:  {game.VERSION}" in text
    assert "screen: PLAYING" in text and "mode: hunter" in text
    assert "distance: 420 m" in text
    assert "pygame-ce" in text and "SDL" in text
    assert str(report) in capsys.readouterr().err            # and the player is told where


def test_every_crash_keeps_a_report_of_its_own(quiet):
    _crash("first")
    _crash("second")
    texts = [r.read_text(encoding="utf-8") for r in _reports()]
    assert len(texts) == 2
    assert any("first" in t for t in texts) and any("second" in t for t in texts)


def test_a_game_too_broken_to_describe_still_gets_its_crash_written(quiet, monkeypatch):
    def broken():
        raise RuntimeError("no state to read")
    monkeypatch.setattr(crash, "_context", broken)
    _crash()
    text = _reports()[0].read_text(encoding="utf-8")
    assert "could not be read" in text and "the phantom ate the frame" in text


def test_the_report_carries_the_end_of_the_display_log(quiet):
    Path(game.LOG_FILE).write_text("".join(f"line {i}\n" for i in range(100)))
    _crash()
    text = _reports()[0].read_text(encoding="utf-8")
    assert "line 99" in text and "line 10\n" not in text


def test_a_hard_crash_inside_the_game_leaves_a_report_too(tmp_path):
    """A fault in SDL or a driver kills the process before any Python handler runs."""
    folder = tmp_path / "reports"
    code = ("import sys, faulthandler; sys.path.insert(0, sys.argv[2]);"
            "from phantom_chase import crash; crash.install_native(sys.argv[1]);"
            "faulthandler._sigsegv()")
    root = str(Path(game.__file__).resolve().parent)
    subprocess.run([sys.executable, "-c", code, str(folder), root], capture_output=True, timeout=60)
    crash.install_native(folder)                         # the next launch files it as a report
    found = crash.unseen(folder)
    assert len(found) == 1
    assert "Fatal Python error" in found[0].read_text(encoding="utf-8", errors="replace")
    crash.stop_native()


def test_the_next_launch_asks_for_the_report_once(quiet):
    _crash()
    g = game.Game()
    assert g.crash_notice is not None
    assert str(Path(game.CRASH_DIR)) in g.crash_notice
    g.state = game.STATE_MENU
    g.draw()
    assert game.Game().crash_notice is None              # asked once, not every launch


def test_clicking_the_notice_emails_the_newest_report(quiet, monkeypatch):
    _crash()
    g = game.Game()
    g.state = game.STATE_MENU
    g._menu_enter_time -= 99
    g.draw()
    sent = []
    monkeypatch.setattr(crash, "send_report", lambda report, version, to: sent.append((report, version, to)))
    at = g.crash_notice_rect().center
    g.handle_event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=at))
    newest = max(Path(game.CRASH_DIR).glob("crash-*.txt"))
    assert sent == [(newest, game.VERSION, game.SUPPORT_EMAIL)]
    assert g.crash_notice is None                         # and it gets out of the way


def test_sending_a_report_copies_it_and_opens_an_email_to_ask_for_it(monkeypatch, tmp_path):
    from urllib.parse import parse_qs, urlsplit
    report = tmp_path / "crash-20261015-120000.txt"
    report.write_text("Traceback: the whole report", encoding="utf-8")
    copied, opened = [], []
    monkeypatch.setattr(crash, "copy_text", lambda text: copied.append(text) or True)
    monkeypatch.setattr(crash, "open_url", opened.append)
    crash.send_report(report, "1.7.9", "help@example.com")
    assert copied == ["Traceback: the whole report"]
    url = urlsplit(opened[0])
    assert url.scheme == "mailto" and url.path == "help@example.com"
    fields = parse_qs(url.query)
    assert "1.7.9" in fields["subject"][0]
    assert "paste" in fields["body"][0].lower() and report.name in fields["body"][0]


def test_with_nothing_on_the_clipboard_the_email_says_to_attach_the_file(monkeypatch, tmp_path):
    from urllib.parse import parse_qs, urlsplit
    report = tmp_path / "crash-1.txt"
    report.write_text("x", encoding="utf-8")
    opened = []
    monkeypatch.setattr(crash, "copy_text", lambda text: False)
    monkeypatch.setattr(crash, "open_url", opened.append)
    crash.send_report(report, "1.7.9", "help@example.com")
    body = parse_qs(urlsplit(opened[0]).query)["body"][0].lower()
    assert "attach" in body and "paste" not in body


def test_a_tester_who_never_crashed_is_not_asked():
    assert game.Game().crash_notice is None


def test_the_installed_game_with_no_console_still_reports_and_asks(monkeypatch):
    """A windowed build has no stderr at all (sys.stderr is None), and writing the
    traceback to it raised inside the handler, before the dialog: no dialog, ever."""
    monkeypatch.setattr(pg.display, "quit", lambda: None)
    monkeypatch.setattr(sys, "stderr", None)
    asked = []
    monkeypatch.setattr(game, "crash_dialog", lambda message, ask: asked.append(message) or False)
    _crash()
    assert len(_reports()) == 1
    assert asked and str(_reports()[0]) in asked[0]


# ---- in the Microsoft Store's MSIX package ------------------------------------------------

def test_inside_an_msix_package_a_data_path_is_shown_where_windows_really_keeps_it(monkeypatch, tmp_path):
    """Packaged, a folder that did not already exist under LOCALAPPDATA is created in the
    package's own folder instead, so the path the game thinks it wrote to is empty when
    Explorer opens it."""
    from phantom_chase import paths
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(paths, "package_family", lambda: "Studio.PhantomChase_abc123")
    inside = tmp_path / "PhantomChase" / "crash_reports"
    redirected = tmp_path / "Packages" / "Studio.PhantomChase_abc123" / "LocalCache" / "Local" / "PhantomChase" / "crash_reports"
    redirected.mkdir(parents=True)
    assert paths.shown(inside) == redirected
    assert paths.shown(Path("D:/elsewhere")) == Path("D:/elsewhere")    # only what is redirected
    monkeypatch.setattr(paths, "package_family", lambda: None)
    assert paths.shown(inside) == inside                                # not packaged: as it is


def test_a_folder_that_was_there_before_the_package_stays_where_it_is(monkeypatch, tmp_path):
    """Windows writes in place to a folder that already existed (an earlier installer's):
    that one is real, and the package's own is never made."""
    from phantom_chase import paths
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(paths, "package_family", lambda: "Studio.PhantomChase_abc123")
    inside = tmp_path / "PhantomChase" / "crash_reports"
    inside.mkdir(parents=True)
    assert paths.shown(inside) == inside


def test_the_crash_folder_opens_where_the_reports_really_are(monkeypatch, tmp_path):
    from phantom_chase import paths
    opened = []
    monkeypatch.setattr(crash.os, "startfile", lambda p: opened.append(Path(p)), raising=False)
    monkeypatch.setattr(crash.os, "name", "nt")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(paths, "package_family", lambda: "Fam_1")
    redirected = tmp_path / "Packages" / "Fam_1" / "LocalCache" / "Local" / "PhantomChase" / "crash_reports"
    redirected.mkdir(parents=True)
    crash.open_folder(tmp_path / "PhantomChase" / "crash_reports")
    assert opened == [redirected]


def test_outside_a_package_there_is_no_package_family():
    from phantom_chase import paths
    assert paths.package_family() is None          # the suite never runs packaged
