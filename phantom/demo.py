"""A learned chaser and the scripted one, side by side, against the same player (roadmap 7.5).

Both panels replay one episode of the 4.10 evaluation: the same test player, the
same level and the same player randomness, with only the Phantom's driver
changed. Each panel is played headless and checked against its row in the
logged evaluation before anything is drawn, and checked again afterwards, so
what is shown is the episode the reported numbers came from.

    python -m phantom.demo                         # a typical episode, in a window
    python -m phantom.demo --out docs/demo.gif     # the same episode, written to a file
    python -m phantom.demo --level 1000017 --agent-seed 3 --full

The level is chosen by rule, not by eye: the evaluation level on which both
chasers came closest to their own median survival time.

A few of the game's draw calls use Python's global ``random`` (the player's jet
flicker, for one). Each panel keeps its own RNG streams and restores them before
stepping, so drawing cannot change what the world or either chaser does; the
check after drawing is what shows it.
"""

import argparse
import json
import os
import random
import statistics
from pathlib import Path

import numpy as np

RESULTS = Path("results/phase04_chase")
LEARNED = "dqn_history"
DECISIONS_PER_SECOND = 15          # 60 fps, one chaser decision every 4 frames
SCALE = 0.5
HEADER = 66
FOOTER = 58
GUTTER = 8
HOLD_SECONDS = 3.0

BACKDROP = (7, 7, 14)
INK = (236, 236, 244)
MUTED = (150, 150, 170)
LEARNED_COLOR = (0, 255, 255)
SCRIPTED_COLOR = (255, 140, 40)


def typical_level(rows, learned=LEARNED, agent_seed=0):
    """The level where both chasers' survival was closest to their own medians, in SDs."""
    mine = {r["seed"]: r for r in rows if r["condition"] == learned and r["agent_seed"] == agent_seed}
    scripted = {r["seed"]: r for r in rows if r["condition"] == "scripted"}
    levels = sorted(set(mine) & set(scripted))
    if not levels:
        raise ValueError(f"no level has both a {learned} seed {agent_seed} row and a scripted row")

    def distance(table):
        values = [table[s]["sim_seconds"] for s in levels]
        mid, sd = statistics.median(values), statistics.pstdev(values) or 1.0
        return {s: abs(table[s]["sim_seconds"] - mid) / sd for s in levels}

    a, b = distance(mine), distance(scripted)
    return min(levels, key=lambda s: (a[s] + b[s], s))


class Panel:
    """One chaser playing one logged evaluation episode, on its own RNG streams."""

    def __init__(self, title, color, controller, env, level, player, episodes_before, logged):
        self.title, self.color = title, color
        self.controller, self.env = controller, env
        self.level, self.player, self.episodes_before = level, player, episodes_before
        self.logged = logged
        self.obs, self.done, self.image, self._rng = None, False, None, None

    def reset(self):
        # An archetype player's randomness is seeded by how many episodes it has
        # played, so it is wound to where it was when the evaluation reached this level.
        self.player.episodes = self.episodes_before
        self.env.player_policy = self.player
        self.obs = self.env.reset(seed=self.level)
        self.done, self.image = False, None
        self._rng = (random.getstate(), np.random.get_state())

    def step(self):
        if self.done:
            return
        random.setstate(self._rng[0])
        np.random.set_state(self._rng[1])
        self.obs, _, self.done, _ = self.env.step(self.controller.act(self.obs))
        self._rng = (random.getstate(), np.random.get_state())

    def summary(self):
        return self.env.episode_summary()

    def check(self, when):
        s = self.summary()
        for key in ("steps", "sim_seconds", "contacts", "stuns", "player_died"):
            if s[key] != self.logged[key]:
                raise SystemExit(
                    f"{self.title} {when}: {key} is {s[key]} but the evaluation logged "
                    f"{self.logged[key]}; this would not be the evaluated episode. If the game's "
                    "rules have changed since these results were logged, re-run the evaluation "
                    "before demoing it.")


def build(results=RESULTS, level=None, agent_seed=0, learned=LEARNED):
    from phantom.agents.baselines import FrozenPolicy
    from phantom.agents.dqn import DQNAgent
    from phantom.config import RunConfig
    from phantom.experiment import Protocol, load_jsonl, make_env, player_pools, players_for
    from phantom.headless import game

    results = Path(results)
    protocol = Protocol(**json.loads((results / "protocol.json").read_text(encoding="utf-8")))
    config = RunConfig.load(results / "config.json")
    rows = load_jsonl(results / "episodes.jsonl")
    level = typical_level(rows, learned, agent_seed) if level is None else level
    index = level - protocol.eval_seed_base
    pools = player_pools(protocol)
    n_players = len(pools["test"])

    def logged(condition, seed):
        return next(r for r in rows if r["condition"] == condition and r["agent_seed"] == seed
                    and r["seed"] == level)

    def player():
        return players_for(pools, "test")[index % n_players]

    agent = DQNAgent.load(str(results / "policies" / f"{learned}_seed_{agent_seed}.pt"),
                          expected_actions=game.ChaserEnemy.ACTIONS)
    panels = [
        Panel(f"Learned chaser: {learned}, policy seed {agent_seed}", LEARNED_COLOR, FrozenPolicy(agent),
              make_env(config, protocol, learned), level, player(), index // n_players,
              logged(learned, agent_seed)),
        Panel("Scripted chaser: the rules the game shipped with", SCRIPTED_COLOR, game.ScriptedChaser(),
              make_env(config, protocol, "scripted"), level, player(), index // n_players,
              logged("scripted", None)),
    ]
    means = json.loads((results / "comparisons.json").read_text(encoding="utf-8"))
    means = {c: d["mean"] for c, d in means["metrics"]["sim_seconds"]["conditions"].items()}
    profile = panels[0].player.profile
    captions = [
        f"Same test player ({profile.player_id}), same level (world seed {level:,}), same player "
        f"randomness: evaluation episode {index} of 4.10, replayed and checked against the log.",
        f"Across all 4.10 test episodes players survive {means[learned]:.1f} s against {learned} "
        f"and {means['scripted']:.1f} s against the scripted chaser (60 s cap).",
    ]
    return game, panels, captions


class Stage:
    """Draws both panels, their status lines and the caption onto one canvas."""

    def __init__(self, game, scale=SCALE):
        self.game = game
        pg = game.pygame
        self.pw, self.ph = int(game.WIDTH * scale), int(game.HEIGHT * scale)
        self.size = (2 * self.pw + GUTTER, HEADER + self.ph + FOOTER)
        self.canvas = pg.Surface(self.size)
        self.world = pg.Surface((game.WIDTH, game.HEIGHT))
        state = random.getstate()
        self.background = game.ParallaxBackground()
        random.setstate(state)
        self.title_font = pg.font.Font(None, 28)
        self.font = pg.font.Font(None, 24)
        self.small = pg.font.Font(None, 21)
        self.big = pg.font.Font(None, 44)

    def draw_world(self, sim):
        g, pg, surf = self.game, self.game.pygame, self.world
        cam_x, t = sim.camera.get_x(), sim.game_time
        state = random.getstate()
        try:
            self.background.draw(surf, cam_x, t, t)
            offset = (cam_x * 0.3) % 50
            for x in range(-50, g.WIDTH + 50, 50):
                pg.draw.line(surf, g.DARK_GRID, (int(x - offset), 0), (int(x - offset), g.HEIGHT))
            for y in range(0, g.HEIGHT, 50):
                pg.draw.line(surf, g.DARK_GRID, (0, y), (g.WIDTH, y))
            sim.world.draw(surf, cam_x, t)
            for thing in (sim.enemy, sim.cyber_gun, sim.heli_bomber):
                if thing is not None:
                    thing.draw(surf, cam_x, t)
            sim.player.draw(surf, cam_x, t)
        finally:
            random.setstate(state)
        return pg.transform.smoothscale(surf, (self.pw, self.ph))

    def frame(self, panels, captions, finals):
        pg, c = self.game.pygame, self.canvas
        c.fill(BACKDROP)
        for i, panel in enumerate(panels):
            x = i * (self.pw + GUTTER)
            sim = panel.env.sim
            if panel.image is None or not panel.done:
                panel.image = self.draw_world(sim)
            c.blit(panel.image, (x, HEADER))
            pg.draw.rect(c, panel.color, (x, HEADER - 3, self.pw, 3))
            c.blit(self.title_font.render(panel.title, True, panel.color), (x + 10, 10))
            status = (f"{sim.game_time:5.1f} s    player HP {max(0, int(sim.player.health))}/"
                      f"{sim.player.max_health}    chaser hits {sim.enemy.contact_count}")
            c.blit(self.font.render(status, True, INK), (x + 10, 36))
            final = finals[i]
            if panel.done or final is not None:
                if panel.done:
                    shade = pg.Surface((self.pw, self.ph), pg.SRCALPHA)
                    shade.fill((0, 0, 0, 150))
                    c.blit(shade, (x, HEADER))
                s = panel.logged
                if panel.done:
                    text = (f"caught at {s['sim_seconds']:.1f} s" if s["player_died"]
                            else f"player survives the {s['sim_seconds']:.0f} s cap")
                    label = self.big.render(text, True, INK)
                    c.blit(label, label.get_rect(center=(x + self.pw // 2, HEADER + self.ph // 2)))
                else:
                    text = (f"(this player is caught at {s['sim_seconds']:.1f} s)" if s["player_died"]
                            else f"(this player goes on to survive the {s['sim_seconds']:.0f} s cap)")
                    label = self.font.render(text, True, INK)
                    c.blit(label, label.get_rect(center=(x + self.pw // 2, HEADER + self.ph - 18)))
        for j, line in enumerate(captions):
            c.blit(self.small.render(line, True, MUTED), (10, HEADER + self.ph + 10 + 22 * j))
        return c


def frames(game, panels, captions, full=False, every=1):
    """Yield canvases: both panels in lockstep, then a held final frame."""
    stage = Stage(game)
    for p in panels:
        p.reset()
    finals = [None, None]
    tick = 0
    while not all(p.done for p in panels):
        for p in panels:
            p.step()
        if not full and any(p.done for p in panels):
            # Stop with the first capture, and say how the other episode ends.
            finals = [None if p.done else p.logged for p in panels]
            break
        if tick % every == 0:
            yield stage.frame(panels, captions, finals)
        tick += 1
    for _ in range(int(HOLD_SECONDS * DECISIONS_PER_SECOND / every)):
        yield stage.frame(panels, captions, finals)
    # A panel stopped early was checked in the headless pass; every panel that
    # finished here is checked again, now that it has been drawn.
    for p in panels:
        if p.done:
            p.check("after drawing")


def headless_check(panels):
    for p in panels:
        p.reset()
        while not p.done:
            p.step()
        p.check("played headless")


def _to_pil(game, canvas):
    from PIL import Image
    return Image.frombytes("RGB", canvas.get_size(), game.pygame.image.tobytes(canvas, "RGB"))


def write_file(game, panels, captions, out, full=False, every=1):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fps = DECISIONS_PER_SECOND / every
    if out.suffix.lower() == ".mp4":
        try:
            import imageio_ffmpeg
        except ImportError:
            raise SystemExit("writing .mp4 needs imageio-ffmpeg (pip install imageio-ffmpeg); "
                             ".gif and .webp need nothing extra") from None
        writer = None
        for canvas in frames(game, panels, captions, full, every):
            if writer is None:
                writer = imageio_ffmpeg.write_frames(str(out), canvas.get_size(), fps=fps,
                                                     macro_block_size=1, quality=8)
                writer.send(None)
            writer.send(game.pygame.image.tobytes(canvas, "RGB"))
        writer.close()
        return out
    from PIL import Image
    if out.suffix.lower() == ".webp":
        # Lossy WebP wants full-colour frames; a palette first only adds banding.
        images = [_to_pil(game, canvas) for canvas in frames(game, panels, captions, full, every)]
        options = {"lossless": False, "quality": 70, "method": 4}
    else:
        images = [_to_pil(game, canvas).quantize(colors=128, method=Image.Quantize.FASTOCTREE)
                  for canvas in frames(game, panels, captions, full, every)]
        options = {"optimize": False}
    images[0].save(out, save_all=True, append_images=images[1:], duration=int(1000 / fps), loop=0, **options)
    return out


def play_window(game, panels, captions, full=False, speed=1.0):
    pg = game.pygame
    pg.display.quit()
    if os.environ.get("SDL_VIDEODRIVER") == "dummy":
        del os.environ["SDL_VIDEODRIVER"]         # phantom.headless chose it; a window needs a real one
    pg.display.init()
    stage_size = Stage(game).size
    screen = pg.display.set_mode(stage_size)
    pg.display.set_caption("Phantom Chase: learned vs scripted chaser")
    clock = pg.time.Clock()
    for canvas in frames(game, panels, captions, full):
        for event in pg.event.get():
            if event.type == pg.QUIT or (event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE):
                return
        screen.blit(canvas, (0, 0))
        pg.display.flip()
        clock.tick(DECISIONS_PER_SECOND * speed)


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--results", default=str(RESULTS))
    ap.add_argument("--level", type=int, help="world seed of a 4.10 evaluation episode (default: a typical one)")
    ap.add_argument("--agent-seed", type=int, default=0)
    ap.add_argument("--out", help=".gif, .webp or .mp4; omit to play in a window")
    ap.add_argument("--full", action="store_true", help="play both episodes to the end")
    ap.add_argument("--every", type=int, default=1, help="keep every Nth decision as a frame (files only)")
    ap.add_argument("--speed", type=float, default=1.0, help="playback speed in the window")
    args = ap.parse_args(argv)

    game, panels, captions = build(args.results, args.level, args.agent_seed)
    headless_check(panels)
    for p in panels:
        s = p.logged
        print(f"  {p.title}: {s['sim_seconds']:.1f} s, player {'caught' if s['player_died'] else 'survived'} "
              f"(matches the log)")
    if args.out:
        path = write_file(game, panels, captions, args.out, args.full, args.every)
        print(f"wrote {path} ({path.stat().st_size / 1e6:.1f} MB)")
    else:
        play_window(game, panels, captions, args.full, args.speed)


if __name__ == "__main__":
    _main()
