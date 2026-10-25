"""The tutorial: a hand-built course that teaches what a new player owns -- introduced where the
world waits for the key, practised with a nudge, twisted with what came before -- and ends with
THE CHASE, everything at once against the clock.  Nothing in it can end a run or touch the save,
bar that you finished it (and, the first time, a first upgrade's worth of coins).
docs/superpowers/specs/2026-10-25-tutorial-rework-design.md is the design."""

from phantom_chase import tutorial as tut


# ---- the course, as data ----------------------------------------------------------

def test_the_course_teaches_each_move_then_tests_them_all():
    assert [s.key for s in tut.COURSE] == ['jump', 'double_jump', 'holdback', 'dash', 'breakthrough',
                                          'threats', 'phantom', 'chase']
    assert [s.chase for s in tut.COURSE] == [False] * 7 + [True]


def _i(key):
    """A section's place in the course, by name: inserting one never renumbers the tests."""
    return next(i for i, s in enumerate(tut.COURSE) if s.key == key)


def test_every_section_says_what_to_do_and_needs_only_known_things():
    for s in tut.COURSE:
        assert s.prompts and s.prompts[0][0] == 0 and s.prompts[0][2], s.key
        assert all(kind in tut.NEED_KINDS and n > 0 for kind, n in s.needs), s.key
        assert all(p[0] in tut.PIECE_KINDS for p in s.pieces), s.key
        # a clear start to read the prompt on, and nothing past the gate
        assert all(tut.RUNWAY <= p[1] < s.length for p in s.pieces), s.key
        assert s.threats <= {'gun', 'heli', 'phantom'}, s.key
        for cue in s.cues:
            assert cue.action in tut.CUE_ACTIONS and cue.when in tut.CUE_MOMENTS and cue.words, (s.key, cue)
            assert tut.RUNWAY <= cue.at < s.length, (s.key, cue)


def test_every_move_a_new_player_owns_is_introduced_by_the_world_waiting_for_it():
    waited = {c.action for s in tut.COURSE for c in s.cues}
    assert waited == {'jump', 'holdback', 'dash', 'breakthrough', 'shoot', 'trap'}
    assert not tut.COURSE[_i('chase')].cues                 # the test is not taught


def test_sections_are_laid_end_to_end():
    for i, s in enumerate(tut.COURSE):
        assert tut.section_index_at(tut.section_start(i)) == i
        assert tut.section_index_at(tut.section_start(i) + s.length - 1) == i
    assert tut.section_index_at(tut.course_end()) == len(tut.COURSE)
    assert tut.section_index_at(-50) == 0               # the drop-in lands a little before x=0


def test_the_loadout_is_what_a_new_player_owns():
    """It taught Aero Dash, a shop upgrade, on a recharge of its own; a new player has neither."""
    assert tut.LOADOUT == game.STARTER_LOADOUT
    assert not hasattr(game, 'TUTORIAL_DASH_COOLDOWN')


def test_finishing_it_first_pays_for_a_first_upgrade():
    assert tut.FIRST_FINISH_COINS == game.SHOP_FIRST_PRICE


def test_a_checkpoint_stands_before_every_obstacle_and_its_cue():
    lead = game.LASER_ZONE_FAR
    for i, s in enumerate(tut.COURSE):
        marks = tut.checkpoints(i, lead)
        assert marks[0] == tut.RESPAWN_AT
        for kind, off, *_ in s.pieces:
            if kind in ('gap', 'spikes', 'laser'):          # what can send you back (a wall only stops you)
                before = tut.checkpoint(i, off, lead)
                # far enough to see it coming, and its cue (if any) still ahead to meet again
                need = tut.CHECKPOINT_BACK_PX + (lead if kind == 'laser' else 0)
                assert off - before >= min(need, off - tut.RESPAWN_AT), (s.key, kind, off, before)
        for cue in s.cues:
            assert tut.checkpoint(i, cue.at, lead) < cue.at, (s.key, cue)


# ---- the simulation: TutorialWorld and TutorialSim -------------------------------

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, Keys, NullParticles
from phantom.seeding import set_seed

pg = game.pygame
JUMP, HOLDBACK, DASH, SHOOT, BREAK = pg.K_SPACE, pg.K_LEFT, pg.K_LSHIFT, pg.K_f, pg.K_b
CUE_KEYS = {'jump': {JUMP}, 'holdback': {HOLDBACK}, 'dash': {DASH}, 'breakthrough': {BREAK},
            'shoot': {SHOOT}, 'trap': {HOLDBACK, SHOOT}}


def _sim():
    set_seed(7)
    return game.TutorialSim(NullParticles(), CountingSound(), game.Camera()).reset()


def _at(sim, i):
    while sim.section < i:
        sim.skip_section()
    return sim


def test_checkpoints_are_on_solid_ground():
    sim = _sim()
    for i in range(len(tut.COURSE)):
        x0 = tut.section_start(i)
        for c in tut.checkpoints(i, game.LASER_ZONE_FAR):
            x = x0 + c
            assert not any(g0 - 20 <= x <= g1 + 20 for g0, g1 in sim.world.gaps), (tut.COURSE[i].key, c)


class Bot:
    """Plays the course as a player who does what it is taught: the cued key when the world
    waits, and the same move at the same kind of obstacle after.

    *skip* names a move it never uses, to show a section cannot be passed without it.
    *tap_holdback*: it lets Holdback go as soon as the world moves again, never holding on.
    """

    def __init__(self, skip=None, tap_holdback=False):
        self.skip, self.tap_holdback = skip, tap_holdback
        self.jump_hold = 0          # frames left of holding jump
        self.then_double = 0        # frames until the second jump of a double, 0 for none
        self.hold_back = 0          # frames left of holding back
        self.done = set()           # (section, piece offset) already acted on
        self.held = set()           # what it held last frame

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
            # Holdback, held once and let go as the world moves; anything else never, and the
            # world waits on, and the section with it
            return {HOLDBACK} if cue.action == 'holdback' else set()
        want = CUE_KEYS[cue.action]
        fresh = want - {HOLDBACK}
        if fresh & self.held:
            return want - fresh
        if cue.action == 'jump':
            self.jump_hold = 15 if cue.when != 'apex' else 11
        if cue.action == 'holdback' and not self.tap_holdback:
            self.hold_back = 200
        if cue.action == 'trap':
            self.hold_back = 0
        # what the cue taught is done here: the piece in front, that it is for, is not acted on again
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
        if sim.section >= len(tut.COURSE):
            return set()
        if sim.frozen is not None:
            return self._frozen(sim)
        p, s = sim.player, tut.COURSE[sim.section]
        held = set()
        at = p.world_x - tut.section_start(sim.section)
        # Sent back: what was done further on is to do again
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
                if self.skip == 'dash':
                    self.jump_hold = 16
                else:
                    held.add(DASH)
            elif kind == 'laser' and self.skip != 'holdback':
                strip = off - game.LASER_ZONE_FAR + 40
                if strip <= at < off and self._once(sim, off):
                    self.hold_back = int(game.LASER_ZONE_FAR / game.BASE_SCROLL_SPEED)
            elif kind == 'bulkhead':
                first = (sim.section, off) not in self.done and p.breakthrough_cooldown == 0
                if first and self.skip != 'breakthrough' and off - 90 <= at < off - 70:
                    self.done.add((sim.section, off))
                    held.add(BREAK)
                elif (sim.section, off) in self.done or p.breakthrough_cooldown > 0 or self.skip == 'breakthrough':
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
        if self.hold_back > 0:
            held.add(HOLDBACK)
            self.hold_back -= 1
            # the dash's lesson: hold back until it is back, not a moment longer
            if s.key == 'dash' and p.dash_cooldown == 0 and not any(
                    k == 'laser' and 0 < o - at < game.LASER_ZONE_FAR + 40 for k, o, *_ in s.pieces):
                self.hold_back = 0
        if s.key == 'threats':
            falling = [b for b in sim.heli_bomber.bombs if b.falling]
            if falling and abs(falling[0].target_x - p.world_x) < 260:
                held.add(HOLDBACK)            # change pace under a falling bomb
            if p.on_ground and self.jump_hold == 0 and any(0 < pr['wx'] - p.world_x < 140
                                                           for pr in sim.cyber_gun.projectiles):
                self.jump_hold = 16
        if s.chase and p.fireball_cooldown == 0 and 0 < p.world_x - sim.enemy.world_x < 400 and sim.frame % 2:
            held.add(SHOOT)
        return held


def _play(sim, bot, frames=30000, until=None):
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
    sim = _at(_sim(), _i('chase'))
    for _ in range(30):
        sim.step(1 / 60, Keys(set()))
    assert sim.player.distance > 3 * game.DIFFICULTY_STEP_PX
    assert sim.difficulty == 0 and sim.player.scroll_speed == pytest.approx(game.BASE_SCROLL_SPEED)


def test_the_tutorial_starts_on_its_first_section_with_a_new_player_s_moves():
    sim = _sim()
    p = sim.player
    assert sim.section == 0 and tut.section_index_at(p.world_x) == 0
    assert p.can_double_jump and p.can_dash and p.can_shoot and p.can_trap and not p.aero_dash
    assert p.dash_cooldown_max == game.DASH_COOLDOWN_STARTER
    assert p.health == p.max_health == game.PLAYER_PIPS
    assert sim.prompt() == tut.COURSE[0].prompts[0][1:]


def test_no_threat_shows_before_its_section():
    sim = _sim()
    _play(sim, Bot(), until=lambda s, ev: s.section >= _i('threats'))
    assert sim.section == _i('threats')
    assert not sim.cyber_gun.active and not sim.heli_bomber.active and not sim.enemy.active


def test_a_player_who_does_what_it_teaches_passes_every_section():
    sim = _sim()
    seen = _play(sim, Bot())
    assert sim.finished, seen
    gated = [i for i, s in enumerate(tut.COURSE) if s.needs]            # THE CHASE asks nothing
    assert [i for e, i in seen if e == 'opened'] == gated == list(range(len(tut.COURSE) - 1)), seen
    assert seen[-1][0] == 'finished'


def test_doing_what_it_teaches_never_sends_you_back():
    seen = _play(_sim(), Bot())
    assert not [e for e in seen if e[0] in ('respawn', 'retry')], seen


@pytest.mark.parametrize("move", ['double_jump', 'holdback', 'dash', 'breakthrough'])
def test_each_move_section_needs_its_move(move):
    """Without it you never get through: held at a block, sent back from a gate or a pit."""
    section = _i(move)
    sim = _at(_sim(), section)
    seen = _play(sim, Bot(skip=move), frames=2000)
    assert sim.section == section and ('opened', section) not in seen, seen


# ---- the world waits ----------------------------------------------------------------

def _to_cue(sim, keys=frozenset(), frames=3000):
    for _ in range(frames):
        if sim.frozen is not None:
            return sim.frozen
        sim.step(1 / 60, Keys(set(keys)))
    raise AssertionError("no cue")


def test_a_cue_stops_the_world_until_its_key_is_pressed():
    sim = _sim()
    cue = _to_cue(sim)
    assert cue == tut.COURSE[0].cues[0]
    p, frame, x = sim.player, sim.frame, sim.player.world_x
    for _ in range(120):
        ev = sim.step(1 / 60, Keys({DASH}))                 # not what it waits for
        assert ev['tutorial'] is None and ev['died'] is False
    assert sim.frame == frame and p.world_x == x and sim.frozen == cue
    assert sim.prompt() == (cue.action, cue.words)
    jumps = p.jump_count
    sim.step(1 / 60, Keys({JUMP}))
    assert sim.frozen is None and p.jump_count == jumps + 1 and p.world_x > x


def test_a_key_held_into_the_wait_has_to_be_pressed_again():
    """Jump held all along, from before the world stopped, is not an answer to it."""
    sim = _sim()
    _to_cue(sim, keys={JUMP})
    x = sim.player.world_x
    for _ in range(10):
        sim.step(1 / 60, Keys({JUMP}))
    assert sim.frozen is not None and sim.player.world_x == x
    sim.step(1 / 60, Keys(set()))                           # let go,
    sim.step(1 / 60, Keys({JUMP}))                          # and pressed
    assert sim.frozen is None


def test_holdback_s_wait_ends_as_soon_as_it_is_held():
    sim = _at(_sim(), _i('holdback'))
    assert _to_cue(sim).action == 'holdback'
    sim.step(1 / 60, Keys({HOLDBACK}))
    assert sim.frozen is None


def test_the_trap_s_wait_wants_both_its_keys():
    sim = _at(_sim(), _i('phantom'))
    cue = None
    for _ in range(4000):
        sim.step(1 / 60, Bot()(sim) if sim.frozen is None or sim.frozen.action != 'trap' else Keys(set()))
        if sim.frozen is not None and sim.frozen.action == 'trap':
            cue = sim.frozen
            break
    assert cue is not None
    sim.step(1 / 60, Keys({HOLDBACK}))
    assert sim.frozen is cue
    sim.step(1 / 60, Keys({HOLDBACK, SHOOT}))
    assert sim.frozen is None and sim.traps_thrown == 1


def test_a_cue_is_met_once_until_you_are_sent_back_before_it():
    sim = _sim()
    _to_cue(sim)
    sim.step(1 / 60, Keys({JUMP}))
    for _ in range(200):
        sim.step(1 / 60, Keys(set()))
        assert sim.frozen is None
    sim.player.health = 0                               # sent back to before it
    sim.step(1 / 60, Keys(set()))
    assert _to_cue(sim) == tut.COURSE[0].cues[0]


def test_a_cue_passed_by_doing_it_unasked_never_stops_you():
    """Jumped the first wall early, by yourself: nothing to wait for."""
    sim = _sim()
    wall = tut.section_start(0) + next(o for k, o, *_ in tut.COURSE[0].pieces if k == 'wall')
    hold = 0
    for _ in range(400):
        if sim.player.world_x >= wall - 170 and hold == 0 and sim.player.on_ground and sim.player.world_x < wall:
            hold = 16
        sim.step(1 / 60, Keys({JUMP} if hold > 0 else set()))
        hold = max(0, hold - 1)
        assert sim.frozen is None
        if sim.player.world_x > wall + 100:
            break
    assert sim.player.world_x > wall + 100


class CueOnly:
    """Presses only what the world waits for, the way the Bot does, and nothing else: each cue
    on its own must get you past what it is for."""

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
        if self.bot.hold_back > 0 and not (sim.section == _i('dash') and sim.player.dash_cooldown == 0):
            held.add(HOLDBACK)
            self.bot.hold_back -= 1
        self.bot.held = held
        return Keys(held)


def _cue_gets_you_past(key, past, before=None, frames=1500):
    sim = _at(_sim(), _i(key))
    bot, seen = CueOnly(before), []
    x0 = tut.section_start(_i(key))
    for _ in range(frames):
        ev = sim.step(1 / 60, bot(sim))
        if ev['tutorial'] in ('respawn', 'retry'):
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
        if block - 130 <= at < block - 124 and not hold[0] and sim.player.on_ground:
            hold[0] = 12
        hold[0] = max(0, hold[0] - 1)
        return {JUMP} if hold[0] else set()
    sim, seen = _cue_gets_you_past('double_jump', block + 260, first_jump)
    assert not seen and sim.player.world_x >= x0 + block + 260 and sim.player.jump_count >= 2


def test_the_holdback_it_waits_for_powers_the_gate_down():
    gate = next(o for k, o, *_ in tut.COURSE[_i('holdback')].pieces if k == 'laser')
    sim, seen = _cue_gets_you_past('holdback', gate + 100)
    assert not seen and sim.done['gate'] == 1
    assert sim.player.health == sim.player.max_health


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


def test_the_holdback_it_waits_for_lands_the_bomb_ahead():
    sim, hurt = _first_of_each('threats', ['dodge_bomb'])
    assert sim.done['dodge_bomb'] >= 1 and 'bomb' not in hurt, hurt


def test_the_shot_and_dash_and_trap_it_waits_for_land_on_the_phantom():
    sim = _at(_sim(), _i('phantom'))
    bot = CueOnly()
    for _ in range(4000):
        sim.step(1 / 60, bot(sim))
        if sim.needs_met():
            break
    assert sim.done['stun'] >= 1 and sim.done['perfect'] >= 1 and sim.done['jam'] >= 1, dict(sim.done)


def test_coming_up_to_the_trap_the_phantom_hangs_back_so_the_throw_lands_in_its_path():
    """A lob takes half a second to come down: with the Phantom close behind, it ran past
    where the trap landed, and the section could not be passed by doing what it said."""
    i = _i('phantom')
    sim = _at(_sim(), i)
    trap = next(c for c in tut.COURSE[i].cues if c.action == 'trap')
    sim._fired |= {c for c in tut.COURSE[i].cues if c is not trap}
    p, e, x0 = sim.player, sim.enemy, tut.section_start(i)
    p.world_x = x0 + trap.at - 1200
    for _ in range(900):
        if p.world_x - x0 < trap.at - 400:          # close behind, at the runner's pace
            e.world_x, e.vx = p.world_x - 110, p.vx
        sim.step(1 / 60, Keys(set()))
        if sim.frozen is not None:
            break
    assert sim.frozen is trap
    assert p.world_x - x0 < trap.at + 60                     # where it is taught, not well past it
    assert p.world_x - e.world_x >= sim.CUE_TRAP_BEHIND_PX


# ---- the twist: the dash and Holdback ------------------------------------------------

def test_held_back_from_its_cue_the_dash_is_back_for_the_second_spikes():
    sim = _at(_sim(), _i('dash'))
    seen = _play(sim, Bot(), frames=3000, until=lambda s, ev: s.section > _i('dash'))
    assert ('opened', _i('dash')) in seen and not [e for e in seen if e[0] == 'respawn'], seen


def test_let_go_at_once_the_dash_is_not_back_and_it_says_to_hold():
    """At full speed the second spikes come before the starter dash is back: the twist is
    that holding back recharges it twice as fast."""
    sim = _at(_sim(), _i('dash'))
    seen = _play(sim, Bot(tap_holdback=True), frames=3000, until=lambda s, ev: ev['tutorial'] == 'respawn')
    assert seen and seen[-1] == ('respawn', _i('dash'))
    assert sim.prompt() == tut.COURSE[_i('dash')].hints['spikes_tired']


# ---- sent back: a checkpoint, a hint -----------------------------------------------

def test_a_fall_puts_you_back_at_the_checkpoint_before_the_pit_with_full_pips():
    sim = _sim()
    gap = next(o for k, o, *_ in tut.COURSE[0].pieces if k == 'gap')
    x0 = tut.section_start(0)
    sim.player.world_x = x0 + gap + 20
    sim.player.health = 2
    sim.player.y = game.HEIGHT + 400            # down it
    ev = sim.step(1 / 60, Keys(set()))
    assert ev['tutorial'] == 'respawn' and ev['died'] is False
    assert sim.player.world_x == pytest.approx(x0 + tut.checkpoint(0, gap + 20, game.LASER_ZONE_FAR))
    assert sim.player.world_x > x0 + tut.RESPAWN_AT          # not the section's start
    assert sim.player.health == sim.player.max_health


def test_what_was_done_before_the_checkpoint_still_counts():
    sim = _sim()
    sim.done['jump'] = 1
    sim.player.world_x = tut.section_start(0) + 1300
    sim.player.y = game.HEIGHT + 400
    sim.step(1 / 60, Keys(set()))
    assert sim.done['jump'] == 1


def test_a_zap_while_learning_holdback_sends_you_back_with_its_hint():
    sim = _at(_sim(), _i('holdback'))
    seen = _play(sim, Bot(skip='holdback'), frames=1500, until=lambda s, ev: ev['tutorial'] == 'respawn')
    assert seen == [('respawn', _i('holdback'))]
    assert sim.player.health == sim.player.max_health
    assert sim.prompt() == tut.GATE_HINT['laser_gate']


def test_a_fall_says_whether_it_was_short_or_over():
    """Sent back from a pit, you are told which way you missed."""
    i = _i('jump')
    s = tut.COURSE[i]
    gap, w = next((o, w) for k, o, *w in s.pieces if k == 'gap')
    x0 = tut.section_start(i)
    sim = _sim()
    sim._stood_at = x0 + gap - 10
    sim.player.world_x, sim.player.y = x0 + gap + 10, game.HEIGHT + 400
    sim.step(1 / 60, Keys(set()))
    assert sim.prompt() == s.hints['short']
    sim = _sim()
    sim._stood_at = x0 + gap - 10
    sim.player.world_x, sim.player.y = x0 + gap + w[0] + 60, game.HEIGHT + 400
    sim.step(1 / 60, Keys(set()))
    assert sim.prompt() == s.hints['over']
    sim.player.world_x = x0 + gap + w[0] + 300           # past where it fell: the section's own words
    assert sim.prompt() != s.hints['over']


def test_waiting_at_a_shut_gate_asks_for_what_it_wants():
    i = _i('phantom')
    s = tut.COURSE[i]
    sim = _at(_sim(), i)
    sim.done['stun'] = 1
    sim.player.world_x = tut.section_start(i + 1) - 80
    sim.step(1 / 60, Keys(set()))
    assert sim.prompt()[1] == s.prompts[s.need_prompts['perfect']][2]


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


# ---- the threats and the Phantom --------------------------------------------------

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
    """You are taught to shoot it, dash its wind-up and trap it: something on the screen."""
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


# ---- the chase: the test, at a run's rules, against the clock -----------------------

def test_the_chase_is_run_against_the_clock():
    sim = _at(_sim(), _i('chase'))
    assert sim.enemy.active and sim.chase_frames == 0
    for _ in range(90):
        sim.step(1 / 60, Keys(set()))
    assert sim.chase_frames == 90


def test_in_the_chase_a_hit_costs_a_pip_and_you_go_on():
    sim = _at(_sim(), _i('chase'))
    p = sim.player
    x = p.world_x
    p.take_hit(1, 'spikes')
    ev = sim.step(1 / 60, Keys(set()))
    assert ev['tutorial'] is None and p.health == p.max_health - 1 and p.world_x > x


def test_in_the_chase_a_fall_costs_a_pip_and_lands_you_past_the_pit():
    sim = _at(_sim(), _i('chase'))
    gap, w = next((o, w) for k, o, *w in tut.COURSE[_i('chase')].pieces if k == 'gap')
    x0, p = tut.section_start(_i('chase')), sim.player
    for _ in range(5):
        sim.step(1 / 60, Keys(set()))
    p.world_x, p.y = x0 + gap + 20, game.HEIGHT + 400
    sim.step(1 / 60, Keys(set()))
    assert p.health == p.max_health - 1 and p.world_x > x0 + gap + w[0]


def test_in_the_chase_the_last_pip_puts_you_back_and_the_clock_runs_on():
    sim = _at(_sim(), _i('chase'))
    for _ in range(600):
        sim.step(1 / 60, Bot()(sim))
    frames, x = sim.chase_frames, sim.player.world_x
    sim.player.health = 0
    ev = sim.step(1 / 60, Keys(set()))
    assert ev['tutorial'] == 'respawn' and ev['died'] is False
    assert sim.player.world_x < x and sim.player.health == sim.player.max_health
    assert sim.chase_frames == frames + 1


def test_finishing_the_chase_keeps_its_time():
    sim = _at(_sim(), _i('chase'))
    _play(sim, Bot())
    assert sim.finished and sim.chase_frames > 0
    assert sim.chase_time == pytest.approx(sim.chase_frames / 60)


# ---- the shell: playing it inside the game ------------------------------------------

import json
import os


@pytest.fixture
def shell():
    g = game.Game()
    g.state = game.STATE_MENU
    return g


def _drive(g, bot, frames=30000):
    """Play through Game.update, with *bot* at the keys, until the state changes."""
    g.input.game_keys = lambda pressed: bot(g.sim)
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
    assert not os.path.exists(game.RUNS_FILE)              # no run written to the history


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
    g._save()                                             # what closing the window does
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
    assert g.sim.cyber_gun.appear_time == game.CYBER_GUN_APPEARS_S
    assert not g.player.aero_dash and g.player.dash_cooldown_max == game.DASH_COOLDOWN_STARTER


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
    monkeypatch.setattr(g, "_draw_prompt", lambda action, words, alpha=255, behind=False, **k: drawn.append((action, words)))
    g._prompt_since -= 1                       # past its fade-in
    g.draw()
    assert drawn == [tut.COURSE[0].prompts[0][1:]]


def test_while_the_world_waits_its_prompt_is_up_at_once(shell, monkeypatch):
    """The clock stops with the world, and the prompt faded in on it: it would never show."""
    g = _running(shell)
    while g.sim.frozen is None:
        g.update(1 / 60)
    for _ in range(3):
        g.update(1 / 60)
    drawn = []
    monkeypatch.setattr(g, "_draw_prompt", lambda action, words, alpha=255, behind=False, **k: drawn.append((action, words, alpha)))
    g.draw()
    cue = g.sim.frozen
    assert drawn == [(cue.action, cue.words, 255)]


def test_the_trap_s_prompt_names_both_its_keys(shell, monkeypatch):
    g = _running(shell)
    cue = next(c for c in tut.COURSE[_i('phantom')].cues if c.action == 'trap')
    g.sim.frozen = cue
    drawn = []
    monkeypatch.setattr(g, "_draw_prompt", lambda action, words, alpha=255, behind=False, **k: drawn.append((action, words)))
    g.draw()
    hold, throw = g._trap_keys()
    assert drawn and drawn[0][0] is None and f"HOLD {hold}" in drawn[0][1] and throw in drawn[0][1]
    assert '{' not in drawn[0][1]


def test_a_retry_prompt_says_again(shell, monkeypatch):
    g = _running(shell)
    g.sim.retrying = True
    g.update(1 / 60)
    g._prompt_since -= 1
    drawn = []
    monkeypatch.setattr(g, "_draw_prompt", lambda action, words, alpha=255, behind=False, **k: drawn.append(words))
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


@pytest.mark.parametrize("button, state", [('play', game.STATE_MODES), ('shop', game.STATE_SHOP),
                                           ('menu', game.STATE_MENU)])
def test_the_end_card_leads_to_play_shop_and_menu(shell, button, state):
    g = _to_the_end(shell)
    assert g.tutorial_done
    g.draw()
    g.tutorial_end_menu.activate(button)
    assert g.state == state and not g.tutorial


def test_the_end_card_runs_the_chase_again(shell):
    g = _to_the_end(shell)
    assert list(g.tutorial_end_menu.buttons) == ['play', 'again', 'shop', 'menu']
    g.tutorial_end_menu.activate('again')
    assert g.tutorial and g.sim.section == _i('chase') and g.sim.chase_frames == 0
    assert g.state in (game.STATE_PLAYING, game.STATE_COUNTDOWN)


def test_a_skipped_chase_has_no_time_and_pays_nothing(shell):
    g = shell
    g.total_coins = 0
    _to_the_end(g)
    assert g.total_coins == 0 and g.tutorial_best is None


def test_the_end_card_shows_the_time_and_the_best(shell, monkeypatch):
    g = _to_the_end(shell)
    g.tutorial_time, g.tutorial_best, g.tutorial_paid_now = 41.25, 38.5, True
    texts, real = [], game.text_surface
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: texts.append(str(text)) or real(text, *a, **k))
    g.draw()
    joined = " | ".join(texts)
    assert "41.2" in joined and "38.5" in joined and f"+{tut.FIRST_FINISH_COINS:,}" in joined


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


def test_the_hud_shows_the_section_not_metres_or_score(shell):
    g = shell
    g.start_tutorial()
    big, small = g._hud_centre()
    assert big == tut.COURSE[0].title and small == f"1 / {len(tut.COURSE)}"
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
        if tut.COURSE[i].needs:
            assert i in sim.world.gates, i                  # built as the street comes to it
        else:
            assert i not in sim.world.gates, i              # THE CHASE: nothing to open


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


def test_a_retry_names_what_was_missed():
    """Sent back from the Phantom's gate for no stun, the prompt is about shooting it."""
    sim = _at(_sim(), _i('phantom'))
    sim._fired |= set(tut.COURSE[_i('phantom')].cues)        # its cues met: it is the gate this is about
    sim.player.world_x = tut.section_start(_i('phantom') + 1) - 60
    for _ in range(sim.GATE_RETRY_FRAMES + 30):
        if sim.step(1 / 60, Keys(set()))['tutorial'] == 'retry':
            break
    assert sim.retrying
    action, words = sim.prompt()
    assert action == 'shoot' and words.startswith("AGAIN: ")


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
    assert [c for c in world.coins if x0 < c.x < end]


def test_a_laser_gate_in_the_tutorial_is_the_real_one():
    world = game.TutorialWorld()
    x0 = tut.section_start(_i('holdback'))
    end = x0 + tut.COURSE[_i('holdback')].length
    for c in range(0, end // game.CHUNK_WIDTH + 1):
        world.generate_chunk(c)
    gates = [g for g in world.lasers if x0 < g.x < end]
    assert len(gates) == 2 and all(isinstance(g, game.LaserGate) for g in gates)


def test_a_power_up_taken_ends_with_its_section():
    """A shield taken in one section was still up through the next: nothing could touch you."""
    sim = _sim()
    sim.player.shield_timer = 500
    sim.player.world_x = tut.section_start(1) + 1
    sim.world.open_gate(0)
    sim.step(1 / 60, Keys(set()))
    assert sim.section == 1 and sim.player.shield_timer == 0


def test_the_prompt_counts_what_is_left():
    sim = _sim()
    sim.done['jump'] = 1
    assert sim.prompt()[1].endswith("1/3")


def test_a_done_section_says_so_instead_of_asking_again():
    sim = _sim()
    sim.done['jump'] = 3
    sim.step(1 / 60, Keys(set()))
    sim.player.world_x = tut.section_start(0) + tut.COURSE[0].prompts[-1][0] + tut.DONE_AFTER_PX + 10
    assert sim.prompt() == (None, tut.DONE_WORDS)


def test_a_test_beat_says_nothing():
    """Its last wall and gap are the test: no words over them."""
    sim = _sim()
    sim.player.world_x = tut.section_start(0) + tut.COURSE[0].prompts[-1][0] + 10
    assert sim.prompt() is None


def test_the_breakthrough_prompt_names_its_key(shell):
    assert shell.action_label('breakthrough') == 'B'
