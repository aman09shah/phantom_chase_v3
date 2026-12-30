"""The chase and the HUNT, measured and pictured side by side, into docs/chase-vs-hunt.md (CHECKLIST #66).

    python tools/compare_modes.py                 the numbers, written into the sheet (about a minute)
    python tools/compare_modes.py --pictures      the matched pictures as well
    python tools/compare_modes.py --dry           print the numbers and write nothing

Each number is a range: the lowest and the highest mean of several scripted players, because who is
playing moves some of them more than the mode does.  They say how the two differ, never which is fun.
"""

import argparse
import os
import random
import statistics as st
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
SHEET, PICTURES = os.path.join(ROOT, 'docs', 'chase-vs-hunt.md'), os.path.join(ROOT, 'docs', 'chase-vs-hunt')
BEGIN, END = '<!-- numbers: written by tools/compare_modes.py -->', '<!-- /numbers -->'
PLAYERS = {'chase': ('cautious', 'dasher', 'gunner', 'hopper'), 'hunt': ('mash', 'dasher', 'lit', 'hunter')}
KIT = {'double_jump': 1, 'dash': 2, 'shoot': 1}         # the chase's droid, as a player a few runs in has it
SEEDS, SECONDS = (1, 2, 3), 70

# (what play() calls it, what the sheet calls it, how it is written)
NUMBERS = (
    ('droid_pace', "Droid's speed, px a frame", '{:.1f}'),
    ('phantom_pace', "Phantom's speed, px a frame", '{:.1f}'),
    ('gap', "Usual gap between them, px", '{:.0f}'),
    ('together', "Time both are on the screen", '{:.0%}'),
    ('air', "Time the droid is in the air", '{:.0%}'),
    ('dashes', "Droid's dashes a minute", '{:.0f}'),
    ('hits', "Phantom's hits a minute", '{:.1f}'),
    ('staggers', "Phantom staggered by something else, a minute", '{:.1f}'),
    ('helpless', "Time the one you play cannot act", '{:.0%}'),
    ('things', "Walls, spikes, gates and pads a minute", '{:.0f}'),
    ('city', "Laser gates, Cyber Gun shots and bombs met, a minute", '{:.1f}'),
    ('quiet', "Longest quiet spell between them, seconds", '{:.0f}'),
)


class Played:
    """One mode, run as the game runs it, by a scripted player, with no display."""

    def __init__(self, mode, who, seed):
        from phantom.headless import game
        folder = tempfile.mkdtemp()
        game.SAVE_FILE, game.RUNS_FILE = os.path.join(folder, 'save.json'), os.path.join(folder, 'runs.jsonl')
        self.clock = [0.0]
        game.pygame.time.get_ticks = lambda: self.clock[0]
        self.pa, self.mode, self.frames = game, mode, 0
        random.seed(seed)
        if mode == 'hunt':
            from phantom.players.hunters import Hunter
            from phantom_chase import hunt_game
            self.g = g = hunt_game.build_hunt(game)()
            g.match_seed = seed
            g.start_round()
            g.vs, you = hunt_game.PLAYING, Hunter(who, seed)
            g.seat_keys = lambda people_only=False: [you(g.sim), None if people_only else g.sim.rules.keys(g.sim)]
            self.playing = lambda: g.vs == hunt_game.PLAYING
        else:
            from phantom.players.archetypes import make_player
            self.g = g = game.Game()
            g.loadout.update(KIT)
            g.stats['runs'] = 100                       # past a newcomer's first runs, whose Phantom is eased
            g.start_game(ranked=False)
            g.state, you = game.STATE_PLAYING, make_player(who, seed)
            g.input.game_keys = lambda pressed: you(g.sim, self.frames)
            self.playing = lambda: g.state == game.STATE_PLAYING

    def step(self):
        self.clock[0] += 1000 / 60
        self.frames += 1
        self.g.update(1 / 60)

    @property
    def droid(self):
        return self.g.sim.seats[1].player if self.mode == 'hunt' else self.g.sim.player

    @property
    def phantom(self):
        return self.g.sim.enemy


def play(job):
    mode, who, seed = job
    run, n, seen, was, last, body = Played(mode, who, seed), Counter(), {}, {}, 0, None
    its, yours, gaps, quiet, city = [], [], [], 0, {}
    while run.playing() and run.frames < SECONDS * 60:
        run.step()
        sim, p, e = run.g.sim, run.droid, run.phantom
        if p is not body:
            body, was = p, {}
        now = dict(dashes=p.dash_timer > 0, stag=e.stunned > 0,
                   act=e.current_ability is not None or e.telegraph is not None or e.shot_charge > 0 or e.pounce_tell > 0)
        hit = bool(was) and p.health < was['health'] and str(p.last_hurt_by).startswith('phantom')
        n['hits'] += hit
        n['staggers'] += now['stag'] and not was.get('stag') and not hit
        n['air'] += not p.on_ground
        for k in ('dashes',):
            n[k] += now[k] and not was.get(k)
        if hit or (now['act'] and not was.get('act')) or (now['stag'] and not was.get('stag')):
            quiet, last = max(quiet, run.frames - last), run.frames
        was = dict(now, health=p.health)
        w = sim.world
        for thing in (*w.obstacles, *w.lasers, *w.pads):
            if id(thing) not in seen and abs(thing.x - p.world_x) < 640:
                seen[id(thing)] = thing                 # held, or a new one could be given its id
        for thing in (*(g for g in w.lasers if abs(g.x - p.world_x) < 640), *sim.cyber_gun.projectiles, *sim.heli_bomber.bombs):
            city[id(thing)] = thing                     # all of it that is met: in the HUNT there was none until 30 Dec
        both = all(0 < b.world_x - sim.camera.x < run.pa.WIDTH for b in (p, e))
        n['together'] += both
        n['helpless'] += mode == 'hunt' and e.stunned > 0
        its.append(p.vx), yours.append(e.vx), gaps.append(p.world_x - e.world_x)
    mins = run.frames / 3600
    return dict(droid_pace=st.mean(its), phantom_pace=st.mean(yours), gap=st.median(gaps), city=len(city) / mins,
                together=n['together'] / run.frames, helpless=n['helpless'] / run.frames, air=n['air'] / run.frames, things=len(seen) / mins,
                quiet=max(quiet, run.frames - last) / 60, **{k: n[k] / mins for k in ('dashes', 'hits', 'staggers')})


def measure(workers):
    jobs = [(mode, who, seed) for mode in PLAYERS for who in PLAYERS[mode] for seed in SEEDS]
    with ProcessPoolExecutor(min(workers, 8)) as pool:
        done = dict(zip(jobs, pool.map(play, jobs)))
    out = {}
    for mode in PLAYERS:
        each = [{k: st.mean(done[mode, who, s][k] for s in SEEDS) for k, _, _ in NUMBERS} for who in PLAYERS[mode]]
        out[mode] = {k: (min(e[k] for e in each), max(e[k] for e in each)) for k, _, _ in NUMBERS}
    return out


def span(form, low, high):
    a, b = form.format(low), form.format(high)
    return a if a == b else f"{a} to {b}"


def table(got):
    rows = ["| | Chase | Hunt |", "|---|---|---|"]
    rows += [f"| {name} | {span(form, *got['chase'][k])} | {span(form, *got['hunt'][k])} |" for k, name, form in NUMBERS]
    return '\n'.join(rows)


def write_numbers(words):
    raw = open(SHEET, 'rb').read().decode('utf8')
    s = raw.replace('\r\n', '\n')
    head, rest = s.split(BEGIN)
    s = head + BEGIN + '\n' + words + '\n' + END + rest.split(END)[1]
    open(SHEET, 'wb').write((s.replace('\n', '\r\n') if '\r\n' in raw else s).encode('utf8'))


# ---- the pictures: the same kind of moment in each, a still and the frames around it ---------------------
def _moments(run, was):
    """What this frame begins, by the sheet's name for it."""
    p, e, sim = run.droid, run.phantom, run.g.sim
    out = {'running': p.on_ground and e.stunned <= 0 and abs(p.y - e.y) < 5 and 60 < p.world_x - e.world_x < 420 and p.invincible <= 0
           and run.frames > 300,
           'jump': not p.on_ground and p.vy < -8 and p.world_x - e.world_x < 500,
           'hit': bool(was) and was[0] is p and p.health < was[1] and p.last_hurt_by == 'phantom',
           'dodge': e.stunned > 0 and not (was and was[2]) and p.dash_timer > 0,
           'trick': e.current_ability == 'rage' and e.stunned <= 0 and 60 < p.world_x - e.world_x < 420,
           'end': not run.playing()}
    return {k for k, v in out.items() if v}, (p, p.health, e.stunned > 0)


MOMENTS = ('running', 'jump', 'hit', 'dodge', 'trick', 'end')
BEFORE, AFTER, EVERY = 12, 24, 4


def pictures(mode):
    """Every moment of one mode, as files in PICTURES, from as many runs as it takes: the ones never met."""
    found = {}
    for who, seed in ((who, seed) for seed in range(4, 9) for who in PLAYERS[mode][::-1]):
        if len(found) == len(MOMENTS):
            break
        _picture(mode, who, seed, found)
    return mode, sorted(set(MOMENTS) - set(found))


def _picture(mode, who, seed, found):
    """One run's: a still of each moment not yet *found*, and the strip of frames around it."""
    run, was, going, tape = Played(mode, who, seed), (), {}, []
    pg, tail = run.pa.pygame, 0
    while (len(found) < len(MOMENTS) or going) and run.frames < 60 * 240 and tail < 150:
        run.step()
        tail += not run.playing()
        names, was = _moments(run, was)
        near = any(k not in found for k in names) or going or run.frames % EVERY == 0
        if near:
            run.g.draw()
        if run.frames % EVERY == 0:
            tape = (tape + [pg.transform.smoothscale(run.pa.screen, (480, 270)).copy()])[-(BEFORE // EVERY):]
            for name in list(going):
                going[name].append(tape[-1])
                if len(going[name]) >= (BEFORE + AFTER) // EVERY:
                    strip = pg.Surface((3 * 484, 3 * 274))
                    for i, frame in enumerate(going.pop(name)):
                        strip.blit(frame, (i % 3 * 484, i // 3 * 274))
                    pg.image.save(strip, os.path.join(PICTURES, f'{name}-{mode}-frames.jpg'))
        for name in names:
            if name not in found and (name != 'end' or tail == 140):
                found[name] = True
                pg.image.save(pg.transform.smoothscale(run.pa.screen, (960, 540)), os.path.join(PICTURES, f'{name}-{mode}.jpg'))
                if name != 'end':
                    going[name] = list(tape)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--pictures', action='store_true')
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--workers', type=int, default=8)
    a = ap.parse_args()
    words = table(measure(a.workers))
    print(words)
    if a.dry:
        return
    write_numbers(words)
    if a.pictures:
        os.makedirs(PICTURES, exist_ok=True)
        with ProcessPoolExecutor(2) as pool:
            for mode, missing in pool.map(pictures, PLAYERS):
                print(mode, 'pictured' + (f", never met: {missing}" if missing else ''))


if __name__ == '__main__':
    main()
