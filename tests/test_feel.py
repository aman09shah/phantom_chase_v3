"""Feel: the world holds for a beat when something lands, and a death is a moment, not a cut."""

import itertools

import pytest

from phantom.headless import game

pg = game.pygame
STEP = game.Game.STEP


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.start_game()
    shell.sim.game_time = 20.0
    shell.update(STEP)
    return shell


def _frames(g, n):
    for _ in range(n):
        g.advance(STEP)


def test_a_hit_holds_the_world_still_for_a_beat(g):
    g.player.invincible = 0
    g.player.health -= 1                     # as if hit this frame
    g._hitstop = game.HITSTOP_HURT
    t = g.game_time
    _frames(g, game.HITSTOP_HURT)
    assert g.game_time == t                  # held
    _frames(g, 1)
    assert g.game_time > t                   # and moving again


def test_hits_stuns_and_perfect_dashes_each_set_one(g):
    before = g.player.health
    g.player.invincible = 0
    g.enemy.world_x, g.enemy.y, g.enemy.stunned, g.enemy.attack_cooldown = g.player.world_x, g.player.y, 0, 0
    g.update(STEP)
    assert g.player.health < before and g._hitstop == game.HITSTOP_HURT
    g._hitstop = 0
    g.enemy.stunned = 0
    shot = game.Fireball(g.enemy.world_x, g.enemy.y - g.enemy.height // 2, 1, True)
    g.player.fireballs.append(shot)
    g.update(STEP)
    assert g._hitstop == game.HITSTOP_STUN


def test_a_death_is_a_moment_before_the_card(g):
    g.player.health = 0
    g.update(STEP)
    assert g.state == game.STATE_GAME_OVER and g._dying == game.DEATH_MOMENT_FRAMES
    assert g._death_word
    g.draw()
    assert not hasattr(g, "_gameover_buttons")          # the card is not up yet
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_r, mod=0, unicode="r", scancode=0))
    assert g.state == game.STATE_GAME_OVER               # no accidental retry
    _frames(g, game.DEATH_MOMENT_FRAMES)
    g.draw()
    assert g._gameover_buttons
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_r, mod=0, unicode="r", scancode=0))
    assert g.state == game.STATE_PLAYING


def test_the_continue_countdown_waits_for_the_moment(g):
    g.revives = 1
    g.player.health = 0
    g.update(STEP)
    assert g.state == game.STATE_CONTINUE
    timer = g.continue_timer
    _frames(g, game.DEATH_MOMENT_FRAMES)
    assert g.continue_timer == timer
    _frames(g, 30)
    assert g.continue_timer < timer


@pytest.mark.parametrize("cause, word", [("phantom", "CAUGHT"), ("pit", "FELL"), ("spikes", "SPIKED"),
                                         (None, "DOWN")])
def test_the_word_says_how(g, cause, word):
    g.player.last_hurt_by = cause
    g.player.health = 0
    g.update(STEP)
    assert g._death_word == word


@pytest.mark.parametrize("cause, phrase", [("phantom", "Caught by the Phantom"),
                                           ("cyber_gun", "Shot down by the Cyber Gun"),
                                           ("pit", "Fell into the gap"),
                                           (None, "The run ended")])
def test_the_card_says_what_ended_the_run(g, cause, phrase):
    # The word is gone by the time the card is up, so the card carries the cause itself,
    # with where the run ended and how long it lasted.
    g.player.last_hurt_by = cause
    g.player.health = 0
    g.update(STEP)
    assert g._death_line.startswith(phrase)
    assert "NEON ROW" in g._death_line              # it never got out of the first district
    assert g._death_line.endswith(f"{int(g.game_time)} s")


@pytest.mark.parametrize("cause", list(game.Game.DEATH_CAUSES) + [None])
def test_the_card_shows_what_ended_the_run_as_its_badge(g, cause):
    """Every cause the card can name has a badge of its own beside the line; an unknown one, none."""
    from phantom_chase import hud
    g.player.last_hurt_by = cause
    g.player.health = 0
    g.update(STEP)
    assert g._death_cause == cause
    if cause is not None:
        assert cause in hud.CAUSES                              # it has a picture
        assert hud.cause_badge(cause, 40).get_size() == (40, 40)


def test_a_new_run_forgets_how_the_last_one_ended(g):
    g.player.last_hurt_by = "spikes"
    g.player.health = 0
    g.update(STEP)
    assert g._death_line and g._death_cause == "spikes"
    g.reset_game()
    assert g._death_line == "" and g._death_cause is None


def test_standing_on_the_ground_reads_as_standing_on_the_ground(g):
    """Cruising along flat ground, the player is grounded every frame, not every other one.

    get_rect truncates y to a whole pixel and a frame of gravity is 0.8 of one, so a
    resting frame used to move the player down without moving its rect: nothing
    overlapped, on_ground was left False, and the next frame accumulated enough to land
    all over again.  The player vibrated a pixel and flipped grounded about fifty times
    a second, which strobed the sprite's pose between 'run' and 'fall' at thirty.  It
    made every character design the game has had look cheap, and it looked like an art
    problem rather than a physics one.
    """
    from phantom_chase.sprites import runner_move

    poses, airborne = [], 0
    for _ in range(600):
        g.advance(STEP)
        p = g.player
        if p.health <= 0:
            break
        if not p.on_ground:
            airborne += 1
        poses.append(runner_move(p, 0.0)[0])
    changes = sum(1 for a, b in itertools.pairwise(poses) if a != b)
    assert changes < len(poses) / 10, f"pose changed {changes} times in {len(poses)} frames"
    assert airborne < len(poses) / 4, f"airborne on {airborne} of {len(poses)} frames"


# ---- the hover cycle at speed ---------------------------------------------------

from phantom.nulls import Keys  # noqa: E402
from phantom.runner import make_sim  # noqa: E402
from phantom_chase.sprites import RUNNER_STRIDE_PX  # noqa: E402


def _cycle_rate(vx):
    """Hover-cycle frames a tick at *vx* px a tick, as the runner advances its own."""
    return game.hover_px(vx) / RUNNER_STRIDE_PX


def test_the_hover_cycle_never_skips_frames_however_fast_the_runner():
    """It was one frame per 12 px travelled: late in a run, boosted and at full speed, the
    runner covered more than that in a tick, and the cycle strobed four times a second."""
    top = (game.BASE_SCROLL_SPEED * (1 + game.SPEED_RAMP_MAX) * game.SPEED_BOOST_MULT
           * game.DASH_SPEED_MULT)
    assert _cycle_rate(top) < 1
    full = game.BASE_SCROLL_SPEED * game.FULL_SPEED_MULT
    assert _cycle_rate(full) == pytest.approx(full / RUNNER_STRIDE_PX)         # unchanged up to full speed


def test_the_hover_cycle_still_quickens_with_speed():
    rates = [_cycle_rate(v) for v in (0.5, 3.5, 5.25, 8, 12, 20, 40)]
    assert all(b > a for a, b in zip(rates, rates[1:]))


def test_the_runner_keeps_its_own_hover_phase():
    sim = make_sim().reset()
    for _ in range(30):                         # on its feet: a landing sets the stride going at its own frame
        sim.step(1 / 60, Keys(set()))
    before = sim.player.hover_phase
    for _ in range(30):
        sim.step(1 / 60, Keys(set()))
    assert sim.player.hover_phase - before == pytest.approx(30 * _cycle_rate(sim.player.vx), rel=0.05)


# ---- a smashed bulkhead lands too ---------------------------------------------------------------

def _smash_during_the_next_step(g):
    step = g.sim.step

    def smashing(dt, keys):
        g.sim._shatter_bulkhead(-1)
        return step(dt, keys)
    g.sim.step = smashing


def test_a_smashed_bulkhead_holds_the_world_for_a_beat(g):
    """Breakthrough was the one thing a runner lands that the world did not hold for."""
    g.update(STEP)
    assert g._hitstop == 0
    _smash_during_the_next_step(g)
    g.update(STEP)
    assert g._hitstop == game.HITSTOP_SMASH
    assert game.HITSTOP_STUN <= game.HITSTOP_SMASH < game.HITSTOP_PERFECT


def test_a_smashed_bulkhead_has_a_sound_of_its_own():
    """It played the sound of the runner being hurt: a win that sounded like a hit taken, and
    counted as one by whoever counts hits by their sound (phantom/nulls.py)."""
    from phantom.runner import make_sim
    sim = make_sim()
    sim.reset()
    sim._shatter_bulkhead(-1)
    assert sim.sound.counts.get('smash') == 1
    assert 'damage' not in sim.sound.counts
