"""Where a frame's draw time goes, section by section, on the desktop or in the browser build.

    python tools/draw_sections.py

prints the main menu's cost per section comment and gameplay's cost per
statement of Game._draw_game.  It works on a copy of each draw method with a
lap timer inserted, so the game code itself carries no instrumentation.

In the browser (pygbag) the same file runs inside the live page: write it into
the page's filesystem with window.python.FS_createDataFile, run
exec(open(path).read()) through window.python.PyRun_SimpleString, and read
/tmp/draw_sections.txt back with window.python.FS.readFile.  Keep this file
ASCII: that route copies it byte by byte.

On a hybrid-core laptop the same work can take up to 5x longer depending on
which core Windows schedules it on, so every run also times one full-screen
alpha blit.  Compare sections within a run, and runs by their ratio to that.
"""

import asyncio
import gc
import inspect
import json
import re
import sys
import textwrap
import time

WEB = sys.platform == "emscripten"
BOX = chr(0x2500)
SECTION = re.compile("^    # (?:" + BOX + BOX + "|===) ?(.+?)[ " + BOX + "=]*$")
STATEMENT = re.compile(r"^    (?!(?:elif|else|except|finally)\b)[^ #)\]}]")
WEB_RESULTS = "/tmp/draw_sections.txt"


class Laps:
    """Time accumulated between the named points of an instrumented method."""

    def __init__(self):
        self.totals = {}
        self.label = None
        self.start = 0.0

    def begin(self, label):
        self.label, self.start = label, time.perf_counter()

    def __call__(self, label):
        now = time.perf_counter()
        if self.label is not None:
            self.totals[self.label] = self.totals.get(self.label, 0.0) + now - self.start
        self.label, self.start = label, now


def instrument(module, cls, name, laps, per_statement=False):
    """Swap cls.name for a copy that calls laps() at each section; returns the original."""
    original = getattr(cls, name)
    lines = textwrap.dedent(inspect.getsource(original)).split("\n")
    out, begun = [lines[0]], False
    for line in lines[1:]:
        text = line.strip()
        if not begun and text and not text.startswith("#"):
            out.append("    _laps.begin('setup')")
            begun = True
        section = SECTION.match(line) if begun else None
        if section:
            out.append(f"    _laps({section.group(1)[:40]!r})")
        elif begun and per_statement and STATEMENT.match(line):
            out.append(f"    _laps({text[:48]!r})")
        out.append(line)
    out.append("    _laps(None)")
    namespace = dict(vars(module), _laps=laps)
    code = compile("\n".join(out), f"<{cls.__name__}.{name} with laps>", "exec")
    exec(code, namespace)  # noqa: S102 -- the game's own method, recompiled with timers added
    setattr(cls, name, namespace[name])
    return original


def best_ms(fn, n, repeats=3):
    best = None
    for _ in range(repeats):
        start = time.perf_counter()
        for _ in range(n):
            fn()
        ms = (time.perf_counter() - start) * 1000 / n
        best = ms if best is None else min(best, ms)
    return round(best, 3)


def calibration_ms(pygame):
    size = pygame.display.get_surface().get_size()
    canvas = pygame.Surface(size).convert()
    overlay = pygame.Surface(size, pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 40))
    return best_ms(lambda: canvas.blit(overlay, (0, 0)), 8)


def scene(module, game, cls, name, frames, per_statement):
    game.draw()
    draw_ms = best_ms(game.draw, frames)
    laps = Laps()
    original = instrument(module, cls, name, laps, per_statement)
    try:
        for _ in range(frames):
            game.draw()
    finally:
        setattr(cls, name, original)
    ranked = sorted(laps.totals.items(), key=lambda item: -item[1])
    return {"draw_ms": draw_ms, "sections_ms": {k: round(v * 1000 / frames, 3) for k, v in ranked}}


async def run(module, game, emit, menu_frames=30, play_frames=100):
    emit("calibration", {"fullscreen_alpha_blit_ms": calibration_ms(module.pygame)})
    game.state = module.STATE_MENU
    game._menu_enter_time = time.time() - 60          # past the intro, buttons settled
    emit("main menu", scene(module, game, module.MenuSystem, "_draw_main_menu", menu_frames, False))
    await asyncio.sleep(0)
    game.to_menu()
    game.start_game()
    game._countdown_start = time.time() - 60          # straight past the countdown
    for _ in range(30):
        game.advance(game.STEP)
        game.draw()
    emit("gameplay", scene(module, game, module.Game, "_draw_game", play_frames, True))


def _web():
    import phantoms_assasin as module

    game = next(o for o in gc.get_objects() if isinstance(o, module.Game))
    open(WEB_RESULTS, "w").close()

    def emit(tag, obj):
        with open(WEB_RESULTS, "a") as f:
            f.write(tag + " " + json.dumps(obj) + "\n")

    async def main():
        try:
            await run(module, game, emit)
            emit("done", {})
        except Exception:  # noqa: BLE001 -- the page has no other way to report it
            import traceback
            emit("error", {"traceback": traceback.format_exc()})

    asyncio.get_event_loop().create_task(main())


def _desktop():
    import tempfile
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from phantom.headless import game as module

    module.SAVE_FILE = str(Path(tempfile.mkdtemp()) / "draw_sections_save.json")

    def emit(tag, obj):
        if tag == "calibration":
            print(f"calibration: one full-screen alpha blit takes {obj['fullscreen_alpha_blit_ms']:.2f} ms")
            return
        print(f"\n{tag}: {obj['draw_ms']:.2f} ms a frame")
        for label, ms in obj["sections_ms"].items():
            if ms >= 0.005:
                print(f"  {ms:7.3f}  {label}")

    asyncio.run(run(module, module.Game(), emit))


if WEB:
    _web()
elif __name__ == "__main__":
    _desktop()
