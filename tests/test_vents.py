"""Updraft vents that turn into a downdraft behind the runner who rode one.

Scored 5/10: "bots spend 0.07 s a run in them" -- give them a reason to be used.  Measured before
the change over 32 bot runs: about two vents met a run, the Phantom 130-600 px behind at the
time, and no bot ever rode one -- the few frames counted were a street jump's hold that happened
to start in a column.

A vent ridden -- lifted in for DOWNDRAFT_RIDE_FRAMES or more -- turns as its rider leaves it: for
DOWNDRAFT_FRAMES its draught runs the other way, lifting nobody, and a Phantom in the column (one
following the runner up it, as it does whenever the runner is overhead) is slammed down to the
street and staggered DOWNDRAFT_STAGGER, once a vent -- if it is on the screen, where it is seen.  That is style on the combo
(COMBO_STYLE_DOWNDRAFT) and an event, 'crossfire' = 'vent', said over it as DOWNDRAFT!.  A vent
turns once.  Skipping one stays a choice: the downdraft only pays with the Phantom close enough
to follow you into it, and the ride takes you off the street's line of coins.
"""

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import bots

pg = game.pygame
NONE = Keys()
HOLD = Keys({pg.K_SPACE})


def _street(vent_ahead=60, width=game.UPDRAFT_W):
    """One bare street with a vent *vent_ahead* px past the runner's front, and the Phantom out of it."""
    set_seed(7)
    s = make_sim({**game.STARTER_LOADOUT, **game.SUPER_LOADOUT}).reset()
    s.calendar = False
    w = s.world
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    s.cyber_gun.appear_time = s.heli_bomber.appear_time = float('inf')
    s.game_time = 30.0
    for _ in range(30):
        s.step(1 / 60, NONE)
    p = s.player
    p.invincible = 10 ** 6
    vent = game.Updraft(int(p.world_x + p.width / 2 + vent_ahead + width // 2), game.SKYLINE_TOP - 20, width)
    w.vents.append(vent)
    s.enemy.world_x = p.world_x - 600
    s.enemy.stunned = 10 ** 6                   # out of it until a test puts it somewhere
    return s, vent


def _body(e):
    return pg.Rect(int(e.world_x) - e.width // 2, int(e.y) - e.height, e.width, e.height)


def _through(sim, vent, keys_for=lambda f: HOLD, frames=240):
    """Run on until the runner is out of *vent*, having been in it: the frames it lifted."""
    p = sim.player
    lifted, was_in = 0, False
    for f in range(frames):
        sim.step(1 / 60, keys_for(f))
        lifted += p.lifting
        inside = p.get_rect().colliderect(vent.get_rect())
        if was_in and not inside:
            return lifted
        was_in = was_in or inside
    raise AssertionError("the runner never came out of the vent")


def _in_the_column(sim, vent, y=None):
    """The Phantom in *vent*, part way up it, free to move."""
    e = sim.enemy
    e.world_x, e.y = float(vent.x), float(game.GROUND_Y - 150 if y is None else y)
    e.vy, e.vx, e.stunned, e.knockback, e.active = -4.0, 0.0, 0, 0.0, True
    return e


# ---- the vent turns ----------------------------------------------------------------------------

def test_a_vent_ridden_out_turns_to_a_downdraft():
    sim, vent = _street()
    assert vent.downdraft == 0
    lifted = _through(sim, vent)
    assert lifted >= game.DOWNDRAFT_RIDE_FRAMES, f"the test's ride lifted only {lifted} frames"
    assert vent.downdraft > game.DOWNDRAFT_FRAMES - 3, "ridden out, and the vent went on as before"
    deep = pg.Rect(vent.x - 10, int(game.GROUND_Y) - 50, 20, 50)
    assert vent.lift_for(deep) == 0.0, "turned, it still lifts"


def test_a_jump_through_a_vent_does_not_turn_it():
    """A street jump's hold that starts in a column is not a ride."""
    sim, vent = _street()
    short, so_far = game.DOWNDRAFT_RIDE_FRAMES // 2, [0]

    def hop(_):
        so_far[0] += sim.player.lifting
        return HOLD if so_far[0] < short else NONE
    lifted = _through(sim, vent, hop)
    assert 0 < lifted < game.DOWNDRAFT_RIDE_FRAMES
    assert vent.downdraft == 0 and not vent.spent


def test_the_downdraft_passes_and_the_vent_lifts_again():
    sim, vent = _street()
    _through(sim, vent)
    for _ in range(game.DOWNDRAFT_FRAMES):
        sim.step(1 / 60, NONE)
    deep = pg.Rect(vent.x - 10, int(game.GROUND_Y) - 50, 20, 50)
    assert vent.downdraft == 0 and vent.lift_for(deep) == 1.0


def test_a_vent_turns_once():
    sim, vent = _street()
    _through(sim, vent)
    for _ in range(game.DOWNDRAFT_FRAMES):
        sim.step(1 / 60, NONE)
    p = sim.player
    p.world_x, p.y, p.vy = float(vent.x - vent.width // 2 - p.width), float(game.GROUND_Y), 0.0
    sim.step(1 / 60, NONE)                      # let go, so the hold below is a fresh press
    _through(sim, vent)
    assert vent.downdraft == 0


# ---- what it does to the Phantom -----------------------------------------------------------------

def test_the_phantom_following_you_up_a_turned_vent_is_slammed_down_and_staggered():
    sim, vent = _street()
    p = sim.player
    _through(sim, vent)
    e = _in_the_column(sim, vent)
    combo, stuns = p.combo, e.stun_count
    events = sim.step(1 / 60, NONE)
    assert e.stunned >= game.DOWNDRAFT_STAGGER - 1, "it was in the downdraft and nothing came of it"
    assert e.vy >= game.DOWNDRAFT_SLAM_VY, "staggered in mid-air rather than thrown down"
    assert e.stun_count == stuns + 1 and sim.downdrafts == 1
    assert events['crossfire'] == 'vent'
    assert p.combo == combo + game.COMBO_STYLE_DOWNDRAFT


def test_a_turned_vent_slams_a_phantom_once():
    sim, vent = _street()
    _through(sim, vent)
    e = _in_the_column(sim, vent)
    for _ in range(game.DOWNDRAFT_FRAMES):
        e.world_x = float(vent.x)
        sim.step(1 / 60, NONE)
    assert sim.downdrafts == 1


def test_a_phantom_that_gets_there_after_the_downdraft_climbs_the_vent_as_before():
    sim, vent = _street()
    _through(sim, vent)
    for _ in range(game.DOWNDRAFT_FRAMES):
        sim.step(1 / 60, NONE)
    e = _in_the_column(sim, vent, y=game.GROUND_Y)
    sim.step(1 / 60, NONE)
    assert e.stunned == 0 and sim.downdrafts == 0
    assert vent.lift_for(_body(e)) > 0


def test_a_phantom_in_the_column_off_the_screen_is_not_slammed_where_no_one_sees_it():
    sim, vent = _street()
    _through(sim, vent)
    e = _in_the_column(sim, vent, y=game.GROUND_Y)
    sim.camera.x = e.world_x - e.width // 2 + 1          # its back off the left edge
    sim.camera.follow = lambda *a, **k: None
    sim.step(1 / 60, NONE)
    assert sim.downdrafts == 0 and e.stunned == 0


def test_a_phantom_in_an_untouched_vent_is_left_alone():
    sim, vent = _street()
    e = _in_the_column(sim, vent)
    sim.step(1 / 60, NONE)
    assert e.stunned == 0 and sim.downdrafts == 0


def test_a_phantom_fleeing_a_reversal_is_the_runner_s_to_strike():
    sim, vent = _street()
    _through(sim, vent)
    e = _in_the_column(sim, vent, y=game.GROUND_Y)
    p = sim.player
    e.fleeing, e.hunter, e._hunter_x = 100, p, p.world_x        # as SimCore._reverse leaves it
    e.flee_lead, e.flee_push, e.flee_floor = e.world_x - p.world_x, 0.0, float(game.GROUND_Y)
    sim.step(1 / 60, NONE)
    assert _body(e).colliderect(vent.get_rect()), "the test's Phantom fled out of the column"
    assert sim.downdrafts == 0 and e.stunned == 0


# ---- what is seen --------------------------------------------------------------------------------

def test_the_shell_says_downdraft_over_the_phantom(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = game.Game()
    g.start_game()
    g.state = game.STATE_PLAYING
    events = g.sim._events()
    events['crossfire'] = 'vent'
    g._crossfire_news(events)
    said = []
    monkeypatch.setattr(game.impact, "draw", lambda surface, text, *a, **k: said.append(text))   # stamped in (impact.py)
    g.world_ready = True
    g._draw_crossfire()
    assert said == ["DOWNDRAFT!"]


def _drawn(vent, t=1.3):
    surface = game.gfx.surface((game.WIDTH, game.HEIGHT))
    surface.fill((0, 0, 0))
    vent.draw(surface, vent.x - game.WIDTH // 2, t)
    return game.pygame.image.tobytes(surface, 'RGB')


def test_a_turned_vent_looks_turned_and_then_as_it_was():
    vent = game.Updraft(2000, game.SKYLINE_TOP - 20)
    plain = _drawn(vent)
    vent.downdraft = game.DOWNDRAFT_FRAMES
    assert _drawn(vent) != plain
    vent.downdraft, vent.spent = 0, True
    assert _drawn(vent) == plain


def test_the_guide_describes_the_downdraft_with_the_game_s_numbers(tmp_path, monkeypatch):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))

    def told():
        lines = [line for _, _, lines in game.Game()._get_guide_sections() for line in lines]
        at = next(i for i, line in enumerate(lines) if "DOWNDRAFT" in line)
        return " ".join(lines[at:at + 3])
    text = told()
    assert f"{game.DOWNDRAFT_FRAMES / 60:g} s" in text and f"staggered {game.DOWNDRAFT_STAGGER / 60:g} s" in text
    monkeypatch.setattr(game, "DOWNDRAFT_STAGGER", 150)
    assert "staggered 2.5 s" in told()


# ---- the bots ------------------------------------------------------------------------------------

def _bot_run(gap, level='hard', seed=1, width=game.UPDRAFT_W):
    """A bot's run through the vent with the Phantom held *gap* px behind it: (frames lifted, its
    stream untouched?).  Its other moves are off, so the vent's is the only thing it could roll for."""
    sim, vent = _street(vent_ahead=200, width=width)
    p, e = sim.player, sim.enemy
    p.can_dash = p.can_shoot = p.can_trap = p.can_super = False
    bot = bots.RunnerBot(level, seed)
    stream = bot._rng.getstate()
    lifted = 0
    for _ in range(150):
        e.world_x = p.world_x - gap
        sim.step(1 / 60, bot(sim, sim.seats[0]))
        lifted += p.lifting
    return lifted, vent, bot._rng.getstate() == stream


def test_a_runner_bot_rides_a_vent_with_the_phantom_close_behind(monkeypatch):
    lifted, vent, untouched = _bot_run(gap=150)
    assert lifted >= game.DOWNDRAFT_RIDE_FRAMES and vent.spent, lifted
    assert untouched, "the vent's choice was rolled from the bot's own stream, so every run moved"


def test_a_runner_bot_runs_past_a_vent_with_the_phantom_far_off(monkeypatch):
    monkeypatch.setattr(game, "PHANTOM_LEASH_PX", 10 ** 6)
    lifted, vent, _ = _bot_run(gap=2000)
    assert lifted < game.DOWNDRAFT_RIDE_FRAMES and not vent.spent


def test_a_runner_bot_does_not_ride_for_a_phantom_off_the_screen(monkeypatch):
    """Within the reach of a wide column (as late in a run, when they are built for the speed), but
    further back than the screen shows: no slam is coming."""
    sim, _ = _street()
    p = sim.player
    off, wide = p.world_x - sim.camera.x + 40, 2 * game.UPDRAFT_W
    assert off < wide, "the test's Phantom is out of the column's reach anyway"
    lifted, vent, _ = _bot_run(gap=off, width=wide)
    assert lifted < game.DOWNDRAFT_RIDE_FRAMES and not vent.spent


def test_a_runner_bot_reads_a_vent_from_a_stream_of_its_own():
    """An easy bot does not ride every vent it could: whether it does is read once, a vent, from
    the vent's own stream."""
    rides = [_bot_run(gap=150, level='easy', seed=s)[1].spent for s in range(8)]
    assert 0 < sum(rides) < len(rides), rides
    assert rides == [_bot_run(gap=150, level='easy', seed=s)[1].spent for s in range(8)]
