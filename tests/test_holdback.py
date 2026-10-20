"""Full speed with nothing held, Holdback to ease down to run speed, and no speed change a snap.

The runner used to run at the street's pace and sprint at SPRINT_MULT while Right was
held, jumping between the two in one frame.  Now full speed is the default, Holdback
(K_LEFT, which the player's bindings map onto) eases it down to run speed, and the speed
power-up eases in and out the same way.
"""

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, Keys, NullParticles
from phantom.runner import make_sim
from phantom.seeding import set_seed

pg = game.pygame
F = game.FULL_SPEED_MULT
DOWN = round(game.HOLDBACK_EASE_DOWN_S * 60)
UP = round(game.HOLDBACK_EASE_UP_S * 60)


# ---- in a real run, on the flat street of the opening ----------------------------------

def _sim():
    set_seed(0)
    return make_sim().reset()


def _run(sim, n, *held):
    for _ in range(n):
        sim.step(1 / 60, Keys(held))
    return sim.player


def test_it_runs_at_full_speed_with_nothing_held():
    p = _run(_sim(), 60)
    assert p.on_ground
    assert p.vx == pytest.approx(p.scroll_speed * F)


def test_right_does_nothing_now():
    plain, right = _run(_sim(), 60), _run(_sim(), 60, pg.K_RIGHT)
    assert right.vx == plain.vx
    assert right.world_x == plain.world_x
    assert _run(_sim(), 60, pg.K_d).world_x == plain.world_x


def test_holding_back_eases_down_to_run_speed():
    sim = _sim()
    p = _run(sim, 60)
    _run(sim, DOWN // 2, pg.K_LEFT)
    assert p.scroll_speed < p.vx < p.scroll_speed * F            # on its way, not there
    _run(sim, DOWN - DOWN // 2, pg.K_LEFT)
    assert p.vx == pytest.approx(p.scroll_speed)
    assert p.holdback == pytest.approx(1.0)
    _run(sim, 30, pg.K_LEFT)
    assert p.vx == pytest.approx(p.scroll_speed)                 # and stays there


def test_letting_go_eases_back_up():
    sim = _sim()
    p = _run(sim, 60, pg.K_LEFT)
    assert p.vx == pytest.approx(p.scroll_speed)
    _run(sim, UP // 2)
    assert p.scroll_speed < p.vx < p.scroll_speed * F
    _run(sim, UP - UP // 2)
    assert p.vx == pytest.approx(p.scroll_speed * F)
    assert p.holdback == pytest.approx(0.0)


def test_smoothstep_is_the_eased_curve_and_clamped():
    assert game.smoothstep(0.0) == 0.0 and game.smoothstep(1.0) == 1.0
    assert game.smoothstep(0.5) == pytest.approx(0.5)
    assert game.smoothstep(0.25) == pytest.approx(3 * 0.25 ** 2 - 2 * 0.25 ** 3)
    assert game.smoothstep(-1.0) == 0.0 and game.smoothstep(2.0) == 1.0


# ---- the runner alone on a flat floor, where every frame is known -------------------------

FLOOR = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]


class Runner:
    """The run's own Player on an endless flat floor, its difficulty set by the test."""

    def __init__(self, owned=None, difficulty=0.0):
        set_seed(0)
        self.p = make_sim(owned).reset().player
        self.p.y = game.GROUND_Y
        self.difficulty = difficulty
        self.particles, self.sound = NullParticles(), CountingSound()
        self.vx, self.holdback, self.boost, self.scroll, self.winded = [], [], [], [], []
        self.burst, self.easing = [], []     # a dash or charge under way; easing out of one
        self.step()                                          # onto the floor

    def step(self, *held):
        p = self.p
        p.update(Keys(held), FLOOR, self.difficulty, 1 / 60, self.particles, self.sound)
        self.vx.append(p.vx); self.scroll.append(p.scroll_speed)
        self.holdback.append(p.holdback); self.boost.append(p.boost)
        self.winded.append(getattr(p, 'windedness', 0.0))
        self.burst.append('dash' if p.dash_timer > 0 else 'charge' if p.breakthrough_timer > 0 else None)
        self.easing.append('dash' if p.dash_ease > 0 else
                           'charge' if getattr(p, 'breakthrough_ease', 0) > 0 else None)
        return p

    def run(self, n, *held):
        for _ in range(n):
            self.step(*held)
        return self.p


def _ease_bounds(difficulty):
    """The most each ease may change vx in one frame, from the constants.

    smoothstep's steepest slope is 1.5, so one frame of an ease moving its amount by
    `step` changes its factor by at most 1.5 * step of the factor's range.
    """
    top_street = game.BASE_SCROLL_SPEED * game.speed_factor(difficulty)
    holdback = 1.5 * top_street * game.SPEED_BOOST_MULT * (F - 1) / (game.HOLDBACK_EASE_DOWN_S * 60)
    boost = 1.5 * top_street * F * (game.SPEED_BOOST_MULT - 1) / (game.SPEED_BOOST_EASE_S * 60)
    return holdback, boost


def test_no_speed_change_is_a_snap():
    """Holdback in and out, a speed power-up starting and ending, Holdback pressed while it
    eases, a difficulty step, a tired dash's winded spell and recovery, and the end of a
    Breakthrough charge: no frame moves vx by more than the eases themselves allow.  Only
    a dash's or a charge's own burst is a jump, and that is what it is for.
    Before, Right and the power-up switched speed in one frame (1.75 and 2.6 px a frame),
    and the winded spell and the charge ended in one."""
    r = Runner({'dash': 1}, difficulty=2.99)
    hb_bound, boost_bound = _ease_bounds(4.0)
    r.run(30)
    r.run(40, pg.K_LEFT)                                     # holdback in
    r.run(40)                                                # ...and out
    r.p.speed_boost_timer = game.SPEED_BOOST_FRAMES          # a speed power-up starts
    r.run(60)
    r.run(40, pg.K_LEFT); r.run(40)                          # holdback during it
    r.p.speed_boost_timer = 40                               # ...it is nearly over
    r.run(100)                                               # ...and ends
    r.p.speed_boost_timer = game.SPEED_BOOST_FRAMES
    r.run(5); r.run(40, pg.K_LEFT)                           # holdback while the boost eases in
    r.p.speed_boost_timer = 5
    r.run(40); r.run(40, pg.K_LEFT)                          # ...and as it eases out
    levels = (2.99, 3.0, 3.01, 3.02, 3.5, 4.0)
    for d in levels[1:]:                                     # a difficulty step mid-ease
        r.difficulty = d
        r.run(3, pg.K_LEFT)
    r.run(30)
    r.p.dash_fatigue, r.p._since_ready = 1, 1                # a tired dash...
    r.step(pg.K_LSHIFT)
    r.run(120)                                               # ...winded, and back up
    assert any(w == 1.0 for w in r.winded) or not hasattr(r.p, 'windedness')
    r.step(pg.K_b)                                           # a Breakthrough charge
    r.run(60)
    street = game.BASE_SCROLL_SPEED
    difficulty_step = street * F * game.SPEED_BOOST_MULT * max(
        game.speed_factor(b) - game.speed_factor(a) for a, b in zip(levels, levels[1:]))
    # Out of a burst over N frames, k = (e / (N + 1))^2 of the way back each frame: the
    # largest single step is the first, 1 - ((N - 1) / (N + 1))^2 of the burst's margin
    # over what the runner is easing to (at least a winded runner for a dash, at least
    # the street for a charge).
    n = game.DASH_EASE_FRAMES
    first = 1 - ((n - 1) / (n + 1)) ** 2
    margin = {'dash': game.DASH_SPEED_MULT - game.DASH_WINDED_SPEED,
              'charge': game.BREAKTHROUGH_SPEED_MULT - 1}

    worst = 0.0
    for i in range(1, len(r.vx)):
        if r.burst[i]:
            continue                                         # a burst is meant to be one
        scroll = max(r.scroll[i], r.scroll[i - 1])
        allowed = difficulty_step
        if r.holdback[i] != r.holdback[i - 1]:
            allowed += hb_bound
        if r.boost[i] != r.boost[i - 1]:
            allowed += boost_bound
        if r.winded[i] != r.winded[i - 1]:
            allowed += 1.5 * scroll * F * (1 - game.DASH_WINDED_SPEED) / (game.DASH_WINDED_EASE_S * 60)
        kind = r.burst[i - 1] or r.easing[i - 1] or r.easing[i]
        if kind:
            allowed += first * scroll * margin[kind]
        jump = abs(r.vx[i] - r.vx[i - 1])
        assert jump <= allowed + 1e-9, (i, r.vx[i - 1], r.vx[i], allowed)
        if not kind:
            worst = max(worst, jump)
    assert worst > 0                                         # the speed did change
    assert worst < street * (F - 1) / 2                      # under half the old snap at the slowest street
    # every amount reached both ends: the eases ran their course
    assert max(r.holdback) == pytest.approx(1.0) and min(r.holdback[1:]) == 0.0
    assert max(r.boost) == pytest.approx(1.0) and r.boost[-1] == 0.0
    assert 'charge' in r.burst and 'charge' in r.easing     # the charge happened, and eased out


def test_the_speed_power_up_eases_in_and_out():
    r = Runner()
    r.run(10)
    full = r.p.vx
    r.p.speed_boost_timer = game.SPEED_BOOST_FRAMES
    frames = round(game.SPEED_BOOST_EASE_S * 60)
    r.run(frames // 2)
    assert full < r.p.vx < full * game.SPEED_BOOST_MULT
    r.run(frames - frames // 2)
    assert r.p.vx == pytest.approx(full * game.SPEED_BOOST_MULT)
    r.p.speed_boost_timer = 1
    r.run(1 + frames // 2)
    assert full < r.p.vx < full * game.SPEED_BOOST_MULT
    r.run(frames)
    assert r.p.vx == pytest.approx(full)


def _jump_landing(*held):
    r = Runner()
    r.run(30)
    take_off = r.p.world_x
    r.step(pg.K_SPACE, *held)
    assert not r.p.on_ground
    while not r.p.on_ground:
        r.step(pg.K_SPACE, *held)
    return r.p.world_x - take_off


def test_holdback_works_in_the_air():
    full, held = _jump_landing(), _jump_landing(pg.K_LEFT)
    assert full - held >= 40, (full, held)


def test_a_dash_ignores_holdback_and_hands_back_to_it():
    def dash(*held):
        r = Runner({'dash': 1})
        r.run(60, *held)                                     # fully held back, or not
        before = r.p.holdback
        start = len(r.vx)
        r.step(pg.K_LSHIFT, *held)
        while r.p.dash_timer > 0:
            assert r.p.holdback == before                    # held where it was
            r.step(*held)
        dash_vx = r.vx[start:]                               # the frames the dash set
        r.run(60, *held)
        return r, dash_vx

    held, held_dash = dash(pg.K_LEFT)
    plain, plain_dash = dash()
    assert len(held_dash) == game.DASH_DURATION
    assert held_dash == plain_dash
    assert held.p.vx == pytest.approx(held.p.scroll_speed)            # back to run speed
    assert plain.p.vx == pytest.approx(plain.p.scroll_speed * F)      # ...or full speed


def test_a_dash_mid_ease_freezes_holdback_and_resumes_without_a_snap():
    r = Runner({'dash': 1})
    r.run(30)
    r.run(DOWN // 2, pg.K_LEFT)
    mid = r.p.holdback
    assert 0 < mid < 1
    r.step(pg.K_LSHIFT, pg.K_LEFT)
    while r.p.dash_timer > 0:
        assert r.p.holdback == mid
        r.step(pg.K_LEFT)
    r.run(60, pg.K_LEFT)
    assert r.p.vx == pytest.approx(r.p.scroll_speed)


def test_hover_keys_to_full_speed():
    """The hover cycle runs one for one up to full speed, as it did up to a sprint."""
    full = game.BASE_SCROLL_SPEED * F
    assert game.hover_px(full) == pytest.approx(full)
    assert game.hover_px(full * 1.2) < full * 1.2


def test_nothing_still_names_sprint_mult():
    from phantom_chase import tuning
    assert not hasattr(tuning, 'SPRINT_MULT')
    assert not hasattr(game, 'SPRINT_MULT')


# ---- the power-up's look follows its speed out -------------------------------------------

def _drawn(boost, timer=0):
    """The runner drawn alone on black, *boost* eased in, *timer* frames of power-up left."""
    p = game.Player(400, 500)
    p.on_ground, p.boost, p.speed_boost_timer = True, boost, timer
    surface = pg.Surface((game.WIDTH, game.HEIGHT))
    surface.fill((0, 0, 0))
    game.VFX_RNG.seed(1)
    p.draw(surface, 0, 1.0)
    return surface


def _yellow_left_of_the_runner(surface):
    """The speed streaks: yellow pixels behind the sprite (x 364 on is the bot itself)."""
    return sum(1 for x in range(320, 362) for y in range(420, 510)
               if (c := surface.get_at((x, y))).r > 100 and c.g > 100 and c.b < 60)


def _mean_red(surface):
    """The hull's red: 0 in cyan, full in the power-up's yellow (away from the streaks)."""
    px = [surface.get_at((x, y)).r for x in range(390, 436) for y in range(420, 505)]
    return sum(px) / len(px)


def test_the_streaks_last_as_long_as_the_speed():
    """They went with the timer, while the speed took SPEED_BOOST_EASE_S more to ease down."""
    assert _yellow_left_of_the_runner(_drawn(1.0, timer=0)) > 0
    assert _yellow_left_of_the_runner(_drawn(0.0)) == 0


def test_the_tint_fades_with_the_speed():
    off, half, on = (_mean_red(_drawn(b)) for b in (0.0, 0.5, 1.0))
    assert off < half < on
