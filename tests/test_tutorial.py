"""The tutorial: a safe, hand-built course that teaches every move, hazard and threat once,
where nothing can end the run or touch the save."""

from phantom_chase import tutorial as tut


# ---- the course, as data ----------------------------------------------------------

def test_the_course_is_the_sections_in_unlock_order():
    assert [s.key for s in tut.COURSE] == ['jump', 'holdback', 'double_jump', 'dash', 'aero_dash',
                                          'breakthrough', 'lift', 'combo', 'powerups', 'threats', 'phantom']


def _i(key):
    """A section's place in the course, by name: inserting one never renumbers the tests."""
    return next(i for i, s in enumerate(tut.COURSE) if s.key == key)


def test_every_section_says_what_to_do_and_needs_only_known_things():
    for s in tut.COURSE:
        assert s.prompts and s.prompts[0][0] == 0, s.key
        assert all(kind in tut.NEED_KINDS and n > 0 for kind, n in s.needs), s.key
        assert all(p[0] in tut.PIECE_KINDS for p in s.pieces), s.key
        # a clear start to read the prompt on, and nothing past the gate
        assert all(tut.RUNWAY <= p[1] < s.length for p in s.pieces), s.key
        assert s.threats <= {'gun', 'heli', 'phantom'}, s.key


def test_sections_are_laid_end_to_end():
    for i, s in enumerate(tut.COURSE):
        assert tut.section_index_at(tut.section_start(i)) == i
        assert tut.section_index_at(tut.section_start(i) + s.length - 1) == i
    assert tut.section_index_at(tut.course_end()) == len(tut.COURSE)
    assert tut.section_index_at(-50) == 0               # the drop-in lands a little before x=0


def _fresh_dash_px():
    """Ground a runner at full speed covers from the start of a dash until the next one
    would be fresh: the dash's own burst included, which the cooldown alone leaves out."""
    from phantom.headless import game
    from phantom.nulls import CountingSound, Keys, NullParticles
    floor = [game.Platform(-1000, game.GROUND_Y, 100_000, 100)]
    p = game.Player(0, game.GROUND_Y)
    p.can_dash = True
    p.dash_cooldown_max = game.TUTORIAL_DASH_COOLDOWN      # the tutorial's own recharge (TutorialSim)
    step = lambda *held: p.update(Keys(held), floor, 0.0, 1 / 60, NullParticles(), CountingSound())
    for _ in range(10):
        step()
    x0 = p.world_x
    step(game.pygame.K_LSHIFT)
    while p.dash_cooldown > 0 or p._since_ready <= game.DASH_CHAIN_FRAMES:
        step()
    return p.world_x - x0


def test_dashes_the_course_asks_for_are_never_back_to_back():
    """Two dashes asked for too close together make the second a tired one: winded, it
    fell short of the aero pit.  Spaced for a runner at full speed the whole way, across
    sections too: a tired dash in DASH left AERO DASH's second gap with none to give."""
    fresh_px = _fresh_dash_px()
    at = [tut.section_start(i) + off for i, s in enumerate(tut.COURSE) if s.key in ('dash', 'aero_dash')
          for kind, off, *_ in s.pieces if kind in ('spikes', 'gap')]
    assert len(at) == 4
    assert all(b - a > fresh_px for a, b in zip(at, at[1:])), ([b - a for a, b in zip(at, at[1:])], fresh_px)


def test_the_loadout_is_every_move_with_aero_dash_and_nothing_else():
    assert tut.LOADOUT == {'shoot': 1, 'dash': 2, 'double_jump': 1}


# ---- the simulation: TutorialWorld and TutorialSim -------------------------------

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, Keys, NullParticles
from phantom.seeding import set_seed

pg = game.pygame
JUMP, HOLDBACK, DASH, SHOOT, BREAK = pg.K_SPACE, pg.K_LEFT, pg.K_LSHIFT, pg.K_f, pg.K_b


def _sim():
    set_seed(7)
    return game.TutorialSim(NullParticles(), CountingSound(), game.Camera()).reset()


def _at(sim, i):
    while sim.section < i:
        sim.skip_section()
    return sim


class Bot:
    """Plays the course as a player who does what each prompt says.

    *skip* names a move it never uses, to show a section cannot be passed without it.
    """

    def __init__(self, skip=None):
        self.skip = skip
        self.jump_hold = 0          # frames left of holding jump
        self.then_double = 0        # frames until the second jump of a double, 0 for none
        self.dash_in = 0            # frames until a dash in mid-air, 0 for none
        self.done = set()           # (section, piece offset) already acted on
        self.lunged = False         # dashed the Phantom's wind-up

    def _once(self, sim, off):
        key = (sim.section, off)
        if key in self.done:
            return False
        self.done.add(key)
        return True

    def __call__(self, sim):
        if sim.section >= len(tut.COURSE):
            return Keys(set())
        p, s = sim.player, tut.COURSE[sim.section]
        held = set()
        at = p.world_x - tut.section_start(sim.section)
        # Sent back to a section's start: what was done further on is to do again
        self.done = {d for d in self.done if d[0] != sim.section or d[1] <= at + 150}
        for piece in s.pieces:
            kind, off = piece[0], piece[1]
            if kind == 'wall' and off - 100 <= at < off - 60 and self._once(sim, off):
                self.jump_hold = 16
            elif (kind == 'gap' and s.key != 'aero_dash' and p.on_ground and off - 40 <= at < off - 20
                  and self._once(sim, off)):
                self.jump_hold = 16             # from the ground: in mid-air the key is a double jump
            elif kind == 'block' and off - 130 <= at < off - 100 and self._once(sim, off):
                self.jump_hold = 12
                self.then_double = 0 if self.skip == 'double_jump' else 15
            elif kind == 'spikes' and off - 50 <= at < off - 35 and self._once(sim, off):
                if self.skip == 'dash':
                    self.jump_hold = 16
                else:
                    held.add(DASH)
            elif kind == 'gap' and s.key == 'aero_dash' and off - 40 <= at < off - 20 and self._once(sim, off):
                self.jump_hold = 16
                if self.skip == 'aero_dash':
                    self.then_double = 15
                else:
                    self.dash_in = 12
            elif kind == 'vent' and off - game.UPDRAFT_W // 2 <= at < off + game.UPDRAFT_W // 2:
                held.add(JUMP)
            elif kind == 'bulkhead':
                first = off == min(o for k, o, *_ in s.pieces if k == 'bulkhead')
                if first and self.skip != 'breakthrough' and off - 90 <= at < off - 70 and self._once(sim, off):
                    held.add(BREAK)
                elif not first or self.skip == 'breakthrough':
                    # climb it: a jump at the foot of each step
                    for k in range(game.BULKHEAD_STEPS):
                        face = off + k * game.BULKHEAD_STEP_W
                        if face - 45 <= at < face and p.on_ground and self.jump_hold == 0:
                            self.jump_hold = 14
        if self.jump_hold > 0:
            held.add(JUMP)
            self.jump_hold -= 1
        if self.then_double > 0:
            self.then_double -= 1
            if self.then_double == 0:
                self.jump_hold = 12           # released for a frame or more, then pressed again
        if self.dash_in > 0:
            self.dash_in -= 1
            if self.dash_in == 0:
                held.add(DASH)
        if s.key == 'holdback' and self.skip != 'holdback':
            held.add(HOLDBACK)
        if s.key == 'threats':
            # change pace under a falling bomb: it is aimed where you would be at this one
            falling = [b for b in sim.heli_bomber.bombs if b.falling]
            if falling and abs(falling[0].target_x - p.world_x) < 260:
                held.add(HOLDBACK)
        if s.key == 'threats':
            if p.on_ground and self.jump_hold == 0 and any(0 < pr['wx'] - p.world_x < 140
                                                           for pr in sim.cyber_gun.projectiles):
                self.jump_hold = 16                 # a full jump: a tap only hops into the shot
        if s.key == 'phantom' and sim.frame % 2 == 0:
            held.add(SHOOT)
        if s.key == 'phantom' and sim.enemy.telegraph and not self.lunged:
            self.lunged = True
            held.add(DASH)
        return Keys(held)


def _play(sim, bot, frames=20000, until=None):
    """Step until finished (or *until* says stop); returns every tutorial event seen, in order."""
    seen = []
    for _ in range(frames):
        ev = sim.step(1 / 60, bot(sim))
        assert ev['died'] is False
        if ev['tutorial']:
            seen.append((ev['tutorial'], sim.section))
        if sim.finished or (until and until(sim, ev)):
            break
    return seen


def test_the_ordinary_sim_still_gets_harder_with_distance():
    sim = game.SimCore(NullParticles(), CountingSound(), game.Camera()).reset()
    sim.player.distance = 2 * game.DIFFICULTY_STEP_PX       # read at the start of a step
    sim.step(1 / 60, Keys(set()))
    assert sim.difficulty == pytest.approx(2.0)


def test_the_tutorial_runs_at_base_speed_all_the_way():
    sim = _at(_sim(), _i('phantom'))
    for _ in range(30):
        sim.step(1 / 60, Keys(set()))
    assert sim.player.distance > 3 * game.DIFFICULTY_STEP_PX
    assert sim.difficulty == 0 and sim.player.scroll_speed == pytest.approx(game.BASE_SCROLL_SPEED)


def test_the_tutorial_starts_on_its_first_section_with_the_fixed_loadout():
    sim = _sim()
    p = sim.player
    assert sim.section == 0 and tut.section_index_at(p.world_x) == 0
    assert p.can_double_jump and p.can_dash and p.aero_dash and p.can_shoot
    assert p.health == p.max_health == game.PLAYER_PIPS
    assert sim.prompt() == tut.COURSE[0].prompts[0][1:]


def test_no_threat_shows_before_its_section():
    sim = _sim()
    _play(sim, Bot(), until=lambda s, ev: s.section >= _i('threats'))
    assert sim.section == _i('threats')
    assert not sim.cyber_gun.active and not sim.heli_bomber.active and not sim.enemy.active


def test_a_scripted_player_passes_every_section():
    sim = _sim()
    seen = _play(sim, Bot())
    assert sim.finished, seen
    assert [i for e, i in seen if e == 'opened'] == list(range(len(tut.COURSE))), seen
    assert seen[-1][0] == 'finished'


def test_no_section_can_wear_you_down_alone():
    """A player who does what each prompt says is never put back, for pips or anything else."""
    seen = _play(_sim(), Bot())
    assert not [e for e in seen if e[0] in ('respawn', 'retry')], seen


@pytest.mark.parametrize("move, key", [('holdback', 'holdback'), ('dash', 'dash'), ('double_jump', 'double_jump'),
                                       ('aero_dash', 'aero_dash'), ('breakthrough', 'breakthrough')])
def test_each_move_section_needs_its_move(move, key):
    """Without it you never get through: held at the block, or sent back from the gate.

    The double jump's block is too tall for one jump, so a runner who only jumps once
    stands against it with the prompt overhead -- still free to jump again."""
    section = _i(key)
    sim = _at(_sim(), section)
    seen = _play(sim, Bot(skip=move), frames=1500)
    assert sim.section == section and ('opened', section) not in seen, seen


def test_skipping_the_move_sends_you_back_to_try_again():
    sim = _at(_sim(), 3)
    seen = _play(sim, Bot(skip='dash'), frames=1500, until=lambda s, ev: ev['tutorial'] == 'retry')
    assert seen[-1] == ('retry', 3)
    assert sim.retrying and sim.prompt()[1].startswith("AGAIN: ")
    assert tut.section_index_at(sim.player.world_x) == 3


def test_a_fall_puts_you_back_at_the_section_start_with_full_pips():
    sim = _sim()
    start = sim.player.world_x
    sim.player.health = 2
    sim.player.y = game.HEIGHT + 400            # down a gap
    ev = sim.step(1 / 60, Keys(set()))
    assert ev['tutorial'] == 'respawn' and ev['died'] is False
    assert sim.player.world_x == pytest.approx(start) and sim.player.health == sim.player.max_health


def test_the_threats_section_shows_both_threats_even_at_full_speed():
    sim, bot = _at(_sim(), _i('threats')), Bot()
    shots = bombs = 0
    for _ in range(6000):
        if sim.section != _i('threats'):
            break
        before = (len(sim.cyber_gun.projectiles), len(sim.heli_bomber.bombs))
        sim.step(1 / 60, bot(sim))
        shots += len(sim.cyber_gun.projectiles) > before[0]
        bombs += len(sim.heli_bomber.bombs) > before[1]
    assert shots >= 1 and bombs >= 1
    assert not sim.cyber_gun.active and not sim.heli_bomber.active      # gone once you are through


def test_the_phantom_section_shows_the_tell_and_the_ambush():
    sim, bot = _at(_sim(), _i('phantom')), Bot()
    assert sim.enemy.active and sim.enemy.world_x < sim.player.world_x
    tells, ahead = set(), False
    for _ in range(5000):
        sim.step(1 / 60, bot(sim))
        if sim.enemy.telegraph:
            tells.add(sim.enemy.telegraph)
        ahead = ahead or sim.enemy.world_x > sim.player.world_x + 200
        if sim.finished:
            break
    assert 'rage' in tells and ahead


def test_skip_and_restart_section():
    sim = _sim()
    sim.skip_section()
    assert sim.section == 1 and tut.section_index_at(sim.player.world_x) == 1
    start = sim.player.world_x
    for _ in range(60):
        sim.step(1 / 60, Keys({HOLDBACK}))
    sim.restart_section()
    assert sim.section == 1 and sim.player.world_x == pytest.approx(start) and not sim.done
    _at(sim, len(tut.COURSE) - 1).skip_section()
    assert sim.finished


# ---- the shell: playing it inside the game, saving only that you finished --------

import json
import os


@pytest.fixture
def shell():
    g = game.Game()
    g.state = game.STATE_MENU
    return g


def _drive(g, bot, frames=20000):
    """Play through Game.update, with *bot* at the keys, until the state changes."""
    g.input.game_keys = lambda pressed: bot(g.sim)
    for _ in range(frames):
        g.update(1 / 60)
        if g.state != game.STATE_PLAYING:
            break


def _saved():
    with open(game.SAVE_FILE) as f:
        return json.load(f)


def test_playing_the_tutorial_leaves_the_save_as_it_was(shell):
    g = shell
    g.total_coins, g.high_score, g.tips_done = 500, 1234, {'jump'}
    g.stats['runs'] = 3
    g._save()
    before = _saved()
    g.start_tutorial()
    _drive(g, Bot())
    assert g.state == game.STATE_TUTORIAL_END and g.tutorial_done
    g.leave_tutorial('menu')
    after = _saved()
    assert after.pop('tutorial_done') is True
    before.pop('tutorial_done', None)
    after.pop('signature'), before.pop('signature')       # it signs the whole save, tutorial_done too
    assert after == before
    assert not os.path.exists(game.RUNS_FILE)              # no run written to the history


def test_quitting_mid_tutorial_banks_nothing(shell):
    g = shell
    g.total_coins, g.high_score = 500, 1234
    g.start_tutorial()
    g.player.coins, g.sim.score = 40, 99999
    g._save()                                             # what closing the window does
    assert _saved()['total_coins'] == 500 and _saved()['high_score'] == 1234
    assert g.total_coins == 500


def test_no_tip_is_retired_by_the_tutorial(shell):
    g = shell
    g.tips_done = set()
    g.start_tutorial()
    _drive(g, Bot(), frames=900)                          # jumps, holds back and double jumps
    assert g.tips_done == set()


def test_settings_changed_mid_tutorial_leave_its_phantom_alone(shell):
    g = shell
    g.settings['mode'] = 'hunter'
    g.start_tutorial()
    g.toggle_setting('sound')
    assert g.sim.controller_factory is None


def test_a_run_after_the_tutorial_is_an_ordinary_run(shell):
    g = shell
    g.start_tutorial()
    _drive(g, Bot(), frames=120)
    g.leave_tutorial('modes')
    assert g.state == game.STATE_MODES and not g.tutorial
    g.play_mode('rookie')
    assert type(g.sim) is game.SimCore
    assert g.sim.cyber_gun.appear_time == game.CYBER_GUN_APPEARS_S
    assert not g.player.aero_dash and not g.player.can_double_jump      # this save owns neither


def test_the_tutorial_never_offers_a_continue(shell):
    g = shell
    g.start_tutorial()
    g.revives = 3
    g.player.health = 0
    g.input.game_keys = lambda pressed: Keys(set())
    g.update(1 / 60)
    assert g.state == game.STATE_PLAYING and g.player.health == g.player.max_health


# ---- what the player sees: prompts, section cards, the pause menu, the end card --

def _running(g):
    g.start_tutorial()
    g._runin = 0
    g.input.game_keys = lambda pressed: Keys(set())
    g.update(1 / 60)
    return g


def test_the_tutorial_prompt_is_drawn_over_the_runner(shell, monkeypatch):
    g = _running(shell)
    drawn = []
    monkeypatch.setattr(g, "_draw_prompt", lambda action, words, alpha=255, behind=False: drawn.append((action, words)))
    g._prompt_since -= 1                       # past its fade-in
    g.draw()
    assert drawn == [tut.COURSE[0].prompts[0][1:]]


def test_a_retry_prompt_says_again(shell, monkeypatch):
    g = _running(shell)
    g.sim.retrying = True
    g.update(1 / 60)
    g._prompt_since -= 1                       # a changed prompt fades in afresh; past that
    drawn = []
    monkeypatch.setattr(g, "_draw_prompt", lambda action, words, alpha=255, behind=False: drawn.append(words))
    g.draw()
    assert drawn and drawn[0].startswith("AGAIN: ")


def test_each_section_is_named_as_you_reach_it(shell):
    g = _running(shell)
    assert g._tutorial_card[:2] == (0, 'start')
    assert g._banner_wanted('tutorial') and not g._banner_wanted('cue')     # no CHASE! here
    g.sim.player.world_x = tut.section_start(1) + 1
    g.sim.world.open_gate(0)
    g.update(1 / 60)
    assert g._tutorial_card[:2] == (1, 'start')
    g.sim.player.health = 0
    g.update(1 / 60)
    assert g._tutorial_card[:2] == (1, 'respawn')
    g.draw()


def test_the_pause_menu_in_the_tutorial_offers_the_section_options(shell):
    g = _running(shell)
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE, mod=0, unicode="", scancode=0))
    assert g.state == game.STATE_PAUSED and g._pause_menu_now() is g.tutorial_pause_menu
    assert list(g.tutorial_pause_menu.buttons) == ['resume', 'restart', 'skip', 'leave']
    g.draw()
    g.leave_tutorial('menu')
    g.start_game()
    g.state = game.STATE_PAUSED
    assert g._pause_menu_now() is g.pause_menu                 # an ordinary run's pause is as it was


def test_skip_section_from_the_pause_menu(shell):
    g = _running(shell)
    g.state = game.STATE_PAUSED
    g.tutorial_pause_menu.activate('skip')
    assert g.sim.section == 1 and g.state == game.STATE_COUNTDOWN


def test_restart_section_from_the_pause_menu(shell):
    g = _running(shell)
    for _ in range(60):
        g.update(1 / 60)
    g.state = game.STATE_PAUSED
    g.tutorial_pause_menu.activate('restart')
    assert g.sim.player.world_x == tut.section_start(0) + g.sim.RESPAWN_AT


def test_leave_tutorial_from_the_pause_menu_goes_to_the_main_menu(shell):
    g = _running(shell)
    g.state = game.STATE_PAUSED
    g.tutorial_pause_menu.activate('leave')
    assert g.state == game.STATE_MENU and not g.tutorial and not g.tutorial_done


def _to_the_end(g):
    _running(g)
    g.state = game.STATE_PAUSED
    while g.state != game.STATE_TUTORIAL_END:
        g.tutorial_pause_menu.activate('skip')
        g.state = game.STATE_PAUSED if g.state != game.STATE_TUTORIAL_END else g.state
    return g


@pytest.mark.parametrize("button, state", [('play', game.STATE_MODES), ('shop', game.STATE_SHOP),
                                           ('menu', game.STATE_MENU)])
def test_the_end_card_leads_to_play_shop_and_menu(shell, button, state):
    g = _to_the_end(shell)
    assert g.tutorial_done
    g.draw()
    g.tutorial_end_menu.activate(button)
    assert g.state == state and not g.tutorial


def test_escape_on_the_end_card_goes_to_the_main_menu(shell):
    g = _to_the_end(shell)
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE, mod=0, unicode="", scancode=0))
    assert g.state == game.STATE_MENU and not g.tutorial


def test_every_tutorial_screen_draws_at_scale(shell, monkeypatch):
    from phantom_chase import render, sprites
    render.clear_caches(); sprites.clear_caches()
    game.gfx.set_scale(1.5)
    monkeypatch.setattr(game, "screen", game.gfx.surface((game.WIDTH, game.HEIGHT)))
    try:
        g = _running(shell)
        g.draw()
        g.state = game.STATE_PAUSED
        g.draw()
        _to_the_end(g).draw()
    finally:
        render.clear_caches(); sprites.clear_caches()
        game.gfx.set_scale(1.0)


def test_the_hud_names_the_tutorial_not_a_mode(shell):
    g = _running(shell)
    assert g._mode_tag()[0] == "TUTORIAL"
    g.leave_tutorial('menu')
    g.start_game()
    assert g._mode_tag()[0] == game.MODE_INFO[g.settings['mode']][0]


# ---- from the review --------------------------------------------------------------

def test_a_section_entered_from_the_pause_menu_has_its_street_at_once():
    """Restart or skip goes into the 3-2-1, which draws the world before any step:
    from section 3 on the street was empty until the countdown ended."""
    sim = _sim()
    for i in range(1, len(tut.COURSE)):
        sim.skip_section()
        x = sim.player.world_x
        assert any(pl.x <= x <= pl.x + pl.width and pl.y == game.GROUND_Y for pl in sim.world.platforms), i
        assert sim.world.gates.get(i) in sim.world.platforms, i


def test_a_move_banner_from_the_last_run_does_not_replay_in_the_tutorial(shell):
    g = shell
    g.start_game()
    g._new_move = ('dash', 0.5)
    g.start_tutorial()
    assert g._new_move is None


def test_a_daily_run_before_the_tutorial_leaves_no_ghost_or_best_in_it(shell, monkeypatch):
    g = shell
    g.ranked = True
    g.stats['best_by_mode'] = {g.settings['mode']: 8}        # a post 400px in: on screen at the start
    g.start_tutorial()
    assert not g.ranked
    posts, real = [], game.text_surface
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: posts.append(text) or real(text, *a, **k))
    g._runin = 0
    g.draw()
    assert not [t for t in posts if 'BEST' in str(t).upper()], posts


def test_a_retry_names_what_was_missed():
    """Sent back from the Phantom's gate for no stun, the prompt is about shooting it."""
    sim = _at(_sim(), _i('phantom'))
    sim.player.world_x = tut.section_start(_i('phantom') + 1) - 60
    sim.player.health = sim.player.max_health
    for _ in range(sim.GATE_RETRY_FRAMES + 30):
        if sim.step(1 / 60, Keys(set()))['tutorial'] == 'retry':
            break
    assert sim.retrying
    action, words = sim.prompt()
    assert action == 'shoot' and words.startswith("AGAIN: ")



# ---- what playing it showed was wrong ----------------------------------------------

def _island(i):
    """The short landing in section *i*: the ground between its two gaps, in course x."""
    x0 = tut.section_start(i)
    (_, a, w), (_, b, _) = [p for p in tut.COURSE[i].pieces if p[0] == 'gap']
    return x0 + a + w, x0 + b


def _first_jump(sim, bot, frames=900):
    """Play the section until the runner is back on the ground after its first jump, or has
    fallen: (where it came down to ground level, 'respawn' or None)."""
    p, jumps, down_at = sim.player, sim.player.jump_count, None
    for _ in range(frames):
        y_before = p.y
        ev = sim.step(1 / 60, bot(sim))
        p = sim.player
        if p.jump_count > jumps and down_at is None and y_before < game.GROUND_Y <= p.y:
            down_at = p.world_x
        if ev['tutorial'] == 'respawn':
            return down_at, 'respawn'
        if down_at is not None and p.on_ground:
            return down_at, None
    return down_at, None


class EdgeJumper:
    """Jumps the first pit once, a full jump, on frame *at* or else as its front reaches the
    edge; holds back from the start of the section, or never."""

    def __init__(self, hold, at=None):
        self.hold, self.at, self.frame, self.jump_hold, self.took_off = hold, at, 0, 0, None

    def __call__(self, sim):
        p = sim.player
        edge = _island(sim.section)[0] - next(w for k, o, w in tut.COURSE[sim.section].pieces if k == 'gap')
        go = self.frame == self.at if self.at is not None else p.world_x + p.width / 2 >= edge
        if self.took_off is None and go:
            self.took_off = (p.world_x, p.on_ground or p.coyote_timer > 0)
            self.jump_hold = 16
        self.frame += 1
        held = {HOLDBACK} if self.hold else set()
        if self.jump_hold > 0:
            held.add(JUMP)
            self.jump_hold -= 1
        return Keys(held)


def test_the_holdback_section_needs_holdback():
    """The same jump at the same place, as the runner reaches the first pit's edge: at full
    speed it overshoots the short landing into the pit beyond and the section starts again;
    held back from before take-off it lands on it, and the section is passed without a fall
    or a retry."""
    i = _i('holdback')
    left, right = _island(i)
    sim = _at(_sim(), i)
    down_at, ev = _first_jump(sim, EdgeJumper(hold=False))
    assert ev == 'respawn' and down_at > right, (down_at, right)    # over it, not short of it

    sim = _at(_sim(), i)
    down_at, ev = _first_jump(sim, EdgeJumper(hold=True))
    assert ev is None and left <= down_at <= right, (left, down_at, right)
    sim = _at(_sim(), i)
    seen = _play(sim, Bot(), frames=1500, until=lambda s, ev: s.section > i)
    assert sim.section == i + 1 and seen == [('opened', i)], seen


def test_held_back_every_jump_up_to_the_last_coyote_frame_lands():
    """Doing what the section teaches never fails at the edge: held back, every jump from where
    a jump at the street's pace first reaches the landing, through the coyote frames after the
    edge, comes down on it.  The landing was 70 px, and a jump in the coyote frames overshot it."""
    i = _i('holdback')
    left, right = _island(i)
    reach = game._JUMP_AIRTIME * game.BASE_SCROLL_SPEED
    half = game.Player(0, game.GROUND_Y).width / 2
    landed, frame = [], 0
    while True:
        sim, jumper = _at(_sim(), i), EdgeJumper(hold=True, at=frame)
        down_at, ev = _first_jump(sim, jumper)
        x, from_ground = jumper.took_off
        if not from_ground:
            break                                       # past the last coyote frame
        if x >= left - reach:
            assert ev is None and left - half <= down_at <= right + half, (x, down_at, ev)   # feet on it
            landed.append(x)
        frame += 1
    assert len(landed) >= 20, landed                    # a third of a second, at the least


def _fall(sim, jumper):
    _first_jump(sim, jumper)
    return sim.prompt()


def test_a_fall_says_whether_it_was_short_or_over():
    """Sent back from a pit, you are told which way you missed: past the landing at full
    speed, or short of it by jumping too soon."""
    i = _i('holdback')
    s = tut.COURSE[i]
    sim = _at(_sim(), i)
    assert _fall(sim, EdgeJumper(hold=False)) == s.fall_prompts['over']
    edge = _island(i)[0] - next(w for k, o, w in s.pieces if k == 'gap')
    early = (edge + _island(i)[0]) / 2 - game._JUMP_AIRTIME * game.BASE_SCROLL_SPEED   # comes down mid-pit
    sim = _at(_sim(), i)
    while sim.player.world_x < early:
        sim.step(1 / 60, Keys({HOLDBACK}))
    assert _fall(sim, EdgeJumper(hold=True, at=0)) == s.fall_prompts['short']
    sim.player.world_x = _island(i)[1] + 200                # past where it fell: the section's own words
    assert sim.prompt() != s.fall_prompts['short']


def test_waiting_at_a_shut_gate_asks_for_what_it_wants():
    """It went on saying STILL HOLDING BACK, JUMP ONTO IT to someone past both pits."""
    i = _i('holdback')
    s = tut.COURSE[i]
    sim = _at(_sim(), i)
    sim.player.world_x = tut.section_start(i + 1) - 80
    sim.step(1 / 60, Keys(set()))
    assert sim.prompt() == s.prompts[0][1:]


def test_holding_back_counts_after_twenty_frames():
    """Held for HOLDBACK_FRAMES, as the in-run tip counts it; let go, and the count starts again."""
    sim = _at(_sim(), _i('holdback'))
    n = sim.HOLDBACK_FRAMES
    for _ in range(n - 1):
        sim.step(1 / 60, Keys({HOLDBACK}))
    sim.step(1 / 60, Keys(set()))
    for _ in range(n - 1):
        sim.step(1 / 60, Keys({HOLDBACK}))
    assert sim.done['holdback'] == 0
    sim.step(1 / 60, Keys({HOLDBACK}))
    assert sim.done['holdback'] == 1 and sim.needs_met()
    assert game.Game.HOLDBACK_TIP_FRAMES == n


def test_no_tip_or_section_mentions_sprint(shell):
    """Sprint went in 1.9.0: the runner runs at full speed by itself.  The Phantom's own
    'sprint' is one of its six moves, and the guide line that lists them stays."""
    course = [str(x) for s in tut.COURSE for x in (s.key, s.title, s.prompts, s.needs)]
    tips = [str(x) for x in (shell.TIP_ORDER, shell.TIP_TEXT)]
    phantoms = ", ".join(game.ChaserEnemy.ACTIONS)
    guide = [line for _, _, lines in shell._get_guide_sections() for line in lines if phantoms not in line]
    assert 'sprint' not in tut.NEED_KINDS
    assert not [t for t in course + tips + guide if 'SPRINT' in t.upper()]


def test_the_double_jump_blocks_are_walls_you_can_see():
    """They were dark platforms the colour of the buildings behind them."""
    world = game.TutorialWorld()
    x0 = tut.section_start(_i('double_jump'))
    for c in range(0, (x0 + 2000) // game.CHUNK_WIDTH + 1):
        world.generate_chunk(c)
    walls = [o for o in world.obstacles if o.otype == 'barrier' and x0 < o.x < x0 + 2000]
    assert len(walls) == 2 and all(o.height == 180 for o in walls)
    assert not [p for p in world.platforms if x0 < p.x < x0 + 2000 and p.height == 180]


def test_a_bulkhead_in_the_tutorial_is_the_real_one():
    world = game.TutorialWorld()
    x0 = tut.section_start(_i('breakthrough'))
    for c in range(0, (x0 + 2600) // game.CHUNK_WIDTH + 1):
        world.generate_chunk(c)
    steps = [o for o in world.obstacles if o.group and o.group[0] == 'bulkhead' and x0 < o.x < x0 + 2600]
    assert len(steps) == 2 * game.BULKHEAD_STEPS
    assert len({o.group for o in steps}) == 2                  # each smashes on its own
    assert [c for c in world.coins if x0 < c.x < x0 + 2600]    # and the climb pays


def test_power_ups_end_with_their_section():
    """A shield taken in POWER-UPS was still up through THREATS: no shot could land."""
    sim = _sim()
    _play(sim, Bot(), until=lambda s, ev: s.section == _i('threats'))
    p = sim.player
    assert p.shield_timer == p.speed_boost_timer == p.magnet_timer == 0


def test_the_threats_section_needs_you_to_get_by_shots_and_a_bomb():
    sim = _at(_sim(), _i('threats'))
    assert not sim.needs_met()
    gun, p = sim.cyber_gun, sim.player
    gun.projectiles.append(gun.shot(p.world_x - 60, p.y - 200.0, -5.5, life=100))
    sim.step(1 / 60, Keys(set()))
    assert sim.done['dodge_shot'] == 1                          # it went past you
    bomb = game.HeliBomb(p.world_x + 600, 70, p.world_x + 600, game.GROUND_Y)
    sim.heli_bomber.bombs.append(bomb)
    for _ in range(game.HeliBomb.FALL_FRAMES + 2):
        sim.step(1 / 60, Keys(set()))
    assert sim.done['dodge_bomb'] == 1                          # it came down away from you


def test_every_shot_that_goes_by_counts_even_one_made_where_the_last_was_freed():
    """Counted by id(), a new shot given a freed one's id was taken as already counted, and
    the section could not be passed however many went by."""
    sim = _at(_sim(), _i('threats'))
    gun, p = sim.cyber_gun, sim.player
    for _ in range(3):
        gun.projectiles[:] = [gun.shot(p.world_x - 60, p.y - 200.0, -5.5)]
        sim._count_got_past()
    assert sim.done['dodge_shot'] == 3


def test_a_shot_that_hits_is_not_a_dodge():
    sim = _at(_sim(), _i('threats'))
    p = sim.player
    sim.cyber_gun.projectiles.append(sim.cyber_gun.shot(p.world_x + 5, p.y - p.height // 2, -5.5, life=100))
    for _ in range(20):
        sim.step(1 / 60, Keys(set()))
    assert sim.done['dodge_shot'] == 0 and p.health < p.max_health


def test_the_phantom_stays_where_you_can_see_it():
    """You are taught to shoot it and dash its lunge: at something on the screen."""
    sim, bot = _at(_sim(), _i('phantom')), Bot()
    on, frames = 0, 0
    ambush = tut.section_start(_i('phantom')) + 2400
    for _ in range(6000):
        if sim.section != _i('phantom') or sim.finished or sim.player.world_x >= ambush:
            break
        sim.step(1 / 60, bot(sim))
        frames += 1
        sx = sim.enemy.world_x - sim.camera.x
        on += -20 < sx < game.WIDTH
    assert frames > 200 and on / frames > 0.95, f"on screen {on}/{frames}"


def test_the_prompt_counts_what_is_left():
    sim = _at(_sim(), _i('combo'))
    sim.done['combo'] = 4
    assert sim.prompt()[1].endswith("4/10")


def test_a_done_section_says_so_instead_of_asking_again():
    sim = _at(_sim(), _i('jump'))
    sim.done['jump'] = 2
    sim.step(1 / 60, Keys(set()))
    sim.player.world_x = tut.section_start(_i('jump')) + tut.COURSE[0].prompts[-1][0] + tut.DONE_AFTER_PX + 10
    assert sim.prompt() == (None, tut.DONE_WORDS)


def test_the_hud_shows_the_section_not_metres_or_score(shell):
    g = shell
    g.start_tutorial()
    big, small = g._hud_centre()
    assert big == tut.COURSE[0].title and small == f"1 / {len(tut.COURSE)}"
    assert 'SCORE' not in small and not big.endswith(' m')


def test_the_breakthrough_prompt_names_its_key(shell):
    assert shell.action_label('breakthrough') == 'B'


def test_a_done_section_still_teaches_what_comes_after_in_it():
    """One stun meets THE PHANTOM's need, early: the lunge and the ambush are still to come."""
    sim = _at(_sim(), _i('phantom'))
    sim.done['stun'] = 1
    sim.step(1 / 60, Keys(set()))
    s = tut.COURSE[_i('phantom')]
    sim.player.world_x = tut.section_start(_i('phantom')) + s.prompts[1][0] + 10
    assert sim.prompt() == s.prompts[1][1:]
    sim.player.world_x = tut.section_start(_i('phantom')) + s.prompts[-1][0] + 10
    assert sim.prompt() == s.prompts[-1][1:]
    sim.player.world_x = tut.section_start(_i('phantom')) + s.prompts[-1][0] + tut.DONE_AFTER_PX + 10
    assert sim.prompt() == (None, tut.DONE_WORDS)
