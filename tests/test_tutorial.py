"""The tutorial: a hand-built course that teaches what a new player owns -- introduced where the
world waits for the key, practised with a nudge, twisted with what came before -- and ends with
THE CHASE, everything at once against the clock.  Nothing in it can end a run or touch the save,
bar that you finished it (and, the first time, a first upgrade's worth of coins).
docs/superpowers/specs/2026-10-25-tutorial-rework-design.md is the design."""

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, Keys, NullParticles
from phantom.seeding import set_seed
from phantom_chase import tutorial as tut

pg = game.pygame
JUMP, HOLDBACK, DASH, SHOOT, BREAK = pg.K_SPACE, pg.K_LEFT, pg.K_LSHIFT, pg.K_f, pg.K_b
CUE_KEYS = {'jump': {JUMP}, 'holdback': {HOLDBACK}, 'dash': {DASH}, 'breakthrough': {BREAK},
            'shoot': {SHOOT}, 'trap': {HOLDBACK, SHOOT}}


def _i(key):
    """A section's place in the course, by name: inserting one never renumbers the tests."""
    return next(i for i, s in enumerate(tut.COURSE) if s.key == key)


# ---- the course, as data ----------------------------------------------------------

def test_the_course_teaches_each_move_then_tests_them_all():
    assert [s.key for s in tut.COURSE] == ['jump', 'double_jump', 'holdback', 'dash', 'breakthrough',
                                          'threats', 'phantom', 'trap', 'chase']
    assert [s.chase for s in tut.COURSE] == [False] * 8 + [True]


def test_every_section_says_what_to_do_and_needs_only_known_things():
    for s in tut.COURSE:
        assert s.prompts and s.prompts[0][0] == 0 and s.prompts[0][2], s.key
        assert all(kind in tut.NEED_KINDS and n > 0 for kind, n in s.needs), s.key
        assert all(p[0] in tut.PIECE_KINDS for p in s.pieces), s.key
        assert all(tut.RUNWAY <= p[1] < s.length for p in s.pieces), s.key
        assert s.threats <= {'gun', 'heli', 'phantom'}, s.key
        assert all(tut.prompt_need(p) in (None, *dict(s.needs)) for p in s.prompts), s.key
        for cue in s.cues:
            assert cue.action in tut.CUE_ACTIONS and cue.when in tut.CUE_MOMENTS and cue.words, (s.key, cue)
            assert tut.RUNWAY <= cue.at < s.length, (s.key, cue)


def test_every_move_a_new_player_owns_is_introduced_by_the_world_waiting_for_it():
    waited = {c.action for s in tut.COURSE for c in s.cues}
    assert waited == {'jump', 'holdback', 'dash', 'breakthrough', 'shoot', 'trap'}
    assert [c.when for c in tut.COURSE[_i('chase')].cues] == ['close']   # the test is not taught: it only warns


def test_one_name_for_slowing_down():
    """It had four: HOLD BACK, Holdback, EASE OFF, HOLD ON THE STRIP."""
    words = " ".join(str(w) for s in tut.COURSE for w in (s.title, [pr[2] for pr in s.prompts],
                                                           [c.words for c in s.cues], [h[1] for h in s.hints.values()]))
    words += " ".join(h[1] for hints in (tut.PIT_HINTS, tut.GATE_HINT, tut.SPIKE_HINTS) for h in hints.values())
    for gone in ("HOLDBACK", "HOLD BACK", "EASE OFF", "LIT STRIP", "GATE OPEN", "NOTHING CAN HURT"):
        assert gone not in words.upper(), gone
    assert "SLOW DOWN" in words


def test_sections_are_laid_end_to_end():
    for i, s in enumerate(tut.COURSE):
        assert tut.section_index_at(tut.section_start(i)) == i
        assert tut.section_index_at(tut.section_start(i) + s.length - 1) == i
    assert tut.section_index_at(tut.course_end()) == len(tut.COURSE)
    assert tut.section_index_at(-50) == 0


def test_a_lesson_s_street_ends_soon_after_its_last_obstacle():
    """About a quarter of a run through it was empty street under GATE OPEN: KEEP RUNNING."""
    for i, s in enumerate(tut.COURSE):
        if any(p[0] in tut.OBSTACLE_KINDS for p in s.pieces) and not s.chase:
            assert s.length - tut.last_obstacle_end(i) <= 2 * tut.CLEAR_AFTER_PX, s.key


def test_the_loadout_is_what_a_new_player_owns():
    assert tut.LOADOUT == game.STARTER_LOADOUT
    assert not hasattr(game, 'TUTORIAL_DASH_COOLDOWN')


def test_finishing_it_first_pays_for_a_first_upgrade():
    assert tut.FIRST_FINISH_COINS == game.SHOP_FIRST_PRICE


def test_the_chase_has_par_times_for_three_medals():
    names = [n for n, _ in tut.CHASE_PAR]
    assert names == ['GOLD', 'SILVER', 'BRONZE']
    pars = [p for _, p in tut.CHASE_PAR]
    assert pars == sorted(pars)
    assert tut.medal(pars[0] - 0.1) == 'GOLD' and tut.medal(pars[1]) == 'SILVER'
    assert tut.medal(pars[-1] + 1) is None


def test_a_checkpoint_stands_before_every_obstacle_and_its_cue():
    lead = game.TutorialSim.LASER_ZONE_PX
    for i, s in enumerate(tut.COURSE):
        assert tut.checkpoints(i, lead)[0] == tut.RESPAWN_AT
        for kind, off, *_ in s.pieces:
            if kind in ('gap', 'spikes', 'laser'):          # what can send you back (a wall only stops you)
                before = tut.checkpoint(i, off, lead)
                need = tut.CHECKPOINT_BACK_PX + (lead if kind == 'laser' else 0)
                assert off - before >= min(need, off - tut.RESPAWN_AT), (s.key, kind, off, before)
        for cue in s.cues:
            assert tut.checkpoint(i, cue.at, lead) < cue.at, (s.key, cue)


# ---- the simulation -------------------------------------------------------------------

def _sim():
    set_seed(7)
    return game.TutorialSim(NullParticles(), CountingSound(), game.Camera()).reset()


def _at(sim, i):
    while sim.section < i:
        sim.skip_section()
    return sim


def _step(sim, keys=frozenset()):
    return sim.step(1 / 60, Keys(set(keys)))


def _through_the_failure(sim):
    """Step through the moment a failure is held for; the events of the step that put you back."""
    for _ in range(sim.FAIL_FRAMES + 5):
        ev = _step(sim)
        if ev['tutorial'] == 'respawn':
            return ev
    raise AssertionError("never put back")


def test_checkpoints_are_on_solid_ground():
    sim = _sim()
    for i in range(len(tut.COURSE)):
        x0 = tut.section_start(i)
        for c in tut.checkpoints(i, game.TutorialSim.LASER_ZONE_PX):
            x = x0 + c
            assert not any(g0 - 20 <= x <= g1 + 20 for g0, g1 in sim.world.gaps), (tut.COURSE[i].key, c)


class Bot:
    """Plays the course as a player who does what it is taught: the cued key when the world
    waits, the same move at the same kind of obstacle after, and holds until told to let go.

    *skip* names a move it never uses, to show a section cannot be passed without it (a hold it
    is made to start, it lets go of at once).  *tap_holdback*: it lets go of every hold at once.
    """

    def __init__(self, skip=None, tap_holdback=False):
        self.skip, self.tap_holdback = skip, tap_holdback
        self.jump_hold = 0          # frames left of holding jump
        self.then_double = 0        # frames until the second jump of a double, 0 for none
        self.hold_back = 0          # frames left of holding back
        self.done = set()           # (section, piece offset) already acted on
        self.held = set()           # what it held last frame
        self.aim = None             # where it aims the trap, for a shell to read as the mouse's

    def _once(self, sim, off):
        key = (sim.section, off)
        if key in self.done:
            return False
        self.done.add(key)
        return True

    def _frozen(self, sim):
        """The world is waiting: the cue's key, pressed afresh (let go for a frame if it was held)."""
        cue = sim.frozen
        if cue.action == self.skip:
            return {HOLDBACK} if cue.action == 'holdback' else set()
        want = CUE_KEYS[cue.action]
        fresh = want - {HOLDBACK}
        if fresh & self.held:
            return want - fresh
        if cue.action == 'jump':
            self.jump_hold = 15 if cue.when != 'apex' else 11
        if cue.when == 'mark':                      # aimed onto it, as the mouse would be
            hx, hy = sim.trap_origin()
            sim.trap_aim = self.aim = ('point', sim.mark_x - hx, game.GROUND_Y - hy)
        # the piece in front, that the cue is for, is not acted on again
        at = sim.player.world_x - tut.section_start(sim.section)
        for kind, off, *_ in tut.COURSE[sim.section].pieces:
            if kind in tut.OBSTACLE_KINDS and off > at - 20:
                self.done.add((sim.section, off))
                break
        return want

    def __call__(self, sim):
        held = self._keys(sim)
        self.held = held
        return Keys(held)

    def _keys(self, sim):
        if sim.section >= len(tut.COURSE) or sim.finished:
            return set()
        if sim.frozen is not None:
            return self._frozen(sim)
        p, s, e = sim.player, tut.COURSE[sim.section], sim.enemy
        held = set()
        at = p.world_x - tut.section_start(sim.section)
        self.done = {d for d in self.done if d[0] != sim.section or d[1] <= at + 150}
        for piece in s.pieces:
            kind, off = piece[0], piece[1]
            if kind == 'wall' and off - 95 <= at < off - 60 and self._once(sim, off):
                self.jump_hold = 16
            elif kind == 'gap' and p.on_ground and off - 40 <= at < off - 20 and self._once(sim, off):
                self.jump_hold = 16
                if piece[2] > 150:
                    self.then_double = 0 if self.skip == 'double_jump' else 18
            elif kind == 'block' and off - 130 <= at < off - 100 and self._once(sim, off):
                self.jump_hold = 12
                self.then_double = 0 if self.skip == 'double_jump' else 15
            elif kind == 'spikes' and off - 50 <= at < off - 35 and self._once(sim, off):
                if self.skip == 'dash' or s.chase:   # over them: in the chase the dash is kept for wind-ups
                    self.jump_hold = 16
                else:
                    held.add(DASH)
            elif kind == 'bulkhead':
                first = (sim.section, off) not in self.done and p.breakthrough_cooldown == 0
                if first and self.skip != 'breakthrough' and off - 90 <= at < off - 70:
                    self.done.add((sim.section, off))
                    held.add(BREAK)
                elif (sim.section, off) in self.done or p.breakthrough_cooldown > 0 or self.skip == 'breakthrough':
                    for k in range(game.BULKHEAD_STEPS):
                        face = off + k * game.BULKHEAD_STEP_W
                        if face - 45 <= at < face and p.on_ground and self.jump_hold == 0:
                            self.jump_hold = 14
        # holds: on a strip until the laser is off; for the dash until it is back; under a bomb
        if self.skip != 'holdback' and not self.tap_holdback:
            shown = sim.prompt()
            if sim.holding is not None or sim._gate_in_zone() is not None or (shown and shown[0] == 'holdback'):
                held.add(HOLDBACK)
        if self.jump_hold > 0:
            held.add(JUMP)
            self.jump_hold -= 1
        if self.then_double > 0:
            self.then_double -= 1
            if self.then_double == 0:
                self.jump_hold = 12
        if s.key in ('threats', 'chase') and p.on_ground and self.jump_hold == 0 and any(
                0 < pr['wx'] - p.world_x < 140 for pr in sim.cyber_gun.projectiles):
            if any(0 < g0 - p.world_x < 300 for g0, _ in sim.world.gaps) and p.dash_cooldown <= 0:
                held.add(DASH)                      # a pit just after: through the shot, both jumps kept
            else:
                self.jump_hold = 16
        near_gap = any(-20 < g0 - p.world_x < 220 or g0 <= p.world_x <= g1 for g0, g1 in sim.world.gaps)
        over_gap = any(g0 - 80 <= p.world_x <= g1 for g0, g1 in sim.world.gaps)
        if over_gap and not p.on_ground and p.vy > 0 and p.jumps_left > 0 and self.jump_hold == 0                 and self.skip != 'double_jump' and JUMP not in self.held:
            self.jump_hold = 12                     # falling at a pit: the second jump
        if s.key in ('threats', 'chase') and not self.tap_holdback and not near_gap:   # it lets go to jump
            falling = [b for b in sim.heli_bomber.bombs if b.falling]
            if falling and abs(falling[0].target_x - p.world_x) < 800:
                held.add(HOLDBACK)
        behind = p.world_x - e.world_x if e.active else 0
        if s.key in ('phantom', 'chase') and e.telegraph and 0 < behind < game.PERFECT_TELL_PX and p.dash_cooldown <= 0:
            held.add(DASH)                          # its wind-up, unasked: the perfect dash
        if s.key == 'trap' and p.can_trap and sim.trap_charge.ready and e.jammed <= 0 and e.stunned <= 0 \
                and sim.done['jam'] < sim.required('jam') and sim.CUE_TRAP_BEHIND_PX < behind and SHOOT not in self.held:
            held |= {HOLDBACK, SHOOT}
        mark = getattr(sim, 'mark_x', None)
        if s.key == 'trap' and mark is not None and p.can_trap and sim.trap_charge.ready and sim.trap is None:
            hx, hy = sim.trap_origin()
            if 150 < mark - hx < 400:               # aimed onto it, as the mouse would
                sim.trap_aim = self.aim = ('point', mark - hx, game.GROUND_Y - hy)
                held.add(HOLDBACK)
                if HOLDBACK in self.held and SHOOT not in self.held:
                    held.add(SHOOT)
        if DASH in held and p.can_trap:
            held.discard(HOLDBACK)                  # held with the trap in hand, the dash would throw it
        taught = s.key == 'chase' or any(c.action == 'shoot' for c in sim._fired)
        if s.key in ('phantom', 'chase') and taught and p.fireball_cooldown == 0 and 0 < behind < 400 \
                and sim.frame % 2 and HOLDBACK not in held and e.stunned <= 0 and not e.telegraph:   # its wind-up is the dash's
            held.add(SHOOT)
        return held


def _play(sim, bot, frames=40000, until=None):
    """Step until finished (or *until* says stop); returns every tutorial event seen, in order."""
    seen = []
    for _ in range(frames):
        ev = sim.step(1 / 60, bot(sim))
        assert ev['died'] is False
        if ev['tutorial'] and ev['tutorial'] != 'wait':
            seen.append((ev['tutorial'], sim.section))
        if sim.finished or (until and until(sim, ev)):
            break
    return seen


def test_the_ordinary_sim_still_gets_harder_with_distance():
    sim = game.SimCore(NullParticles(), CountingSound(), game.Camera()).reset()
    sim.player.distance = 2 * game.DIFFICULTY_STEP_PX
    sim.step(1 / 60, Keys(set()))
    assert sim.difficulty == pytest.approx(2.0)


def test_the_tutorial_runs_at_base_speed_all_the_way():
    sim = _at(_sim(), _i('chase'))
    for _ in range(30):
        _step(sim)
    assert sim.player.distance > 3 * game.DIFFICULTY_STEP_PX
    assert sim.difficulty == 0 and sim.player.scroll_speed == pytest.approx(game.BASE_SCROLL_SPEED)


def test_the_tutorial_starts_on_its_first_section_with_a_new_player_s_moves():
    sim = _sim()
    p = sim.player
    assert sim.section == 0 and tut.section_index_at(p.world_x) == 0
    assert p.can_double_jump and p.can_dash and p.can_shoot and not p.aero_dash
    assert p.dash_cooldown_max == game.DASH_COOLDOWN_STARTER
    assert p.health == p.max_health == game.PLAYER_PIPS
    cue = tut.COURSE[0].cues[0]
    assert sim.prompt() == (cue.action, cue.ahead)          # the first move, said from the start


def test_the_trap_is_only_in_hand_from_its_own_lesson():
    """Holding back with a trap ready aimed one, and the dash pressed while holding threw it:
    the slowing-down lessons were a mystery arc and a dash that never came.  And thrown before
    its lesson, a jam was counted before the trap had been taught.  In hand from its lesson's
    start, where its line says how to throw it."""
    for i, s in enumerate(tut.COURSE):
        assert _at(_sim(), i).player.can_trap == (s.key in ('trap', 'chase')), s.key
    sim = _at(_sim(), _i('trap'))
    assert _to_cue(sim).action == 'trap' and sim.player.can_trap


def test_while_slowing_down_before_the_trap_the_dash_still_dashes():
    sim = _at(_sim(), _i('dash'))
    for _ in range(20):
        _step(sim, {HOLDBACK})
    _step(sim, {HOLDBACK, DASH})
    assert sim.player.dash_timer > 0 and not sim.trap_aiming and sim.traps_thrown == 0


def test_no_threat_shows_before_its_section():
    sim = _sim()
    _play(sim, Bot(), until=lambda s, ev: s.section >= _i('threats'))
    assert sim.section == _i('threats')
    assert not sim.cyber_gun.active and not sim.heli_bomber.active and not sim.enemy.active


def test_a_player_who_does_what_it_teaches_passes_every_section():
    sim = _sim()
    seen = _play(sim, Bot())
    assert sim.finished, seen
    assert [i for e, i in seen if e == 'clear'] == list(range(1, len(tut.COURSE))), seen
    assert seen[-1][0] == 'finished'


def test_doing_what_it_teaches_never_sends_you_back():
    seen = _play(_sim(), Bot())
    assert not [e for e in seen if e[0] in ('failed', 'respawn')], seen


def test_a_clean_run_of_the_chase_earns_gold():
    sim = _at(_sim(), _i('chase'))
    _play(sim, Bot())
    assert sim.finished and tut.medal(sim.chase_time) == 'GOLD', sim.chase_time


@pytest.mark.parametrize("move", ['double_jump', 'holdback', 'dash', 'breakthrough'])
def test_each_move_section_needs_its_move(move):
    section = _i(move)
    sim = _at(_sim(), section)
    _play(sim, Bot(skip=move), frames=2500)
    assert sim.section == section, move


def test_a_section_ends_as_soon_as_its_last_obstacle_is_behind_you():
    """It used to run on to a gate at the end of a long street, under GATE OPEN: KEEP RUNNING."""
    sim = _sim()
    bot = Bot()
    x0 = tut.section_start(0)
    for _ in range(3000):
        at = sim.player.world_x - x0
        if sim.step(1 / 60, bot(sim))['tutorial'] == 'clear':
            break
    assert at <= tut.last_obstacle_end(0) + tut.CLEAR_AFTER_PX + 20


# ---- the world waits ----------------------------------------------------------------

def _to_cue(sim, keys=frozenset(), frames=3000):
    for _ in range(frames):
        if sim.frozen is not None:
            return sim.frozen
        _step(sim, keys)
    raise AssertionError("no cue")


def test_a_cue_stops_the_world_until_its_key_is_pressed():
    sim = _sim()
    cue = _to_cue(sim)
    assert cue == tut.COURSE[0].cues[0]
    p, frame, x = sim.player, sim.frame, sim.player.world_x
    for _ in range(120):
        ev = _step(sim, {DASH})                         # not what it waits for
        assert ev['tutorial'] is None and ev['died'] is False
    assert sim.frame == frame and p.world_x == x and sim.frozen == cue and sim.frozen_frames == 120
    assert sim.prompt() == (cue.action, cue.words)
    jumps = p.jump_count
    _step(sim, {JUMP})
    assert sim.frozen is None and p.jump_count == jumps + 1 and p.world_x > x


def test_the_world_stopping_is_an_event_the_shell_hears():
    sim = _sim()
    for _ in range(3000):
        if _step(sim)['tutorial'] == 'wait':
            break
    assert sim.frozen is not None


def test_a_key_held_into_the_wait_has_to_be_pressed_again():
    """Held through the first jump, the jump key does not answer the wait for the second."""
    i = _i('double_jump')
    sim = _at(_sim(), i)
    sim.player.world_x = tut.section_start(i) + tut.COURSE[i].cues[0].at
    assert _to_cue(sim, keys={JUMP}).when == 'apex'
    x = sim.player.world_x
    for _ in range(10):
        _step(sim, {JUMP})
    assert sim.frozen is not None and sim.player.world_x == x
    _step(sim)
    _step(sim, {JUMP})
    assert sim.frozen is None


def test_a_wait_marks_what_it_is_about_and_lights_its_bar():
    sim = _at(_sim(), _i('dash'))
    _to_cue(sim)
    target = sim.cue_target()
    spikes = [o.get_rect() for o in sim.world.obstacles if o.otype == 'hazard']
    assert target is not None and any(target.colliderect(r) for r in spikes)
    assert sim.spotlight() == 'dash_gauge'


def test_a_cue_is_met_once_until_you_are_sent_back_before_it():
    sim = _sim()
    _to_cue(sim)
    _step(sim, {JUMP})
    for _ in range(200):
        _step(sim)
        assert sim.frozen is None
    sim.player.health = 0
    _step(sim)
    _through_the_failure(sim)
    assert _to_cue(sim) == tut.COURSE[0].cues[0]


def test_a_cue_passed_by_doing_it_unasked_never_stops_you():
    sim = _sim()
    wall = tut.section_start(0) + next(o for k, o, *_ in tut.COURSE[0].pieces if k == 'wall')
    hold = 0
    for _ in range(400):
        if sim.player.world_x >= wall - 170 and hold == 0 and sim.player.on_ground and sim.player.world_x < wall:
            hold = 16
        _step(sim, {JUMP} if hold > 0 else set())
        hold = max(0, hold - 1)
        assert sim.frozen is None
        if sim.player.world_x > wall + 100:
            break
    assert sim.player.world_x > wall + 100


class CueOnly:
    """Presses only what the world waits for, holds on until told to let go, and nothing else:
    each cue on its own must get you past what it is for."""

    def __init__(self, before=None):
        self.bot, self.before = Bot(), before

    def __call__(self, sim):
        if sim.frozen is not None:
            return self.bot(sim)
        held = set()
        if self.before:
            held |= self.before(sim)
        if self.bot.jump_hold > 0:
            held.add(JUMP)
            self.bot.jump_hold -= 1
        if sim.holding is not None:
            held.add(HOLDBACK)
        self.bot.held = held
        return Keys(held)


def _cue_gets_you_past(key, past, before=None, frames=1500):
    sim = _at(_sim(), _i(key))
    bot, seen = CueOnly(before), []
    x0 = tut.section_start(_i(key))
    for _ in range(frames):
        ev = sim.step(1 / 60, bot(sim))
        if ev['tutorial'] in ('failed', 'respawn'):
            seen.append(ev['tutorial'])
        if sim.player.world_x >= x0 + past:
            break
    return sim, seen


def test_the_jump_it_waits_for_clears_the_wall():
    wall = next(o for k, o, *_ in tut.COURSE[_i('jump')].pieces if k == 'wall')
    sim, seen = _cue_gets_you_past('jump', wall + 120)
    assert not seen and sim.player.world_x >= tut.section_start(0) + wall + 120


def test_the_second_jump_it_waits_for_clears_the_block():
    block = next(o for k, o, *_ in tut.COURSE[_i('double_jump')].pieces if k == 'block')
    x0 = tut.section_start(_i('double_jump'))
    hold = [0]

    def first_jump(sim):
        at = sim.player.world_x - x0
        lead = round(130 * tut.pace(_i('double_jump')))      # the run-up, at its pace
        if block - lead <= at < block - lead + 6 and not hold[0] and sim.player.on_ground:
            hold[0] = 12
        hold[0] = max(0, hold[0] - 1)
        return {JUMP} if hold[0] else set()
    sim, seen = _cue_gets_you_past('double_jump', block + 260, first_jump)
    assert not seen and sim.player.world_x >= x0 + block + 260 and sim.player.jump_count >= 2


def test_the_hold_it_waits_for_switches_the_laser_off():
    gate = next(o for k, o, *_ in tut.COURSE[_i('holdback')].pieces if k == 'laser')
    sim, seen = _cue_gets_you_past('holdback', gate + 100)
    assert not seen and sim.done['gate'] == 1 and sim.player.health == sim.player.max_health


def test_the_dash_it_waits_for_goes_through_the_spikes():
    spikes = next(o for k, o, *_ in tut.COURSE[_i('dash')].pieces if k == 'spikes')
    sim, seen = _cue_gets_you_past('dash', spikes + 120)
    assert not seen and sim.player.health == sim.player.max_health


def test_the_breakthrough_it_waits_for_smashes_the_bulkhead():
    bulkhead = next(o for k, o, *_ in tut.COURSE[_i('breakthrough')].pieces if k == 'bulkhead')
    sim, seen = _cue_gets_you_past('breakthrough', bulkhead + 200)
    assert not seen and sim.done['breakthrough'] == 1


def _first_of_each(key, needs, frames=3000):
    """Play section *key* pressing only what its cues wait for, until each of *needs* is done:
    what hurt you on the way."""
    sim = _at(_sim(), _i(key))
    bot, hurt = CueOnly(), []
    for _ in range(frames):
        health = sim.player.health
        sim.step(1 / 60, bot(sim))
        if sim.player.health < health:
            hurt.append(sim.player.last_hurt_by)
        if all(sim.done[n] for n in needs):
            break
    return sim, hurt


def test_the_jump_it_waits_for_clears_the_shot():
    sim, hurt = _first_of_each('threats', ['dodge_shot'])
    assert sim.done['dodge_shot'] >= 1 and 'cyber_gun' not in hurt, hurt


def test_the_hold_it_waits_for_lands_the_bomb_ahead():
    sim, hurt = _first_of_each('threats', ['dodge_bomb'])
    assert sim.done['dodge_bomb'] >= 1 and 'bomb' not in hurt, hurt


def test_the_bomb_cue_waits_for_full_speed():
    """Aimed while you were already slowed down, a bomb lands on you however long you hold:
    the rule it taught was false then."""
    sim = _at(_sim(), _i('threats'))
    cue = next(c for c in tut.COURSE[_i('threats')].cues if c.when == 'bomb')
    p = sim.player
    bomb = game.HeliBomb(p.world_x + 300, 70, p.world_x + 300, game.GROUND_Y)
    sim.heli_bomber.bombs.append(bomb)
    p.holdback = 1.0
    assert not sim._cue_moment(cue)
    p.holdback = 0.0
    assert sim._cue_moment(cue)


def test_the_shot_and_dash_it_waits_for_land_on_the_phantom():
    sim, _ = _first_of_each('phantom', ['stun', 'perfect'])
    assert sim.done['stun'] >= 1 and sim.done['perfect'] >= 1, dict(sim.done)


def test_a_perfect_dash_is_not_counted_as_the_blaster_s_stun():
    sim, _ = _first_of_each('phantom', ['perfect'])
    assert sim.done['perfect'] == 1 and sim.done['stun'] == 1, dict(sim.done)


def test_the_trap_it_waits_for_jams_the_phantom():
    sim, _ = _first_of_each('trap', ['jam'])
    assert sim.done['jam'] >= 1


def test_after_the_first_jam_the_trap_is_back_to_do_again():
    sim, _ = _first_of_each('trap', ['jam'])
    for _ in range(3):
        _step(sim)
    assert sim.trap_charge.ready


def test_the_trap_s_wait_wants_both_its_keys():
    sim = _at(_sim(), _i('trap'))
    cue = _to_cue(sim)
    assert cue.action == 'trap'
    _step(sim, {HOLDBACK})
    assert sim.frozen is cue
    _step(sim, {HOLDBACK, SHOOT})
    assert sim.frozen is None and sim.traps_thrown == 1


def test_coming_up_to_the_trap_the_phantom_hangs_back_so_the_throw_lands_in_its_path():
    i = _i('trap')
    sim = _at(_sim(), i)
    trap = next(c for c in tut.COURSE[i].cues if c.action == 'trap')
    p, e, x0 = sim.player, sim.enemy, tut.section_start(i)
    for _ in range(900):
        if p.world_x - x0 < trap.at - 400:
            e.world_x, e.vx = p.world_x - 110, p.vx
        _step(sim)
        if sim.frozen is not None:
            break
    assert sim.frozen is trap
    assert p.world_x - x0 < trap.at + 60
    assert p.world_x - e.world_x >= sim.CUE_TRAP_BEHIND_PX


def test_the_phantom_plays_no_tricks_but_the_ones_taught():
    """Stealth and rage, untaught, came at you in THE CHASE."""
    sim = _at(_sim(), _i('chase'))
    bot, used = Bot(), set()
    for _ in range(2400):
        sim.step(1 / 60, bot(sim))
        if sim.enemy.current_ability:
            used.add(sim.enemy.current_ability)
    assert not used, used


# ---- holding: until it says let go ---------------------------------------------------

def test_a_hold_says_keep_holding_with_a_meter_then_let_go():
    sim = _at(_sim(), _i('holdback'))
    _to_cue(sim)
    _step(sim, {HOLDBACK})
    assert sim.prompt() == ('holdback', "KEEP HOLDING")
    seen, said = [], None
    for _ in range(200):
        seen.append(sim.hold_progress())
        ev = _step(sim, {HOLDBACK})
        if ev['say']:
            said = ev['say']
            break
    assert said == "LASER OFF: LET GO" and sim.holding is None
    assert seen == sorted(seen) and seen[0] < 0.2 and seen[-1] > 0.9


def test_let_go_too_soon_and_it_still_says_keep_holding():
    sim = _at(_sim(), _i('holdback'))
    _to_cue(sim)
    _step(sim, {HOLDBACK})
    _step(sim)
    assert sim.prompt() == ('holdback', "KEEP HOLDING")


def test_the_dash_hold_ends_when_the_dash_is_back():
    sim = _at(_sim(), _i('dash'))
    bot = Bot()
    said = []
    for _ in range(600):
        ev = sim.step(1 / 60, bot(sim))
        if ev['say']:
            said.append(ev['say'])
        if "DASH READY: LET GO" in said:
            break
    assert "DASH READY: LET GO" in said and sim.player.dash_cooldown == 0


def test_a_passed_laser_stays_dark_until_it_is_well_behind_you():
    """It switched back on right on the runner's back: it looked like a zap, just after GATE OPEN."""
    sim = _at(_sim(), _i('holdback'))
    bot = Bot()
    for _ in range(1200):
        sim.step(1 / 60, bot(sim))
        gate = next((g for g in sim.world.lasers if g.opened_at is not None), None)
        if gate is not None and gate.rearmed:
            break
    assert gate is not None and gate.rearmed
    assert sim.player.world_x - sim.player.width / 2 - gate.x > sim.LASER_REARM_PX - 10


# ---- the twist: the dash and slowing down ---------------------------------------------

def test_held_from_its_cue_the_dash_is_back_for_the_second_spikes():
    sim = _at(_sim(), _i('dash'))
    seen = _play(sim, Bot(), frames=3000, until=lambda s, ev: s.section > _i('dash'))
    assert ('clear', _i('dash') + 1) in seen and not [e for e in seen if e[0] == 'respawn'], seen


def test_let_go_at_once_the_dash_is_not_back_and_it_says_why():
    sim = _at(_sim(), _i('dash'))
    seen = _play(sim, Bot(tap_holdback=True), frames=3000, until=lambda s, ev: ev['tutorial'] == 'respawn')
    assert seen and seen[-1] == ('respawn', _i('dash'))
    assert sim.prompt() == tut.SPIKE_HINTS['spikes_tired']


# ---- success, said; what is left, shown -----------------------------------------------

def test_each_thing_done_is_said():
    sim = _sim()
    said = []
    bot = Bot()
    for _ in range(1500):
        ev = sim.step(1 / 60, bot(sim))
        if ev['say']:
            said.append(ev['say'])
        if sim.section > 0:
            break
    assert said.count(tut.SUCCESS_WORDS['jump']) == 3 and said[-1] == tut.CLEAR_WORDS


def test_the_tracker_counts_what_the_section_asks_for():
    sim = _at(_sim(), _i('threats'))
    assert sim.tracker() == (("SHOT", 0, 2), ("BOMB", 0, 2))
    sim.done['dodge_shot'] = 3
    assert sim.tracker()[0] == ("SHOT", 2, 2)


def test_a_line_whose_thing_is_done_goes_quiet():
    """SHOOT IT came back over the runner after it had been shot, as if it had not worked."""
    i = _i('phantom')
    line = next(pr for pr in tut.COURSE[i].prompts if tut.prompt_need(pr) == 'stun')
    sim = _at(_sim(), i)
    sim.player.world_x = tut.section_start(i) + line[0] + 10
    assert sim.prompt() == line[1:3]
    sim.done['stun'] = 2
    assert sim.prompt() != line[1:3]


def test_a_test_beat_says_nothing():
    sim = _sim()
    sim.player.world_x = tut.section_start(0) + tut.COURSE[0].prompts[-1][0] + 10
    assert sim.prompt() is None


# ---- sent back: a moment, a checkpoint, a hint ----------------------------------------

def test_a_fall_is_held_a_moment_then_puts_you_back_before_the_pit_with_full_pips():
    sim = _sim()
    gap = next(o for k, o, *_ in tut.COURSE[0].pieces if k == 'gap')
    x0 = tut.section_start(0)
    sim.player.world_x = x0 + gap + 20
    sim.player.health = 2
    sim.player.y = game.HEIGHT + 400
    ev = _step(sim)
    assert ev['tutorial'] == 'failed' and ev['died'] is False and sim.failing is not None
    frame = sim.frame
    ev = _through_the_failure(sim)
    assert sim.frame == frame                           # nothing moved while it was held
    assert sim.player.world_x == pytest.approx(x0 + tut.checkpoint(0, gap + 20, game.TutorialSim.LASER_ZONE_PX))
    assert sim.player.world_x > x0 + tut.RESPAWN_AT
    assert sim.player.health == sim.player.max_health


def test_what_was_done_before_the_checkpoint_still_counts():
    sim = _sim()
    sim.done['jump'] = 1
    sim.player.world_x = tut.section_start(0) + 1300
    sim.player.y = game.HEIGHT + 400
    _step(sim)
    _through_the_failure(sim)
    assert sim.done['jump'] == 1


def test_a_zap_while_learning_to_slow_down_sends_you_back_with_its_hint():
    sim = _at(_sim(), _i('holdback'))
    seen = _play(sim, Bot(skip='holdback'), frames=1500, until=lambda s, ev: ev['tutorial'] == 'respawn')
    assert seen[-1] == ('respawn', _i('holdback'))
    assert sim.player.health == sim.player.max_health
    assert sim.prompt() == tut.GATE_HINT['laser_gate']


def test_a_fall_says_whether_it_was_early_or_late():
    i = _i('jump')
    s = tut.COURSE[i]
    gap, w = next((o, w) for k, o, *w in s.pieces if k == 'gap')
    x0 = tut.section_start(i)
    for x, kind in ((x0 + gap + 10, 'short'), (x0 + gap + w[0] + 60, 'over')):
        sim = _sim()
        sim._stood_at, sim._took_off = x0 + gap - 10, True
        sim.player.world_x, sim.player.y = x, game.HEIGHT + 400
        _step(sim)
        _through_the_failure(sim)
        assert sim.prompt() == s.hints[kind], kind
    sim.player.world_x = x0 + gap + w[0] + 300
    assert sim.prompt() != s.hints['over']


def test_reaching_the_end_with_something_missed_goes_back_to_that_beat():
    i = _i('phantom')
    sim = _at(_sim(), i)
    sim.done['stun'] = 2
    sim._fired |= set(tut.COURSE[i].cues)
    sim.player.world_x = tut.section_start(i) + tut.COURSE[i].length - 3
    _step(sim)
    _through_the_failure(sim)
    at = sim.player.world_x - tut.section_start(i)
    assert tut.COURSE[i].need_at['perfect'] - tut.CHECKPOINT_BACK_PX <= at < tut.COURSE[i].need_at['perfect']
    assert sim.done['stun'] == 2                    # what was done stays done
    action, words = sim.prompt()
    assert words.startswith("NOT YET: PERFECT DASH")


def test_skip_and_restart_section():
    sim = _sim()
    sim.skip_section()
    assert sim.section == 1 and tut.section_index_at(sim.player.world_x) == 1
    start = sim.player.world_x
    for _ in range(60):
        _step(sim, {HOLDBACK})
    sim.restart_section()
    assert sim.section == 1 and sim.player.world_x == pytest.approx(start) and not sim.done
    _at(sim, len(tut.COURSE) - 1).skip_section()
    assert sim.finished


# ---- the threats and the Phantom --------------------------------------------------

def test_the_gun_comes_first_and_the_bomber_after():
    i = _i('threats')
    sim = _at(_sim(), i)
    assert sim.cyber_gun.appear_time != float('inf') and sim.heli_bomber.appear_time == float('inf')
    sim.player.world_x = tut.section_start(i) + tut.COURSE[i].threat_from['heli'] + 5
    _step(sim)
    assert sim.heli_bomber.appear_time != float('inf')


def test_the_threats_section_needs_you_to_get_by_shots_and_bombs():
    sim = _at(_sim(), _i('threats'))
    assert not sim.needs_met()
    sim._fired |= set(tut.COURSE[_i('threats')].cues)        # its lesson under way
    gun, p = sim.cyber_gun, sim.player
    gun.projectiles.append(gun.shot(p.world_x - 60, p.y - 200.0, -5.5, life=100))
    _step(sim)
    assert sim.done['dodge_shot'] == 1
    bomb = game.HeliBomb(p.world_x + 600, 70, p.world_x + 600, game.GROUND_Y)
    sim.heli_bomber.bombs.append(bomb)
    for _ in range(sim.LESSON_BOMB_FALL_FRAMES + 2):
        _step(sim)
    assert sim.done['dodge_bomb'] == 1


def test_every_shot_that_goes_by_counts_even_one_made_where_the_last_was_freed():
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
        _step(sim)
    assert sim.done['dodge_shot'] == 0 and p.health < p.max_health


def test_the_phantom_stays_where_you_can_see_it():
    sim, bot = _at(_sim(), _i('phantom')), Bot()
    on, frames = 0, 0
    for _ in range(6000):
        if sim.section != _i('phantom') or sim.finished:
            break
        sim.step(1 / 60, bot(sim))
        frames += 1
        sx = sim.enemy.world_x - sim.camera.x
        on += -20 < sx < game.WIDTH
    assert frames > 200 and on / frames > 0.95, f"on screen {on}/{frames}"


def test_climbing_the_second_bulkhead_is_asked_for_and_counted():
    """Its climb was optional: the gate opened halfway up it, and GATE OPEN replaced CLIMB IT."""
    s = tut.COURSE[_i('breakthrough')]
    assert ('climb', 1) in s.needs
    sim = _at(_sim(), _i('breakthrough'))
    seen = _play(sim, Bot(), frames=2000, until=lambda s_, ev: ev['tutorial'] == 'clear')
    assert ('clear', _i('breakthrough') + 1) in seen


# ---- the chase: the test, at a run's rules, against the clock -----------------------

def test_the_chase_is_run_against_the_clock():
    sim = _at(_sim(), _i('chase'))
    assert sim.enemy.active and sim.chase_frames == 0
    for _ in range(90):
        _step(sim)
    assert sim.chase_frames == 90


def test_the_chase_brings_in_the_gun_and_the_bomber_it_taught():
    s = tut.COURSE[_i('chase')]
    assert {'gun', 'heli', 'phantom'} <= s.threats


def test_in_the_chase_a_hit_costs_a_pip_and_you_go_on():
    sim = _at(_sim(), _i('chase'))
    p = sim.player
    x = p.world_x
    p.take_hit(1, 'spikes')
    ev = _step(sim)
    assert ev['tutorial'] is None and p.health == p.max_health - 1 and p.world_x > x


def test_in_the_chase_a_fall_costs_a_pip_and_lands_you_past_the_pit():
    sim = _at(_sim(), _i('chase'))
    gap, w = next((o, w) for k, o, *w in tut.COURSE[_i('chase')].pieces if k == 'gap')
    x0, p = tut.section_start(_i('chase')), sim.player
    for _ in range(5):
        _step(sim)
    p.world_x, p.y = x0 + gap + 20, game.HEIGHT + 400
    _step(sim)
    assert p.health == p.max_health - 1 and p.world_x > x0 + gap + w[0]


def test_in_the_chase_the_last_pip_puts_you_back_and_the_clock_runs_on():
    sim = _at(_sim(), _i('chase'))
    bot = Bot()
    for _ in range(600):
        sim.step(1 / 60, bot(sim))
    frames, x = sim.chase_frames, sim.player.world_x
    sim.player.health = 0
    _step(sim)
    ev = _through_the_failure(sim)
    assert ev['died'] is False and sim.player.world_x < x and sim.player.health == sim.player.max_health
    assert sim.chase_frames > frames + sim.FAIL_FRAMES - 5


def test_finishing_the_chase_keeps_its_time():
    sim = _at(_sim(), _i('chase'))
    _play(sim, Bot())
    assert sim.finished and sim.chase_time == pytest.approx(sim.chase_frames / 60 + sim.chase_penalty_s)


# ---- the shell: playing it inside the game ------------------------------------------

import json
import os


@pytest.fixture
def shell():
    g = game.Game()
    g.state = game.STATE_MENU
    return g


def _drive(g, bot, frames=40000):
    g.input.game_keys = lambda pressed: bot(g.sim)
    g._trap_aim_input = lambda: bot.aim         # where it aims, as the mouse would say
    for _ in range(frames):
        g.update(1 / 60)
        if g.state != game.STATE_PLAYING:
            break


def _saved():
    with open(game.SAVE_FILE) as f:
        return json.load(f)


def test_finishing_it_the_first_time_saves_that_its_best_and_a_first_upgrade(shell):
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
    assert after.pop('tutorial_done') is True and after.pop('tutorial_paid') is True
    assert after.pop('tutorial_best') == pytest.approx(g.tutorial_time, abs=0.02)
    assert after.pop('total_coins') == 500 + tut.FIRST_FINISH_COINS
    for key in ('tutorial_done', 'tutorial_paid', 'tutorial_best', 'total_coins', 'signature'):
        before.pop(key, None)
    after.pop('signature')
    assert after == before
    assert not os.path.exists(game.RUNS_FILE)


def test_winning_the_chase_holds_escaped_a_moment_before_the_end_card(shell):
    g = shell
    g.start_tutorial()
    _at(g.sim, _i('chase'))
    bot = Bot()
    g.input.game_keys = lambda pressed: bot(g.sim)
    for _ in range(6000):
        g.update(1 / 60)
        if g.sim.finished:
            break
    assert g.state == game.STATE_PLAYING and g._escape_frames is not None
    g.draw()
    for _ in range(g.ESCAPE_FRAMES):
        g.update(1 / 60)
    assert g.state == game.STATE_TUTORIAL_END


def test_a_second_finish_pays_nothing_and_keeps_the_better_time(shell):
    g = shell
    g.tutorial_paid, g.tutorial_best, g.total_coins = True, 1.0, 100
    g.start_tutorial()
    _drive(g, Bot())
    assert g.state == game.STATE_TUTORIAL_END
    assert g.total_coins == 100 and g.tutorial_best == 1.0


def test_quitting_mid_tutorial_banks_nothing(shell):
    g = shell
    g.total_coins, g.high_score = 500, 1234
    g.start_tutorial()
    g.player.coins, g.sim.score = 40, 99999
    g._save()
    assert _saved()['total_coins'] == 500 and _saved()['high_score'] == 1234
    assert g.total_coins == 500


def test_no_tip_is_retired_by_the_tutorial(shell):
    g = shell
    g.tips_done = set()
    g.start_tutorial()
    _drive(g, Bot(), frames=900)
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
    assert g.sim.calendar and not g.sim.cyber_gun.active      # the run's own calendar brings its threats
    assert not g.player.aero_dash and g.player.dash_cooldown_max == game.DASH_COOLDOWN_STARTER
    assert g.player.can_trap                         # the run's own loadout: the trap is the player's


def test_the_tutorial_never_offers_a_continue(shell):
    g = shell
    g.start_tutorial()
    g.revives = 3
    g.player.health = 0
    g.input.game_keys = lambda pressed: Keys(set())
    for _ in range(game.TutorialSim.FAIL_FRAMES + 3):
        g.update(1 / 60)
    assert g.state == game.STATE_PLAYING and g.player.health == g.player.max_health


# ---- what the player sees -----------------------------------------------------------

def _running(g):
    g.start_tutorial()
    g._runin = 0
    g.input.game_keys = lambda pressed: Keys(set())
    g.update(1 / 60)
    return g


def _drawn_prompts(g, monkeypatch):
    drawn = []

    def fake(action, words, alpha=255, behind=False, big=False, pulse=0.0, why=None):
        drawn.append((action, words, alpha, big))
        return 0, 0, 100, 40
    monkeypatch.setattr(g, "_draw_prompt", fake)
    g.draw()
    return drawn


def test_the_tutorial_prompt_is_drawn_over_the_runner(shell, monkeypatch):
    g = _running(shell)
    g._prompt_since -= 1
    drawn = _drawn_prompts(g, monkeypatch)
    cue = tut.COURSE[0].cues[0]
    assert [d[:2] for d in drawn] == [(cue.action, cue.ahead)]


def test_while_the_world_waits_its_prompt_is_big_and_up_at_once(shell, monkeypatch):
    g = _running(shell)
    while g.sim.frozen is None:
        g.update(1 / 60)
    for _ in range(3):
        g.update(1 / 60)
    cue = g.sim.frozen
    assert _drawn_prompts(g, monkeypatch) == [(cue.action, cue.words, 255, True)]


def test_the_world_waiting_is_staged_bars_and_a_marker_and_heard(shell, monkeypatch):
    g = _running(shell)
    played = []
    monkeypatch.setattr(g.sound, "play", lambda name, *a, **k: played.append(name))
    while g.sim.frozen is None:
        g.update(1 / 60)
    for _ in range(10):
        g.update(1 / 60)
    assert 'beep_high' in played
    brackets = []
    monkeypatch.setattr(g, "_draw_brackets", lambda r, colour, **k: brackets.append(r))
    g.draw()
    assert brackets
    top = game.screen.get_at((game.gfx.px(game.WIDTH // 2), game.gfx.px(4)))
    assert sum(top[:3]) < 60                        # the bar across the top


def test_the_trap_s_wait_shows_both_its_keys_as_keycaps(shell):
    """It was a line of plain text, the one wait with no key to see: the hardest input of all."""
    g = _running(shell)
    g.sim.frozen = next(c for c in tut.COURSE[_i('trap')].cues if c.action == 'trap')
    hold, throw = g._trap_keys()
    g._tut_keys = Keys(set())
    assert [(c[0], c[1]) for c in g._cue_caps()] == [(hold, "HOLD"), (throw, "PRESS")]
    assert [c[2] for c in g._cue_caps()] == [False, False]
    g._tut_keys = Keys({HOLDBACK})
    assert [c[2] for c in g._cue_caps()] == [True, False]       # held: lit, and on to the press
    g.draw()


def test_a_hold_draws_a_meter_under_its_prompt(shell, monkeypatch):
    g = _running(shell)
    g.sim.holding = ('dash', None)
    g.sim.player.dash_cooldown, g.sim.player.dash_cooldown_now = 100, 300
    bars = []
    real = game.gfx.rect
    monkeypatch.setattr(game.gfx, "rect", lambda surf, col, r, *a, **k: bars.append((col, r)) or real(surf, col, r, *a, **k))
    drawn = _drawn_prompts(g, monkeypatch)
    assert drawn[0][:2] == ('holdback', "KEEP HOLDING") and drawn[0][3]
    fills = [r for col, r in bars if col == game.NEON_GREEN]
    assert fills and abs(fills[-1][2] - int(100 * (1 - 100 / 300))) <= 1


def test_what_you_did_is_said_over_the_runner(shell, monkeypatch):
    g = _running(shell)
    g._tut_say = ("NICE", g.game_time, game.NEON_GREEN)
    texts, real = [], game.text_surface
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: texts.append(str(text)) or real(text, *a, **k))
    g.draw()
    assert "NICE" in texts


def test_the_bar_a_cue_is_about_is_lit_with_its_name(shell, monkeypatch):
    g = _running(shell)
    g.sim.frozen = tut.COURSE[_i('dash')].cues[0]
    texts, real = [], game.text_surface
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: texts.append(str(text)) or real(text, *a, **k))
    g.draw()
    assert "YOUR DASH BAR" in texts


def test_a_respawn_says_checkpoint_rather_than_naming_the_section_again(shell):
    g = _running(shell)
    card = g._tutorial_card
    g.sim.player.health = 0
    for _ in range(game.TutorialSim.FAIL_FRAMES + 3):
        g.update(1 / 60)
    assert g._tutorial_card == card and g._tut_say[0] == "CHECKPOINT"


def test_each_section_is_named_as_you_reach_it(shell):
    g = _running(shell)
    assert g._tutorial_card[:2] == (0, 'start')
    assert g._banner_wanted('tutorial') and not g._banner_wanted('cue')
    g.sim.done['jump'], g.sim.met_at = 3, 0
    g.sim.player.world_x = tut.section_start(0) + tut.last_obstacle_end(0) + tut.CLEAR_AFTER_PX + 5
    g.update(1 / 60)
    assert g.sim.section == 1 and g._tutorial_card[:2] == (1, 'start')
    g.draw()


def test_the_hud_leaves_out_what_the_tutorial_never_teaches(shell):
    g = _running(shell)
    st = g._hud_state()
    assert not st.show_combo and st.effects == []
    assert g._hint_bar_alpha() == 0.0


def test_the_pause_menu_in_the_tutorial_offers_the_section_options(shell):
    g = _running(shell)
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE, mod=0, unicode="", scancode=0))
    assert g.state == game.STATE_PAUSED and g._pause_menu_now() is g.tutorial_pause_menu
    assert list(g.tutorial_pause_menu.buttons) == ['resume', 'restart', 'skip', 'leave']
    g.draw()
    g.leave_tutorial('menu')
    g.start_game()
    g.state = game.STATE_PAUSED
    assert g._pause_menu_now() is g.pause_menu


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
    assert g.sim.player.world_x == tut.section_start(0) + tut.RESPAWN_AT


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


def _shown_rows(menu):
    return [k for k, b in menu.buttons.items() if not b.get('hidden')]


@pytest.mark.parametrize("button, state", [('play', game.STATE_MODES), ('shop', game.STATE_SHOP),
                                           ('menu', game.STATE_MENU)])
def test_the_end_card_leads_to_play_shop_and_menu(shell, button, state):
    g = _to_the_end(shell)
    assert g.tutorial_done
    g.draw()
    g.tutorial_end_menu.activate(button)
    assert g.state == state and not g.tutorial


def test_a_skipped_chase_has_no_time_and_pays_nothing(shell):
    g = shell
    g.total_coins = 0
    _to_the_end(g)
    assert g.total_coins == 0 and g.tutorial_best is None
    assert _shown_rows(g.tutorial_end_menu) == ['play', 'again', 'shop', 'menu']


def test_the_first_finish_s_end_card_leads_with_spending_the_coins(shell):
    g = shell
    g.start_tutorial()
    _at(g.sim, _i('chase'))
    _drive(g, Bot())
    assert g.state == game.STATE_TUTORIAL_END and g.tutorial_paid_now
    assert _shown_rows(g.tutorial_end_menu) == ['upgrade', 'play', 'again', 'menu']
    g.tutorial_end_menu.activate('upgrade')
    assert g.state == game.STATE_SHOP


def test_the_end_card_runs_the_chase_again(shell):
    g = _to_the_end(shell)
    g.tutorial_end_menu.activate('again')
    assert g.tutorial and g.sim.section == _i('chase') and g.sim.chase_frames == 0
    assert g.state in (game.STATE_PLAYING, game.STATE_COUNTDOWN)


def _end_texts(g, monkeypatch):
    texts, real = [], game.text_surface
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: texts.append(str(text)) or real(text, *a, **k))
    g.draw()
    return " | ".join(texts)


def test_the_end_card_shows_the_medal_the_time_and_the_coins(shell, monkeypatch):
    g = _to_the_end(shell)
    t = round(tut.CHASE_PAR[0][1] - 0.3, 1)
    g.tutorial_time, g._tutorial_best_before, g.tutorial_paid_now = t, t + 5, True
    g._end_since = -10_000
    joined = _end_texts(g, monkeypatch)
    assert f"GOLD  {t:.1f} s" in joined and "NEW BEST" in joined and f"+{tut.FIRST_FINISH_COINS:,} COINS" in joined


def test_a_first_ever_time_is_not_called_a_new_best(shell, monkeypatch):
    g = _to_the_end(shell)
    (_, gold), (_, silver), (_, bronze) = tut.CHASE_PAR
    g.tutorial_time, g._tutorial_best_before = bronze - 1, None
    joined = _end_texts(g, monkeypatch)
    assert "NEW BEST" not in joined and f"BRONZE  {bronze - 1:.1f} s" in joined
    assert f"SILVER IS UNDER {silver:.1f} s" in joined           # the medal one up, not gold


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
        while g.sim.frozen is None:
            g.update(1 / 60)
        g.draw()                                    # the world waiting
        g.sim.frozen = None
        g.sim.player.health = 0
        g.update(1 / 60)
        g.draw()                                    # a failure, held
        _at(g.sim, _i('chase'))
        g.draw()                                    # THE CHASE's bar and finish line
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


def test_the_hud_shows_the_section_not_metres_or_score(shell):
    g = shell
    g.start_tutorial()
    g._tutorial_card = (0, 'start', g.game_time - g.TUTORIAL_CARD_S - 1)
    big, small = g._hud_centre()
    assert big == tut.COURSE[0].title
    assert 'SCORE' not in small and not big.endswith(' m')


def test_the_hud_shows_the_chase_s_clock(shell):
    g = shell
    g.start_tutorial()
    _at(g.sim, _i('chase'))
    g.sim.chase_frames = 60 * 12 + 30
    big, small = g._hud_centre()
    assert big == tut.COURSE[_i('chase')].title and small == "12.5 s"


# ---- from reviews and play ----------------------------------------------------------

def test_a_section_entered_from_the_pause_menu_has_its_street_at_once():
    sim = _sim()
    for i in range(1, len(tut.COURSE)):
        sim.skip_section()
        x = sim.player.world_x
        assert any(pl.x <= x <= pl.x + pl.width and pl.y == game.GROUND_Y for pl in sim.world.platforms), i


def test_a_daily_run_before_the_tutorial_leaves_no_ghost_or_best_in_it(shell, monkeypatch):
    g = shell
    g.ranked = True
    g.stats['best_by_mode'] = {g.settings['mode']: 8}
    g.start_tutorial()
    assert not g.ranked
    posts, real = [], game.text_surface
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: posts.append(text) or real(text, *a, **k))
    g._runin = 0
    g.draw()
    assert not [t for t in posts if 'BEST' in str(t).upper()], posts


def test_no_tip_or_section_mentions_sprint(shell):
    course = [str(x) for s in tut.COURSE for x in (s.key, s.title, s.prompts, s.needs, s.cues)]
    tips = [str(x) for x in (shell.TIP_ORDER, shell.TIP_TEXT)]
    phantoms = ", ".join(game.ChaserEnemy.ACTIONS)
    guide = [line for _, _, lines in shell._get_guide_sections() for line in lines if phantoms not in line]
    assert 'sprint' not in tut.NEED_KINDS
    assert not [t for t in course + tips + guide if 'SPRINT' in t.upper()]


def test_the_double_jump_blocks_are_walls_you_can_see():
    world = game.TutorialWorld()
    x0 = tut.section_start(_i('double_jump'))
    end = x0 + tut.COURSE[_i('double_jump')].length
    for c in range(0, end // game.CHUNK_WIDTH + 1):
        world.generate_chunk(c)
    walls = [o for o in world.obstacles if o.otype == 'barrier' and x0 < o.x < end]
    assert len(walls) == 2 and all(o.height == 180 for o in walls)


def test_a_bulkhead_in_the_tutorial_is_the_real_one():
    world = game.TutorialWorld()
    x0 = tut.section_start(_i('breakthrough'))
    end = x0 + tut.COURSE[_i('breakthrough')].length
    for c in range(0, end // game.CHUNK_WIDTH + 1):
        world.generate_chunk(c)
    steps = [o for o in world.obstacles if o.group and o.group[0] == 'bulkhead' and x0 < o.x < end]
    assert len(steps) == 2 * game.BULKHEAD_STEPS
    assert len({o.group for o in steps}) == 2


def test_a_laser_gate_in_the_tutorial_is_the_real_one():
    world = game.TutorialWorld()
    x0 = tut.section_start(_i('holdback'))
    end = x0 + tut.COURSE[_i('holdback')].length
    for c in range(0, end // game.CHUNK_WIDTH + 1):
        world.generate_chunk(c)
    gates = [g for g in world.lasers if x0 < g.x < end]
    lasers = [p for p in tut.COURSE[_i('holdback')].pieces if p[0] == 'laser']
    assert len(gates) == len(lasers) >= 2 and all(isinstance(g, game.LaserGate) for g in gates)


def test_a_power_up_taken_ends_with_its_section():
    sim = _sim()
    sim.player.shield_timer = 500
    sim.skip_section()
    assert sim.player.shield_timer == 0


def test_the_breakthrough_prompt_names_its_key(shell):
    assert shell.action_label('breakthrough') == 'B'


def test_an_opening_line_goes_quiet_once_what_it_names_is_behind_you():
    """SPIKES AHEAD stayed up over the street after the spikes, until the next line.  Past them,
    the next move is what is said: the refill, ahead of its own point."""
    i = _i('dash')
    sim = _at(_sim(), i)
    first = next(o for k, o, *_ in tut.COURSE[i].pieces if k == 'spikes')
    sim.player.world_x = tut.section_start(i) + first + 120
    refill = tut.COURSE[i].cues[1]
    assert sim.prompt() == (refill.action, refill.words) and sim.prompt() != tut.COURSE[i].prompts[0][1:3]


def test_the_end_card_lights_its_first_row(shell):
    g = _to_the_end(shell)
    assert g.tutorial_end_menu.selected == _shown_rows(g.tutorial_end_menu)[0]


# ---- round three of the judging: its pace, a chase with stakes, words true to the screen ----

from phantom_chase import trap as traps


def _something_on(sim, since_say):
    """Is there something to read, do or see now?  A wait, a hold, a failure, a word just said,
    an obstacle coming, a shot or bomb in the air, the Phantom winding up or down, a trap or its
    mark: the tutorial may never go long without one."""
    p, e = sim.player, sim.enemy
    if sim.frozen is not None or sim.holding is not None or sim.failing is not None or since_say < 60:
        return True
    if any(o.active and -60 < o.get_rect().left - p.world_x < 520 for o in sim.world.obstacles):
        return True
    if any(-60 < g0 - p.world_x < 520 for g0, _ in sim.world.gaps):
        return True
    if any(-60 < g.x - p.world_x < 720 for g in sim.world.lasers):
        return True
    if sim.cyber_gun.projectiles or any(b.falling for b in sim.heli_bomber.bombs):
        return True
    if e.active and (e.telegraph or e.stunned > 0 or e.jammed > 0):
        return True
    return sim.trap is not None or sim.trap_aiming or sim.mark_x is not None


def _clean_run():
    sim, bot = _sim(), Bot()
    frames, quiet, longest, since_say = 0, 0, (0, None), 999
    while not sim.finished and frames < 40000:
        ev = sim.step(1 / 60, bot(sim))
        frames += 1
        since_say = 0 if ev['say'] else since_say + 1
        quiet = 0 if _something_on(sim, since_say) else quiet + 1
        if quiet > longest[0]:
            longest = (quiet, tut.COURSE[min(sim.section, len(tut.COURSE) - 1)].key)
    return sim, frames, longest


def test_a_clean_run_of_it_all_takes_about_a_minute():
    """112 s in the second judging, and 110 s in the first: it asked for about 75 s, reading included.
    Aman then found it too fast for a new player, and the lessons slowed (tut.pace): a little over."""
    sim, frames, _ = _clean_run()
    assert sim.finished and frames / 60 <= 85, frames / 60


def test_no_stretch_of_it_goes_more_than_a_second_and_a_half_with_nothing_on():
    """About 20 s of it was empty street: before the gun's first shot, waiting on a second bomb,
    between the Phantom's wind-ups, under two lines of text about the trap."""
    _, _, (quiet, where) = _clean_run()
    assert quiet <= 90, (quiet / 60, where)


def test_the_chase_clock_stops_at_the_finish_and_nothing_hurts_you_after_it():
    """ESCAPED! 27.9 s counted on to 29.5 s under the banner, and the runner was bombed past the line."""
    sim = _at(_sim(), _i('chase'))
    _play(sim, Bot())
    t, health, gap = sim.chase_time, sim.player.health, sim.player.world_x - sim.enemy.world_x
    for _ in range(200):
        _step(sim)
    assert sim.chase_time == t and sim.player.health == health
    assert not sim.cyber_gun.active and not sim.heli_bomber.active and not sim.heli_bomber.bombs
    assert sim.player.world_x - sim.enemy.world_x > gap + 200       # left behind: escaped


def test_a_hit_in_the_chase_costs_time():
    sim = _at(_sim(), _i('chase'))
    for _ in range(10):
        _step(sim)
    before = sim.chase_clock()
    sim.player.take_hit(1, 'spikes')
    ev = _step(sim)
    assert sim.chase_clock() == pytest.approx(before + 1 / 60 + tut.CHASE_HIT_PENALTY_S)
    assert ev['penalty'] == tut.CHASE_HIT_PENALTY_S


def test_in_the_chase_the_phantom_closes_in_unless_you_fight_it():
    """On a fixed leash it sat 100-200 px behind all the way: there was nothing to escape."""
    sim = _at(_sim(), _i('chase'))
    start = sim.chase_leash
    for _ in range(240):
        _step(sim)
    assert sim.chase_leash < start - 20
    e, closed = sim.enemy, sim.chase_leash
    for n in range(240):
        _step(sim, {SHOOT} if n % 2 else set())
        if e.stun_count:
            break
    assert e.stun_count and sim.chase_leash > closed + tut.CHASE_PUSH_PX / 2


def test_the_chase_has_no_power_up_it_never_taught():
    """A shield bubble made the runner untouchable through most of the final test."""
    assert not [p for p in tut.COURSE[_i('chase')].pieces if p[0] == 'powerup']


def test_a_sloppy_chase_misses_gold():
    """Gold came free: six hits cost under two seconds."""
    sim = _at(_sim(), _i('chase'))
    _play(sim, Bot(tap_holdback=True))
    assert sim.finished and tut.medal(sim.chase_time) != 'GOLD', sim.chase_time


def test_a_pit_fall_in_a_lesson_costs_no_pips():
    """All six pips went out as it fell: it read as a death."""
    sim = _sim()
    gap = next(o for k, o, *_ in tut.COURSE[0].pieces if k == 'gap')
    sim.player.world_x, sim.player.y = tut.section_start(0) + gap + 20, game.HEIGHT + 400
    ev = _step(sim)
    assert ev['tutorial'] == 'failed' and sim.player.health == sim.player.max_health


def test_running_off_an_edge_without_jumping_says_so():
    """YOU JUMPED TOO EARLY, to a player who never jumped."""
    i, s = _i('jump'), tut.COURSE[_i('jump')]
    gap = next(o for k, o, *_ in s.pieces if k == 'gap')
    sim = _sim()
    sim._fired |= set(s.cues)
    sim.player.world_x = tut.section_start(i) + gap - 60
    for _ in range(120):
        if _step(sim)['tutorial'] == 'failed':
            break
    _through_the_failure(sim)
    assert sim.prompt() == s.hints['nojump']


def test_failing_with_the_dash_recharging_puts_you_back_with_it_still_recharging():
    """YOUR DASH WAS STILL RECHARGING was said over a full bar: the respawn had refilled it."""
    i = _i('dash')
    sim = _at(_sim(), i)
    _play(sim, Bot(tap_holdback=True), frames=3000, until=lambda s, ev: ev['tutorial'] == 'respawn')
    assert sim.player.dash_cooldown > 0 and sim.prompt() == tut.SPIKE_HINTS['spikes_tired']
    seen = _play(sim, Bot(), frames=1500, until=lambda s, ev: s.section > i)
    assert ('clear', i + 1) in seen and ('respawn', i) not in seen, seen


def test_a_bomb_counts_as_missed_only_with_clear_space_between_you():
    """IT MISSED came up with the blast drawn on the runner's feet."""
    sim = _at(_sim(), _i('threats'))
    p = sim.player
    for d, counted in ((game.BOMB_BLAST_RADIUS + 10, 0), (game.BOMB_BLAST_RADIUS + sim.BOMB_CLEAR_PX + 5, 1)):
        b = game.HeliBomb(p.world_x, 70, p.world_x, game.GROUND_Y)
        b.exploded, b.world_x, b.y = True, p.world_x + d, p.y - p.height // 2
        sim.heli_bomber.bombs[:] = [b]
        sim.done['dodge_bomb'] = 0
        sim._count_got_past()
        assert sim.done['dodge_bomb'] == counted, d


def test_held_under_a_lesson_s_bomb_it_lands_well_ahead():
    sim, bot, gaps = _at(_sim(), _i('threats')), Bot(), []
    for _ in range(3000):
        sim.step(1 / 60, bot(sim))
        gaps += [b.world_x - sim.player.world_x for b in sim.heli_bomber.bombs
                 if b.exploded and b.explosion_timer == 0]
        if sim.section != _i('threats'):
            break
    assert len(gaps) >= 2 and min(gaps) >= 200 * tut.pace(_i('threats')), gaps    # as far ahead in time


def test_the_laser_practice_line_shows_only_near_a_laser_still_on():
    """HOLD TO SLOW DOWN ON THE ARROWS stayed up over an empty street, and under LASER OFF: LET GO."""
    i = _i('holdback')
    s = tut.COURSE[i]
    line = next(pr for pr in s.prompts if tut.prompt_need(pr) == 'gate')
    x0 = tut.section_start(i)
    sim = _at(_sim(), i)
    sim.done['gate'] = 1
    sim._fired |= set(s.cues)                       # met at the first laser
    beam = sorted(off for k, off, *_ in s.pieces if k == 'laser')[1]
    sim.player.world_x = x0 + beam
    sim.world.update(sim.camera.x, sim.player.world_x)
    gate = next(g for g in sim.world.lasers if abs(g.x - (x0 + beam)) < 5)
    left = gate.zone()[0] - sim.player.width / 2
    far = left - sim.STRIP_NEAR_PX - 40
    assert far - x0 >= line[0]
    sim.player.world_x = far
    assert sim.prompt() is None
    sim.player.world_x = left + 20
    assert sim.prompt() == line[1:3]
    gate.opened_at = sim.frame
    assert sim.prompt() is None


def test_a_stun_before_the_phantom_s_pause_counts_now_it_is_said_from_the_start():
    """STUN was ticked off before SHOOT IT had ever been said, so it once did not count.  Now the
    lesson says to shoot it from its start: done then, it counts, and the pause is not needed."""
    i = _i('phantom')
    sim = _at(_sim(), i)
    shoot = tut.COURSE[i].cues[0]
    _step(sim)
    assert sim.preview() is shoot
    for n in range(200):
        _step(sim, {SHOOT} if n % 2 else set())
        if sim.enemy.stun_count:
            break
    assert sim.enemy.stun_count and sim.done['stun'] == 1
    for _ in range(200):
        _step(sim)
        assert sim.frozen is not shoot


def test_the_phantom_lesson_is_over_in_seconds():
    """10.7 s, nearly half of it waiting for a wind-up placed down the street."""
    i = _i('phantom')
    sim, bot = _at(_sim(), i), Bot()
    for n in range(3000):
        sim.step(1 / 60, bot(sim))
        if sim.section > i:
            break
    assert sim.section > i and n / 60 <= 8.5, n / 60


def test_a_wind_up_missed_comes_again():
    i = _i('phantom')
    sim = _at(_sim(), i)
    sim._fired |= set(tut.COURSE[i].cues)
    tells, was = 0, False
    for _ in range(900):
        _step(sim)
        now = bool(sim.enemy.telegraph)
        tells += now and not was
        was = now
    assert tells >= 2


def test_the_trap_lesson_asks_for_a_throw_aimed_onto_its_mark():
    """Aiming was a line to read, never something done."""
    i = _i('trap')
    assert dict(tut.COURSE[i].needs) == {'jam': 2, 'aim': 1}
    sim = _at(_sim(), i)
    sim._fired |= set(tut.COURSE[i].cues)
    sim.player.can_trap = True
    sim.done['jam'] = 1
    _step(sim)
    mark = sim.mark_x
    assert mark is not None and mark > sim.player.world_x
    for x, counted in ((mark + 120, 0), (mark, 1)):
        sim.trap = traps.Trap(x, game.GROUND_Y - 8, 0.0, 2.0)
        for _ in range(10):
            _step(sim)
        assert sim.done['aim'] == counted, x


def test_the_gun_fires_within_a_second_or_so_of_its_lesson():
    """A GUN SHOOTS FROM AHEAD was up for 3.4 s before any shot."""
    sim = _at(_sim(), _i('threats'))
    for n in range(200):
        _step(sim)
        if sim.cyber_gun.projectiles:
            break
    assert sim.cyber_gun.projectiles and n <= 75, n


def test_a_wait_s_line_is_short_with_its_reason_under_it():
    """STAND ON THE ARROWS AND HOLD TO SLOW DOWN: THE LASER SWITCHES OFF, and two more like it."""
    cues = [c for s in tut.COURSE for c in s.cues]
    for c in cues:
        words = c.words.format(hold="LEFT", throw="F")
        assert len(words) <= 30 and "STAND" not in words, words
        assert c.why is None or len(c.why) <= 44, c.why
    assert sum(1 for c in cues if c.why) >= 5


def test_a_wait_draws_its_reason_under_its_line(shell, monkeypatch):
    g = _running(shell)
    cue = next(c for c in tut.COURSE[_i('holdback')].cues if c.why)
    g.sim.frozen = cue
    whys = []
    monkeypatch.setattr(g, "_draw_prompt", lambda *a, why=None, **k: whys.append(why) or (0, 0, 100, 40))
    g.draw()
    assert whys == [cue.why]


def test_a_success_label_is_cleared_when_the_world_waits(shell):
    """DODGED stayed up over the bomb's wait, STUNNED! over the dash's."""
    g = _running(shell)
    g._tut_say = ("NICE", g.game_time, game.NEON_GREEN)
    while g.sim.frozen is None:
        g.update(1 / 60)
    assert g._tut_say is None


def test_a_success_label_is_cleared_at_a_new_section(shell):
    """JAMMED! was still up as THE CHASE began, PERFECT DASH! as THE TRAP did."""
    g = _running(shell)
    g.sim.done['jump'], g.sim.met_at = 3, 0
    g.sim.player.world_x = tut.section_start(0) + tut.last_obstacle_end(0) + tut.CLEAR_AFTER_PX + 5
    g._tut_say = ("NICE", g.game_time, game.NEON_GREEN)
    g._perfect_at = g.game_time
    g.update(1 / 60)
    assert g.sim.section == 1 and g._tut_say is None and not g._perfect_showing()


def test_the_section_name_is_not_in_the_hud_while_its_card_shows(shell):
    """The top of the HUD, the card and the tracker all named it at once."""
    g = _running(shell)
    assert g._hud_centre()[0] == ""
    g._tutorial_card = (0, 'start', g.game_time - g.TUTORIAL_CARD_S - 0.1)
    assert g._hud_centre()[0] == tut.COURSE[0].title


def test_a_lit_bar_s_name_sits_beside_it_not_on_it(shell):
    """YOUR DASH BAR was printed over the orange Breakthrough bar under it."""
    g = _running(shell)
    g.sim.frozen = tut.COURSE[_i('dash')].cues[0]
    g.draw()
    rects = g._hud_layout.rects
    gauge = rects['dash_gauge']
    label = g._spotlight_label_rect(gauge, game.text_surface("YOUR DASH BAR", 22, game.NEON_YELLOW))
    assert not [k for k, r in rects.items() if r.colliderect(label)], label
    assert label.left > gauge.right and abs(label.centery - gauge.centery) <= gauge.height


def test_the_quiet_line_is_hidden_while_let_go_is_said(shell, monkeypatch):
    """LASER OFF: LET GO sat over a greyed HOLD TO SLOW DOWN ON THE ARROWS."""
    g = _running(shell)
    g._prompt_since -= 1
    g._tut_say = ("LASER OFF: LET GO", g.game_time, game.NEON_GREEN)
    assert _drawn_prompts(g, monkeypatch) == []


def test_what_you_did_is_said_big_enough_to_read_at_speed(shell, monkeypatch):
    """NICE, DODGED and SMASHED! were thin 22 px text over the skyline."""
    g = _running(shell)
    g._tut_say = ("NICE", g.game_time - 0.2, game.NEON_GREEN)
    sizes, real = [], game.text_surface
    monkeypatch.setattr(game, "text_surface",
                        lambda text, size, *a, **k: sizes.append((str(text), size)) or real(text, size, *a, **k))
    g.draw()
    assert max(size for text, size in sizes if text == "NICE") >= 40


def test_a_thing_done_bursts_on_the_runner_and_pops_its_dot(shell):
    g = _running(shell)
    before = len(g.particles.particles)
    g.sim.done['jump'] = 1
    events = g.sim._still()
    events['say'] = tut.SUCCESS_WORDS['jump']
    g._tutorial_said(events)
    assert len(g.particles.particles) > before and g._tracker_pop is not None


def test_a_chase_hit_shows_the_time_it_cost(shell):
    g = _running(shell)
    _at(g.sim, _i('chase'))
    g.update(1 / 60)
    g.sim.player.take_hit(1, 'spikes')
    g.update(1 / 60)
    assert g._tut_say[0] == f"+{tut.CHASE_HIT_PENALTY_S:.1f} s" and g._tut_say[2] == game.NEON_RED


def test_the_chase_bar_shows_the_gap_to_the_phantom(shell):
    g = _running(shell)
    _at(g.sim, _i('chase'))
    sim = g.sim
    sim.player.world_x = (tut.section_start(sim.section) + sim.finish_x()) / 2       # halfway along
    sim.enemy.world_x = sim.player.world_x - 60
    near = g._chase_bar_dots()
    sim.enemy.world_x = sim.player.world_x - 260
    far = g._chase_bar_dots()
    assert near[0] == far[0] and far[0] - far[1] > near[0] - near[1] + 30


def test_the_chase_shows_the_best_medal_still_in_reach(shell):
    g = _running(shell)
    _at(g.sim, _i('chase'))
    (gold, g_par), (silver, s_par), (_, b_par) = tut.CHASE_PAR
    assert g._chase_target() == (gold, g_par)
    g.sim.chase_frames = int(g_par * 60) + 10
    assert g._chase_target() == (silver, s_par)
    g.sim.chase_frames = int(b_par * 60) + 10
    assert g._chase_target() is None


def test_a_laser_still_on_in_the_tutorial_has_its_strip_lit(shell):
    """Its arrows were a dim dark-red row on a dark road."""
    g = _running(shell)
    _at(g.sim, _i('holdback'))
    g.update(1 / 60)
    assert g._strips_to_light()
    for gate in g.sim.world.lasers:
        gate.opened_at = g.sim.frame
    assert not g._strips_to_light()


def test_the_tutorial_reads_the_trap_s_aim(shell, monkeypatch):
    """Its update never read the mouse or the stick: every trap thrown in it was the plain drop."""
    g = _running(shell)
    _at(g.sim, _i('trap'))
    monkeypatch.setattr(g, "_trap_aim_input", lambda: ('point', 300.0, 0.0))
    g.update(1 / 60)
    assert g.sim.trap_aim == ('point', 300.0, 0.0)


# ---- round four of the judging: the trap taught whole, a chase about the Phantom, no repeats ----

def test_a_wait_puts_away_the_section_s_card(shell):
    """Hidden while the world waited, the card came back after it to finish fading: SLOW DOWN,
    THE PHANTOM and THE TRAP each seemed to start again."""
    g = _running(shell)
    assert g._tutorial_card_up()
    while g.sim.frozen is None:
        g.update(1 / 60)
    g.sim.frozen = None
    assert not g._tutorial_card_up()


def test_an_opening_line_retires_once_its_first_wait_is_answered():
    """YOU DON'T STEER came back after the wall, ONE MORE TOOL: THE TRAP after the trap was thrown."""
    for key in ('jump', 'double_jump', 'phantom', 'trap'):
        i = _i(key)
        s = tut.COURSE[i]
        sim = _at(_sim(), i)
        sim._fired.add(s.cues[0])
        sim.player.world_x = tut.section_start(i) + 5
        shown = sim.prompt()
        assert shown is None or shown[1] != s.prompts[0][2], key


def test_the_gun_stops_once_its_lesson_is_done():
    """DODGED, for a shot, came up over the bomb's KEEP HOLDING: two lessons scored at once."""
    sim = _at(_sim(), _i('threats'))
    sim._fired |= set(tut.COURSE[_i('threats')].cues)
    sim.done['dodge_shot'] = 2
    for _ in range(400):
        _step(sim)
        assert not sim.cyber_gun.projectiles


def test_the_tutorial_s_strips_are_short_and_still_switch_the_laser_off():
    """717 px of strip, the run's, left 2-3 s of running under a dark beam after each."""
    world = game.TutorialWorld()
    for c in range(0, tut.course_end() // game.CHUNK_WIDTH + 2):
        world.generate_chunk(c)
    for gate in world.lasers:
        left, right = gate.zone()
        assert right - left <= game.TutorialSim.LASER_ZONE_PX
    assert game.TutorialSim.LASER_ZONE_PX < game.LASER_ZONE_FAR


def test_after_the_first_perfect_dash_the_dash_is_half_back():
    """2.2 s of KEEP HOLDING with nothing else on the screen, waiting on the second wind-up."""
    i = _i('phantom')
    sim, bot = _at(_sim(), i), Bot()
    for _ in range(1500):
        p = sim.player
        ev = sim.step(1 / 60, bot(sim))
        if ev['perfect']:
            assert p.dash_cooldown <= p.dash_cooldown_now // 2 + 1
            return
    raise AssertionError("no perfect dash")


def test_the_trap_lesson_waits_for_an_aim_with_the_arc_drawn():
    """Aimed by the bot before AIM IT could be read: about a second of the hardest input there is."""
    i = _i('trap')
    cue = next(c for c in tut.COURSE[i].cues if c.when == 'mark')
    assert cue.action == 'trap'
    sim = _at(_sim(), i)
    sim._fired |= {c for c in tut.COURSE[i].cues if c.at < cue.at}
    sim.player.can_trap, sim.done['jam'] = True, 1
    assert _to_cue(sim) is cue
    _step(sim)
    assert sim.frozen is cue and sim.trap_aiming          # the arc is up while it waits, held or not


def test_the_trap_lesson_runs_about_eight_seconds_and_jams_twice():
    i = _i('trap')
    assert dict(tut.COURSE[i].needs) == {'jam': 2, 'aim': 1}
    sim, bot = _at(_sim(), i), Bot()
    for n in range(3000):
        sim.step(1 / 60, bot(sim))
        if sim.section > i:
            break
    assert sim.section > i and 4.5 <= n / 60 <= 10.0, n / 60          # with no reading: a player's is longer


def test_the_trap_lesson_says_holding_turns_the_dash_into_a_throw():
    """Holding to slow down with a trap in hand, the dash key throws it: THE CHASE broke the rule
    five sections had built, and nothing said so."""
    cues = tut.COURSE[_i('trap')].cues
    dash = next(c for c in cues if c.action == 'dash')
    said = (dash.words + " " + dash.why).format(hold="LEFT").upper()
    assert "LET GO" in said and "THROW" in said


def test_the_chase_has_wind_ups_to_meet():
    assert len([p for p in tut.COURSE[_i('chase')].pieces if p[0] == 'tell']) >= 2


def test_a_chase_that_never_fights_the_phantom_misses_gold():
    """The scripted run took gold without a shot, a trap or a meant perfect dash."""
    class Ignores(Bot):
        def _keys(self, sim):
            held = super()._keys(sim)
            if sim.frozen is not None:
                return held                     # made to, where the world waits; never after
            if sim.enemy.telegraph:
                held.discard(DASH)
            return held - {SHOOT}
    sim = _at(_sim(), _i('chase'))
    _play(sim, Ignores())
    assert sim.finished and tut.medal(sim.chase_time) != 'GOLD', sim.chase_time


def test_caught_by_the_phantom_in_the_chase_it_is_thrown_back():
    sim = _at(_sim(), _i('chase'))
    for _ in range(10):
        _step(sim)
    sim.chase_leash = 0
    sim.player.take_hit(1, 'phantom')
    _step(sim)
    assert sim.chase_leash >= tut.CHASE_CAUGHT_LEASH_PX - 1


def test_the_chase_says_how_far_behind_the_phantom_is(shell):
    """The two dots on the bar were a few pixels apart."""
    g = _running(shell)
    _at(g.sim, _i('chase'))
    g.sim.enemy.world_x = g.sim.player.world_x - 6 * game.PX_PER_M
    assert g._chase_gap_words() == "IT'S 6 m BEHIND"


def test_the_tracker_is_big_enough_to_read_on_a_bright_sky(shell, monkeypatch):
    """SHOT and BOMB were 14 px grey on the light-blue sky."""
    g = _running(shell)
    _at(g.sim, _i('threats'))
    sizes, real = [], game.text_surface
    monkeypatch.setattr(game, "text_surface",
                        lambda text, size, *a, **k: sizes.append((str(text), size)) or real(text, size, *a, **k))
    g.draw()
    assert min(size for text, size in sizes if text in ("SHOT", "BOMB")) >= 24


def test_after_the_finish_the_phantom_s_distance_marker_is_gone(shell, monkeypatch):
    """A red 6 m, 9 m, 12 m at the edge after ESCAPED!, and on the end card."""
    g = _running(shell)
    _at(g.sim, _i('chase'))
    g.update(1 / 60)
    g.sim.enemy.world_x = g.camera.get_x() - 600
    g.sim.finished = True
    texts, real = [], game.text_surface
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: texts.append(str(text)) or real(text, *a, **k))
    g.draw()
    assert not [t for t in texts if t.endswith(" m")], texts


def test_the_chase_s_gap_words_clear_the_hud(shell):
    """IT'S 3 m BEHIND was drawn over the HUD's panel, left of the bar."""
    g = _running(shell)
    _at(g.sim, _i('chase'))
    g.draw()
    surf = game.text_surface(g._chase_gap_words(), 22, game.NEON_RED)
    at = pygame_rect = game.pygame.Rect(g._chase_gap_at(surf), surf.get_size())
    assert not [k for k, r in g._hud_layout.rects.items() if r.colliderect(pygame_rect)], at


# ---- round five of the judging: success said only when earned, the trap's last beat felt ----

def test_a_jump_counts_once_it_lands_past_what_it_jumped():
    """NICE was drawn over the red cross of a jump that fell short, and its dot stayed filled."""
    i, s = _i('jump'), tut.COURSE[_i('jump')]
    gap = next(o for k, o, *_ in s.pieces if k == 'gap')
    sim = _sim()
    sim._fired |= set(s.cues)
    sim.player.world_x = tut.section_start(i) + gap - round(70 * tut.pace(i))   # a hop goes less far, slower
    said = []
    for n in range(90):
        ev = _step(sim, {JUMP} if n < 3 else set())       # a hop, short of the far side
        said.append(ev['say'])
        if sim.failing is not None:
            break
    assert sim.failing is not None and sim.done['jump'] == 0 and not any(said), said
    wall = next(o for k, o, *_ in s.pieces if k == 'wall')
    sim = _sim()
    sim._fired |= set(s.cues)
    sim.player.world_x = tut.section_start(i) + wall - 90
    counted_at = None
    for n in range(90):
        _step(sim, {JUMP} if n < 16 else set())
        if sim.done['jump'] and counted_at is None:
            counted_at = (sim.player.on_ground, sim.player.world_x - tut.section_start(i))
    assert counted_at is not None and counted_at[0] and counted_at[1] > wall      # on landing, past it


def test_a_failure_clears_what_was_just_said(shell):
    g = _running(shell)
    g._tut_say = ("NICE", g.game_time, game.NEON_GREEN)
    g.sim.player.y = game.HEIGHT + 400
    g.sim._pit = True
    g.update(1 / 60)
    assert g.sim.failing is not None and g._tut_say is None


def test_in_the_tutorial_only_a_wind_up_makes_a_perfect_dash():
    """PERFECT DASH! on plain spike dashes, the Phantom off the screen: it lunged close, or lay
    jammed nearby -- a run's perfect dashes, never taught here."""
    sim = _at(_sim(), _i('chase'))
    for _ in range(40):
        _step(sim)
    p, e = sim.player, sim.enemy
    e.world_x, e.vx, e.telegraph = p.world_x - 60, p.running_speed() + 3, None      # lunging
    assert _step(sim, {DASH})['perfect'] is False
    sim = _at(_sim(), _i('trap'))
    for _ in range(40):
        _step(sim)
    p, e = sim.player, sim.enemy
    e.world_x, e.jammed, e.exposed = p.world_x - 80, 200, True                     # jammed, exposed
    assert _step(sim, {DASH})['perfect'] is False


def test_the_trap_lesson_s_last_wait_comes_while_you_hold():
    """At its wait no one was holding: it was only SHIFT at spikes, the dash lesson again."""
    i = _i('trap')
    cue = next(c for c in tut.COURSE[i].cues if c.action == 'dash')
    assert cue.when == 'held'
    sim, bot = _at(_sim(), i), Bot()
    for _ in range(3000):
        sim.step(1 / 60, bot(sim))
        if sim.frozen is cue:
            break
    assert sim.frozen is cue and sim.player.holdback > 0.5


def test_pressing_the_dash_still_holding_in_that_wait_throws_a_trap_and_says_so():
    i = _i('trap')
    cue = next(c for c in tut.COURSE[i].cues if c.action == 'dash')
    sim, bot = _at(_sim(), i), Bot()
    for _ in range(3000):
        sim.step(1 / 60, bot(sim))
        if sim.frozen is cue:
            break
    thrown = sim.traps_thrown
    ev = _step(sim, {HOLDBACK, DASH})
    assert sim.traps_thrown == thrown + 1 and sim.frozen is cue and sim.trap_charge.ready
    assert "THREW A TRAP" in ev['say']
    _step(sim)
    _step(sim, {DASH})
    assert sim.frozen is None and sim.player.dash_timer > 0


def test_doing_what_the_trap_lesson_says_never_hurts():
    """It ended with a pip lost to the spikes its last wait was for."""
    i = _i('trap')
    sim, bot = _at(_sim(), i), Bot()
    for _ in range(3000):
        health = sim.player.health
        sim.step(1 / 60, bot(sim))
        assert sim.player.health >= health, sim.player.last_hurt_by
        if sim.section > i:
            break
    assert sim.section > i


def test_the_chase_warns_you_once_as_it_closes():
    """The first catch came with only +3.0 s to say what had happened."""
    i = _i('chase')
    cues = tut.COURSE[i].cues
    assert [c.when for c in cues] == ['close']
    sim = _at(_sim(), i)
    while sim.player.world_x - tut.section_start(i) < cues[0].at:
        _step(sim)
    sim.enemy.world_x = sim.player.world_x - 50
    assert _to_cue(sim, frames=5) is cues[0]
    assert sim.prompt()[0] == 'shoot'


def test_a_push_back_shows_on_the_bar_not_over_the_runner(shell):
    """PUSHED BACK! was up in 15 of THE CHASE's 43 frames, over the runner."""
    g = _running(shell)
    _at(g.sim, _i('chase'))
    events = g.sim._still()
    events['pushed'] = True
    g._tutorial_said(events)
    assert g._tut_say is None and g._pushed_at == g.game_time
    g.draw()


def test_a_passed_laser_re_arms_off_the_screen():
    """It fired up white and red on the screen behind the runner, in a lesson about switching it off."""
    sim = _at(_sim(), _i('holdback'))
    bot = Bot()
    for _ in range(1500):
        sim.step(1 / 60, bot(sim))
        gate = next((g for g in sim.world.lasers if g.rearmed), None)
        if gate is not None:
            assert gate.x + game.LaserGate.DEPTH + game.LaserGate.PYLON_W - sim.camera.x < 0
            return
    raise AssertionError("never re-armed")


def test_what_is_said_while_the_world_waits_is_seen_and_a_mistake_is_not_green(shell, monkeypatch):
    """THAT THREW A TRAP was said at age 0 of a clock the wait had stopped: drawn see-through."""
    g = _running(shell)
    g.sim.frozen = next(c for c in tut.COURSE[_i('trap')].cues if c.when == 'held')
    events = g.sim._still()
    events['say'] = game.TutorialSim.THREW_WORDS
    g._tutorial_said(events)
    assert g._tut_say[2] != game.NEON_GREEN
    drawn, real = [], game.text_surface
    monkeypatch.setattr(game, "text_surface",
                        lambda text, size, colour, alpha=255, *a, **k: drawn.append((str(text), alpha)) or real(text, size, colour, alpha, *a, **k))
    g.draw()
    assert [a for t, a in drawn if t.startswith("THAT THREW A TRAP")] and min(a for t, a in drawn if t.startswith("THAT THREW")) > 0



# ---- round six of the judging: the push-back seen, wind-ups clear of the street, the practice laser said ----

def test_a_push_in_the_chase_throws_the_phantom_back_where_you_can_see_it():
    """PUSHED BACK! moved only the leash: nothing happened at the Phantom itself."""
    sim = _at(_sim(), _i('chase'))
    for _ in range(20):
        _step(sim)
    e = sim.enemy
    before = e.world_x
    sim._chase_stakes(True, sim._still())
    assert e.world_x < before                       # on its way back from that frame
    for _ in range(10):
        e._knock()
    assert e.world_x <= before - tut.CHASE_KNOCK_PX + 1


def test_the_push_says_the_ground_gained_in_the_bar_s_own_pill(shell):
    """PUSHED BACK was drawn about 9 px tall over the clock, as "PUSHED BA8.8s"."""
    g = _running(shell)
    _at(g.sim, _i('chase'))
    gained = f"+{round(tut.CHASE_PUSH_PX / game.PX_PER_M)} m"
    assert gained not in g._chase_gap_words()
    g._pushed_at = g.game_time
    assert g._chase_gap_words().endswith(gained)
    drawn, real = [], game.text_surface
    game.text_surface = lambda text, size, colour, *a, **k: drawn.append(str(text)) or real(text, size, colour, *a, **k)
    try:
        g.draw()
    finally:
        game.text_surface = real
    assert not [t for t in drawn if "PUSHED" in t]


def _chase_wind_ups():
    sim, bot = _at(_sim(), _i('chase')), Bot()
    starts, was = [], None
    for _ in range(4000):
        sim.step(1 / 60, bot(sim))
        if sim.enemy.telegraph and not was:
            x = sim.player.world_x
            things = [(o.get_rect().left, o.get_rect().right) for o in sim.world.obstacles if o.active]
            things += list(sim.world.gaps) + [g.zone() for g in sim.world.lasers]
            starts.append(min(0 if a <= x <= b else min(abs(a - x), abs(b - x)) for a, b in things))
        was = sim.enemy.telegraph
        if sim.finished:
            break
    return starts


def test_the_chase_s_wind_ups_come_on_clear_street():
    """PERFECT DASH! went up as the runner dashed spikes and passed a block, the wind-up too small
    to make out: you could not tell whether the spikes or the Phantom had earned it."""
    clear = _chase_wind_ups()
    assert len(clear) >= 2 and min(clear) >= game.TutorialSim.TELL_CLEAR_PX, clear


def test_the_chase_s_first_wind_up_is_bracketed_as_the_lessons_are(shell):
    g = _running(shell)
    _at(g.sim, _i('chase'))
    bot = Bot()
    g.input.game_keys = lambda pressed: bot(g.sim)
    seen, was = [], None
    for _ in range(4000):
        g.update(1 / 60)
        tel = g.sim.enemy.telegraph
        if tel and not was:
            seen.append(g._tell_bracket())
        was = tel
        if g.sim.finished or len(seen) == 2:
            break
    assert len(seen) == 2 and seen[0] is not None and seen[1] is None
    g.draw()


def test_the_practice_laser_says_let_go_when_held_from_before_it():
    """Held from before its strip, as its line says, the gate went down the frame the runner
    reached it -- no meter, no LASER OFF: LET GO, the beam just went dark."""
    i = _i('holdback')
    sim, bot = _at(_sim(), i), Bot()
    said, metered = [], set()
    for _ in range(3000):
        ev = sim.step(1 / 60, bot(sim))
        said.append(ev['say'])
        if sim.holding is not None and sim.holding[0] == 'gate':
            metered.add(id(sim.holding[1]))
        if sim.section > i:
            break
    # held from before it, it goes dark the frame it is reached: LET GO then and there, no meter to fill
    assert said.count(game.TutorialSim.HOLD_DONE['gate']) == 2, said


def test_slow_down_ends_at_its_wall():
    """The runner was left on empty street for over half a second after its last obstacle."""
    s = tut.COURSE[_i('holdback')]
    last = max(o for k, o, *_ in s.pieces if k in ('wall', 'laser', 'gap', 'spikes', 'block'))
    assert s.length - last <= 110


def test_the_trap_arc_fades_while_the_last_wait_is_up(shell):
    """It was drawn full through the dash wait, competing with the spikes there to watch."""
    g = _running(shell)
    i = _i('trap')
    _at(g.sim, i)
    cue = next(c for c in tut.COURSE[i].cues if c.when == 'held')
    assert g._trap_arc_alpha() == 255
    g.sim.frozen = cue
    assert g._trap_arc_alpha() == game.Game.DIM_ARC_ALPHA < 255


# ---- round seven: done when the beam goes dark, the push said where you look, the bracket held ----

def test_a_laser_s_hold_is_done_the_frame_its_beam_goes_dark():
    """KEEP HOLDING, its meter two-thirds full, was up over a dark beam and a filled dot."""
    i = _i('holdback')
    sim, bot = _at(_sim(), i), Bot()
    said_at, opened = [], {}
    for _ in range(3000):
        ev = sim.step(1 / 60, bot(sim))
        for g in sim.world.lasers:
            if g.opened_at is not None:
                opened.setdefault(id(g), g.opened_at)
        if ev['say'] == game.TutorialSim.HOLD_DONE['gate']:
            said_at.append(sim.frame)
        if sim.holding is not None and sim.holding[0] == 'gate' and sim.holding[1].opened_at is not None:
            raise AssertionError("still holding over a dark beam")
        if sim.section > i:
            break
    assert sorted(said_at) == sorted(opened.values())[:2] and len(said_at) == 2, (said_at, opened)


def test_a_chase_push_says_its_ground_at_the_phantom_too(shell):
    """The bar's +2 m, at 22 px under the HUD, was doubtful at speed with the eyes on the street."""
    g = _running(shell)
    _at(g.sim, _i('chase'))
    assert g._push_float() is None
    g._pushed_at = g.game_time
    words, (x, y) = g._push_float()
    e = g.sim.enemy
    assert words == f"+{round(tut.CHASE_PUSH_PX / game.PX_PER_M)} m" and abs(x - e.world_x) < 1 and y < e.y - e.height
    g.draw()


def test_the_first_chase_wind_up_stays_bracketed_though_dashed_at_once(shell):
    """Dashed on its first frame, the wind-up ended and its bracket with it: never seen."""
    g = _running(shell)
    _at(g.sim, _i('chase'))
    bot = Bot()
    g.input.game_keys = lambda pressed: bot(g.sim)
    for _ in range(4000):
        g.update(1 / 60)
        if g.sim.chase_tells:
            break
    shown = 0
    for _ in range(game.Game.TELL_BRACKET_FRAMES + 20):
        shown += g._tell_bracket() is not None
        g.update(1 / 60)
    assert game.Game.TELL_BRACKET_FRAMES - 2 <= shown <= game.Game.TELL_BRACKET_FRAMES + 1


def test_the_bracket_and_the_push_go_with_the_phantom_off_the_screen(shell):
    """Knocked back off the screen, it left its bracket and +2 m framing empty road."""
    g = _running(shell)
    _at(g.sim, _i('chase'))
    bot = Bot()
    g.input.game_keys = lambda pressed: bot(g.sim)
    for _ in range(4000):
        g.update(1 / 60)
        if g.sim.chase_tells:
            break
    g._pushed_at = g.game_time
    assert g._tell_bracket() is not None and g._push_float() is not None
    e = g.sim.enemy
    e.world_x = g.camera.get_x() - e.width
    assert g._tell_bracket() is None and g._push_float() is None


# ---- Aman's play: too fast for a new player, and the move only said at the pause ----

def test_the_lessons_ramp_from_60_percent_to_full_speed_by_the_chase():
    paces = [tut.pace(i) for i in range(len(tut.COURSE))]
    assert paces[0] == tut.LESSON_PACE_FIRST == 0.6 and paces[-1] == 1.0 and tut.COURSE[-1].chase
    assert all(a < b for a, b in zip(paces, paces[1:]))
    sim = _sim()
    for _ in range(30):
        _step(sim)
    full = game.BASE_SCROLL_SPEED * game.FULL_SPEED_MULT
    assert abs(sim.player.running_speed() - 0.6 * full) < 0.01
    sim = _at(_sim(), _i('chase'))
    for _ in range(30):
        _step(sim)
    assert abs(sim.player.running_speed() - full) < 0.01


@pytest.mark.parametrize('key', ['jump', 'double_jump', 'holdback', 'dash', 'breakthrough', 'trap'])
def test_each_lesson_says_its_move_from_the_start_before_it_is_met(key):
    """A new player wondered what to do until the obstacle came and the world stopped."""
    i = _i(key)
    cue = tut.COURSE[i].cues[0]
    sim = _at(_sim(), i)
    _step(sim)
    assert sim.frozen is None and sim.preview() is cue
    assert sim.prompt() == (cue.action, cue.ahead or cue.words)


def test_a_later_move_is_said_ahead_of_its_own_point():
    i = _i('dash')
    first, later = tut.COURSE[i].cues[:2]
    sim = _at(_sim(), i)
    sim._fired.add(first)
    sim.player.invincible = 10 ** 6                 # set down by the spikes: not the point here
    sim.player.world_x = tut.section_start(i) + later.at - tut.PREVIEW_PX - 50
    _step(sim)
    assert sim.preview() is None
    sim.player.world_x = tut.section_start(i) + later.at - tut.PREVIEW_PX + 10
    _step(sim)
    assert sim.preview() is later and sim.prompt()[0] == later.action


def test_the_double_jump_is_said_as_two_jumps_before_the_air():
    cue = tut.COURSE[_i('double_jump')].cues[0]
    assert cue.ahead and "AGAIN" in cue.ahead and cue.ahead != cue.words


def test_moves_said_only_in_the_moment_are_not_previewed():
    trap = tut.COURSE[_i('trap')]
    held = next(c for c in trap.cues if c.when == 'held')
    sim = _at(_sim(), _i('trap'))
    sim._fired |= {c for c in trap.cues if c is not held}
    sim.player.world_x = tut.section_start(_i('trap')) + held.at - 100
    _step(sim)
    assert sim.preview() is None
    sim = _at(_sim(), _i('chase'))
    _step(sim)
    assert sim.preview() is None


def test_no_pause_for_a_player_already_jumping_the_wall():
    i = _i('jump')
    cue = tut.COURSE[i].cues[0]
    sim = _at(_sim(), i)
    x0 = tut.section_start(i)
    while sim.player.world_x - x0 < cue.at - 40:
        _step(sim)
    for n in range(80):
        _step(sim, {JUMP} if n < 12 else set())
        assert sim.frozen is None
    assert cue in sim._fired and sim.player.world_x - x0 > 640


def test_no_pause_for_a_player_already_holding_on_the_strip():
    i = _i('holdback')
    cue = tut.COURSE[i].cues[0]
    sim = _at(_sim(), i)
    said = []
    for _ in range(600):
        said.append(_step(sim, {HOLDBACK})['say'])
        assert sim.frozen is None
    assert cue in sim._fired and game.TutorialSim.HOLD_DONE['gate'] in said


def test_the_pause_still_comes_for_a_player_who_has_not_moved():
    i = _i('jump')
    sim = _at(_sim(), i)
    assert _to_cue(sim) is tut.COURSE[i].cues[0]


def test_the_preview_s_reason_is_drawn_under_it(shell):
    g = _running(shell)
    cue = tut.COURSE[0].cues[0]
    assert g.sim.preview() is cue and cue.why
    drawn, real = [], game.text_surface
    game.text_surface = lambda text, size, colour, *a, **k: drawn.append(str(text)) or real(text, size, colour, *a, **k)
    try:
        g._prompt_since = -10
        g.draw()
    finally:
        game.text_surface = real
    assert any(cue.why in t for t in drawn), drawn[-12:]
