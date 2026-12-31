"""Phase Shift: the Phantom drops under the street, runs ahead of the runner as a rift, and erupts
where the runner will be, in a pillar taller than a jump.  Hold back short of its mark, dash past
it, go over it with a second jump or be up on a ledge, and it comes down spent.  Until then it changed nothing a player could see: it passed through
slabs.  Shield Break, which existed only to delete a pickup the runner had earned, is gone."""

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, Keys, NullParticles
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import tuning

pg = game.pygame
NONE = Keys()
DIVE, MARK, ERUPT = tuning.PHASE_DIVE_FRAMES, tuning.PHASE_MARK_FRAMES, tuning.PHASE_ERUPT_FRAMES


def _bare(s):
    s.calendar = False
    w = s.world                                         # one bare street
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    return s


@pytest.fixture
def sim():
    set_seed(9)
    s = _bare(make_sim(dict(game.STARTER_LOADOUT), sound=CountingSound()).reset())
    s.game_time = 20.0                                  # past the opening grace
    for _ in range(40):                                 # up to full speed
        s.step(1 / 60, NONE)
    s.enemy.world_x = s.player.world_x - 300
    s.enemy.stunned = 0
    return s


def _phase(sim):
    e = sim.enemy
    e.telegraph, e.telegraph_timer = None, 0
    e._begin_ability('phase_shift')
    return e


def _run(sim, frames, keys=NONE, press=None):
    """Step *frames*, holding *keys*; *press* maps a frame to the keys held on it instead.
    What the steps said about the phase, in order."""
    said = []
    for f in range(frames):
        ev = sim.step(1 / 60, (press or {}).get(f, keys))
        if ev['phase']:
            said.append(ev['phase'])
    return said


# ---- Shield Break is gone ---------------------------------------------------------------------

def test_no_trick_takes_a_shield_the_runner_earned():
    for ability in game.ChaserEnemy.ABILITY_CYCLE:
        enemy, player = game.ChaserEnemy(500, game.GROUND_Y), game.Player()
        player.shield_timer = 300
        enemy._begin_ability(ability)
        for _ in range(20):
            enemy._update_ability(player, game.ParticleSystem())
        assert player.shield_timer == 300, ability


# ---- under the street -------------------------------------------------------------------------

def test_under_the_street_it_can_neither_catch_nor_be_shot(sim):
    e = _phase(sim)
    _run(sim, 5)
    assert e.buried and not e.erupting
    sim.player.world_x = e.world_x                      # right on top of it
    assert not e.check_contact(sim.player, sim.sound, NullParticles(), sim.camera)
    shot = game.Fireball(e.world_x, e.y - e.height // 2, 1, True)
    assert not e.check_hit([shot], NullParticles(), sim.sound)


@pytest.mark.parametrize('under', (True, False))
def test_a_dash_over_it_under_the_street_does_not_stagger_it(sim, under):
    """A perfect dash stunned it through the street, where nothing else touches it (Aman, 31 Dec)."""
    e = _phase(sim)
    if not under:                                       # the same dash, with it up on the street, does
        e._end_ability()
    p = sim.player
    p._since_ready = 60
    e.stunned, e.world_x, e.y, e.vx, e._decision_timer = 0, p.world_x - 80, p.y, p.scroll_speed * 2, 99
    assert e.buried == under
    said = sim.step(1 / 60, Keys({pg.K_LSHIFT}))
    assert bool(said['perfect']) != under and (e.stunned > 0) != under


def test_the_rift_runs_under_the_runner_and_stops_where_they_will_be(sim):
    e, p = _phase(sim), sim.player
    assert e.world_x < p.world_x
    _run(sim, DIVE)
    lead = MARK * p.scroll_speed * game.FULL_SPEED_MULT
    assert e.world_x - p.world_x == pytest.approx(lead, abs=p.scroll_speed * game.FULL_SPEED_MULT + 1)
    marked = e.world_x
    _run(sim, MARK - 2)
    assert e.world_x == marked and e.buried             # the mark is a place in the street


def test_the_mark_is_where_a_runner_held_up_will_be_not_where_full_speed_would_put_them(sim):
    """Walls and jumps hold a runner up.  Marked a full-speed lead ahead, it came up far in front of
    anyone who was not on an empty street: in real runs a NORMAL bot met ten and was caught by none."""
    e, p = _phase(sim), sim.player
    drag = p.scroll_speed * game.FULL_SPEED_MULT / 3    # held up by a third, as terrain does

    def dragged(frames):
        said = []
        for _ in range(frames):
            said.append(sim.step(1 / 60, NONE)['phase'])
            p.world_x -= drag
        return [s for s in said if s]
    dragged(DIVE)
    slow = MARK * (p.scroll_speed * game.FULL_SPEED_MULT - drag)
    assert e.world_x - p.world_x == pytest.approx(slow, abs=0.15 * slow)
    health = p.health
    assert dragged(MARK + ERUPT + 2)[-1] == 'caught' and p.health < health   # going on as they were, it has them


def test_the_mark_is_set_by_how_they_are_running_as_the_dive_ends_not_by_its_whole_length(sim):
    """Held up early in the dive and then running free, a runner is marked at full speed: the mark
    used to be set by the pace over the whole dive, short of them, and two in three who ignored it
    ran past it without trying."""
    e, p = _phase(sim), sim.player
    full = p.scroll_speed * game.FULL_SPEED_MULT
    for f in range(DIVE):
        sim.step(1 / 60, NONE)
        if f < DIVE - tuning.PHASE_PACE_FRAMES - 4:
            p.world_x -= full / 2                       # held to half pace by the street, then free
    assert e.world_x - p.world_x == pytest.approx(MARK * full, abs=full + 1)
    health = p.health
    assert _run(sim, MARK + ERUPT + 2)[-1] == 'caught' and p.health < health


def test_its_eruption_is_wider_round_a_runner_on_the_street_than_one_in_the_air(sim):
    """On the street it takes PHASE_ERUPT_STREET_WIDTH; over it, in a jump, its pillar is
    PHASE_ERUPT_WIDTH across: a runner who leaves the street is the one it can miss."""
    e, p = _phase(sim), sim.player
    assert tuning.PHASE_ERUPT_STREET_WIDTH > tuning.PHASE_ERUPT_WIDTH
    e.erupt_x, e.erupt_y = p.world_x + (tuning.PHASE_ERUPT_STREET_WIDTH + p.width) // 2 - 3, float(game.GROUND_Y)
    e.world_x = e.erupt_x
    p.y, p.on_ground, p.vy = game.GROUND_Y - 30.0, False, -4.0      # just off the street, rising
    assert not _erupts_on(sim, e, p)
    p.y, p.on_ground, p.vy = float(game.GROUND_Y), True, 0.0        # on it
    assert _erupts_on(sim, e, p)


def _erupts_on(sim, e, p):
    """Whether its eruption, played through over a runner held where they are, catches them."""
    e.phase_shift_active, e.current_ability = True, 'phase_shift'
    for left in range(ERUPT, 0, -1):
        e.ability_timer = left
        assert e.erupting
        if e.check_contact(p, sim.sound, NullParticles(), sim.camera):
            return True
    return False


def test_holding_back_from_the_moment_it_dives_is_short_of_it_too(sim):
    """Holding back is the answer whenever it is begun: a runner already held back when the mark is
    set is not taken to be a slow one.  (Filmed: one who held back as soon as the rift ran was caught.)"""
    p = sim.player
    _phase(sim)
    health = p.health
    said = _run(sim, DIVE + MARK + ERUPT + 2, keys=Keys({pg.K_LEFT}))
    assert said == ['mark', 'erupt', 'dodged'] and p.health == health


def test_a_dash_while_it_dives_does_not_throw_its_mark_further_off(sim):
    e, p = _phase(sim), sim.player
    _run(sim, DIVE, press={10: Keys({pg.K_LSHIFT})})
    full = MARK * p.scroll_speed * game.FULL_SPEED_MULT
    assert e.world_x - p.world_x <= full + 2 * p.scroll_speed


def test_it_closes_smoothly_never_jumping_across_the_screen(sim):
    e = _phase(sim)
    xs = []
    for _ in range(DIVE):
        sim.step(1 / 60, NONE)
        xs.append(e.world_x - sim.player.world_x)
    steps = [b - a for a, b in zip(xs, xs[1:])]
    assert min(steps) > 0 and max(steps) < 3 * max(xs) / DIVE + 30


def test_a_trap_and_a_field_of_shards_cannot_touch_it_down_there(sim):
    e, p = _phase(sim), sim.player
    sim.trap = game.traps.Trap.armed_at(p.world_x + 120, float(game.GROUND_Y))
    sim.rubble.append(game.shatter.Rubble.from_wall(p.world_x + 160, p.world_x + 230, seed=0))
    _run(sim, DIVE - 4)
    assert e.world_x > sim.rubble[-1].right             # it has run under both
    assert e.buried and e.stunned == 0 and e.jammed == 0 and sim.trap is not None


# ---- the eruption -----------------------------------------------------------------------------

def test_a_runner_who_just_runs_on_is_caught_as_it_erupts(sim):
    e, p = _phase(sim), sim.player
    health = p.health
    said = _run(sim, DIVE + MARK + ERUPT + 2)
    assert p.health == health - game.PHANTOM_CONTACT_DAMAGE
    assert said[0] == 'mark' and said[-1] == 'caught' and 'dodged' not in said
    assert not e.phase_shift_active and not e.buried


def test_caught_the_runner_is_thrown_up_with_its_pillar_before_the_hit_lands(sim):
    """The eruption was cut on its first frame by the catch, so the pillar the mark warned of was
    never seen to come up: the hit lands as it tops out, the runner carried up off the street."""
    e, p = _phase(sim), sim.player
    health, at = p.health, {}
    for f in range(DIVE + MARK + ERUPT + 2):
        what = sim.step(1 / 60, NONE)['phase']
        if what:
            at[what] = (f, p.y)
        if p.health < health:
            break
    assert at['caught'][0] - at['erupt'][0] == ERUPT - 1           # the whole eruption plays first
    assert at['caught'][1] < game.GROUND_Y - 20                     # ...with them up in it


def test_its_pillar_is_taller_than_a_jump(sim):
    """A runner here is in the air half the time: waist high (45 px), it came up under ten of a
    NORMAL bot's jumps in real runs and caught none of them."""
    top = game.PLAYER_JUMP_POWER ** 2 / (2 * game.GRAVITY)
    assert tuning.PHASE_ERUPT_HEIGHT > top
    e, p = _phase(sim), sim.player
    health = p.health
    jump = Keys({pg.K_SPACE})
    at = DIVE + MARK - 16
    said = _run(sim, DIVE + MARK + ERUPT + 2, press={f: jump for f in range(at, at + 20)})
    assert said[-1] == 'caught' and p.health < health


def test_holding_back_stops_short_of_it_and_runs_past_it_spent(sim):
    e, p = _phase(sim), sim.player
    health, combo = p.health, p.combo
    hold = Keys({pg.K_LEFT})
    said = _run(sim, DIVE + MARK + ERUPT + 2, press={f: hold for f in range(DIVE, DIVE + MARK + ERUPT)})
    assert said == ['mark', 'erupt', 'dodged'] and p.health == health
    assert e.stunned >= tuning.PHASE_SPENT_FRAMES - 3 and e.stun_count == 1
    assert p.combo == combo + tuning.COMBO_STYLE_SLIP and sim.slips == 1   # style
    assert sim.enemy.world_x > p.world_x                # it came up ahead of them...
    _run(sim, 40)
    assert p.health == health and p.world_x > sim.enemy.world_x     # ...and they are past it


def test_a_dash_is_past_it_before_it_surfaces(sim):
    p = sim.player
    _phase(sim)
    health = p.health
    said = _run(sim, DIVE + MARK + ERUPT + 2, press={DIVE + 8: Keys({pg.K_LSHIFT})})
    assert said == ['mark', 'erupt', 'dodged'] and p.health == health


def test_it_is_thrown_up_its_pillar_and_comes_down_on_the_street(sim):
    e = _phase(sim)
    _run(sim, DIVE + MARK + ERUPT, press={f: Keys({pg.K_LEFT}) for f in range(DIVE, DIVE + MARK + ERUPT)})
    assert e.y < game.GROUND_Y - (tuning.PHASE_ERUPT_HEIGHT - e.height) + 30     # up at the top of it
    _run(sim, 50)
    assert e.y == pytest.approx(game.GROUND_Y, abs=2) and e.on_ground


def test_a_runner_who_runs_into_the_column_as_it_rises_is_caught(sim):
    """Critic, round 2: it caught only what was over the mark on its first frame, so a runner who
    reached the column a frame later stood in the drawn pillar unhurt.  It catches on every frame it
    rises, at the street's width round a runner on the street."""
    e, p = _phase(sim), sim.player
    p.y, p.on_ground, p.vy = float(game.GROUND_Y), True, 0.0
    e.erupt_y = float(game.GROUND_Y)
    e.world_x = e.erupt_x = p.world_x + (tuning.PHASE_ERUPT_STREET_WIDTH + p.width) // 2 + 4   # just short
    e.phase_shift_active, e.current_ability = True, 'phase_shift'
    caught = False
    for left in range(ERUPT, 0, -1):
        e.ability_timer = left
        caught = e.check_contact(p, sim.sound, NullParticles(), sim.camera) or caught
        p.world_x += 3.0                                # running on into it
    assert caught


def test_a_runner_up_on_a_ledge_is_out_of_its_reach(sim):
    e, p = _phase(sim), sim.player
    e.ability_timer = ERUPT                             # erupting, right under them
    e.world_x = e.erupt_x = p.world_x
    assert e.erupting
    p.y = game.GROUND_Y - tuning.PHASE_ERUPT_HEIGHT - 4
    assert not _erupts_on(sim, e, p)
    p.y = float(game.GROUND_Y)
    assert _erupts_on(sim, e, p)


def test_a_shield_takes_the_eruption(sim):
    p = sim.player
    _phase(sim)
    p.shield_timer, health = 600, p.health
    said = _run(sim, DIVE + MARK + ERUPT + 2)
    assert p.health == health and said[-1] == 'caught' and 'dodged' not in said


def test_it_never_comes_up_out_of_a_pit(sim):
    e, p = _phase(sim), sim.player
    lead = MARK * p.scroll_speed * game.FULL_SPEED_MULT
    around = p.world_x + DIVE * p.scroll_speed * game.FULL_SPEED_MULT + lead    # where it would mark
    sim.world.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, int(around - 90) + 10_000, 100),
                              game.Platform(int(around + 90), game.GROUND_Y, 1_000_000, 100)]
    _run(sim, DIVE + 2)
    assert any(pl.x <= e.world_x <= pl.x + pl.width for pl in sim.world.platforms), e.world_x - around


def test_it_never_comes_up_inside_a_wall(sim):
    e, p = _phase(sim), sim.player
    lead = MARK * p.scroll_speed * game.FULL_SPEED_MULT
    around = p.world_x + DIVE * p.scroll_speed * game.FULL_SPEED_MULT + lead    # where it would mark
    wall = game.Obstacle(int(around - 40), game.GROUND_Y, 'barrier')
    sim.world.obstacles.append(wall)
    _run(sim, DIVE + 2)
    assert not e.erupt_rect().inflate(10, 0).colliderect(wall.get_rect()), (e.erupt_x, tuple(wall.get_rect()))


def test_a_shot_as_it_surfaces_still_stuns_it(sim):
    e = _phase(sim)
    _run(sim, DIVE + MARK + 1, press={f: Keys({pg.K_LEFT}) for f in range(DIVE, DIVE + MARK + 1)})
    assert e.erupting
    shot = game.Fireball(e.world_x, e.y - e.height // 2, 1, True)
    assert e.check_hit([shot], NullParticles(), sim.sound)
    assert not e.phase_shift_active and not e.erupting


def test_a_reversal_pulls_it_out_of_the_street(sim):
    e = _phase(sim)
    _run(sim, 10)
    sim._reverse([e], sim._events())
    assert not e.buried and not e.phase_shift_active and e.fleeing > 0


def test_it_is_heard_going_under_and_coming_up(sim):
    _phase(sim)
    before = dict(sim.sound.counts)
    _run(sim, DIVE + MARK + ERUPT + 2, keys=Keys({pg.K_LEFT}))
    assert sim.sound.counts.get('phantom_tell', 0) > before.get('phantom_tell', 0)      # the mark
    assert sim.sound.counts.get('smash', 0) > before.get('smash', 0)                    # the eruption


# ---- the game's own players jump it ------------------------------------------------------------

def _marks_met(sim, keys_of, marks=6):
    """(caught, dodged) over *marks* Phase Shifts on a bare street, with the pips put back."""
    p, e, said = sim.player, sim.enemy, []
    for _ in range(marks):
        e.stunned, e.attack_cooldown, p.invincible = 0, 0, 0
        e.world_x = p.world_x - 300
        _phase(sim)
        for _ in range(DIVE + MARK + ERUPT + 80):
            p.health = p.max_health
            what = sim.step(1 / 60, keys_of())['phase']
            if what in ('caught', 'dodged'):
                said.append(what)
    return said.count('caught'), said.count('dodged')


def test_a_hard_bot_holds_back_short_of_the_marks(sim):
    from phantom_chase import bots
    bot = bots.RunnerBot("hard", 3)
    caught, dodged = _marks_met(sim, lambda: bot(sim, sim.seats[0]), marks=20)
    assert caught + dodged == 20 and dodged >= 14, (caught, dodged)


def test_a_scripted_player_holds_back_short_of_most_of_them_and_not_all(sim):
    from phantom.players.archetypes import make_player
    player = make_player('panicker', 3)          # without the reflex it is caught by all 20
    caught, dodged = _marks_met(sim, lambda: player(sim, sim.frame), marks=20)
    assert caught + dodged == 20 and 10 <= dodged < 20, (caught, dodged)


# ---- what the player is told ------------------------------------------------------------------

def test_the_banner_says_where_it_is_and_what_to_do():
    colour, words = game.ChaserEnemy.ability_text('PHASE SHIFT!')
    assert 'UNDER THE STREET' in words and 'OFF ITS MARK' in words and 'WALLS' not in words
    assert game.ChaserEnemy.ability_text('SHIELD BREAK!')[1] == ''


# ---- a dodge, said ---------------------------------------------------------------------------

def test_a_dodge_is_stamped_slipped_over_it_and_held_as_a_perfect_dash(tmp_path, monkeypatch):
    """COUNTER!, SPIKED! and CROSSFIRE! were each said; a dodged Phase Shift paid style and said
    nothing."""
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "slip_save.json"))
    g = game.Game()
    g.start_game()
    g.state = game.STATE_PLAYING
    g._hitstop = 0
    events = g.sim._events()
    events['phase'] = 'dodged'
    g._crossfire_news(events)
    assert g._hitstop == game.HITSTOP_PERFECT
    said = []
    monkeypatch.setattr(game.impact, "draw", lambda surface, text, size, colour, icon, *a, **k: said.append((text, icon)))
    g._draw_crossfire()
    assert said == [("SLIPPED!", game.impact.STYLES['slip'][1])]
