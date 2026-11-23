"""The power-ups, each made part of the chase rather than generic runner stock (scored 5/10).

SHIELD takes one hit, whatever it is, and breaks; taken on the Phantom's catch it goes off in its
face, a blast like a trap's.  It used to make the runner untouchable for 10 s, which took the chase
away rather than adding to it.  SPEED is OVERDRIVE: the boost, and dashes that never tire while
it lasts, so they can be chained.  MAGNET pulls the coins in and counts each one double on the
combo, and so on the Reversal's meter."""

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, Keys, NullParticles
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import tuning

pg = game.pygame
NONE = Keys()


def _bare(s):
    s.calendar = False
    w = s.world
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    return s


@pytest.fixture
def sim():
    set_seed(5)
    s = _bare(make_sim({**game.STARTER_LOADOUT, **game.SUPER_LOADOUT}, sound=CountingSound()).reset())
    s.game_time = 20.0
    for _ in range(30):
        s.step(1 / 60, NONE)
    s.enemy.world_x = s.player.world_x - 600
    return s


def _take(sim, ptype):
    p = sim.player
    sim.world.powerups.append(game.PowerUp(p.world_x + 10, p.y - p.height // 2, ptype))
    sim.step(1 / 60, NONE)
    assert sim.world.powerups[-1].collected


# ---- SHIELD: one hit, and a blast in the Phantom's face ------------------------------------------

def test_the_shield_takes_one_hit_and_breaks(sim):
    p = sim.player
    _take(sim, 'shield')
    health = p.health
    sim.world.obstacles.append(game.Obstacle(int(p.world_x + 30), game.GROUND_Y, 'hazard'))
    for _ in range(20):
        sim.step(1 / 60, NONE)
    assert p.health == health and p.shield_timer == 0             # the spikes broke it
    p.invincible = 0
    sim.world.obstacles.append(game.Obstacle(int(p.world_x + 30), game.GROUND_Y, 'hazard'))
    for _ in range(20):
        sim.step(1 / 60, NONE)
    assert p.health == health - game.SPIKE_DAMAGE                 # the next one is a hit


def test_a_broken_shield_leaves_a_moment_to_get_clear(sim):
    p = sim.player
    p.shield_timer = tuning.SHIELD_FRAMES
    assert p.absorb() and p.invincible >= tuning.HIT_INVINCIBLE_FRAMES     # as long as a hit would have left
    assert not p.absorb()


def test_caught_with_a_shield_it_goes_off_in_the_phantom_s_face(sim):
    p, e = sim.player, sim.enemy
    _take(sim, 'shield')
    health = p.health
    e.world_x, e.y, e.stunned, e.attack_cooldown = p.world_x - 10, p.y, 0, 0
    said = sim.step(1 / 60, NONE)
    assert p.health == health and p.shield_timer == 0
    assert said['shield'] == 'blast'
    assert e.stunned >= tuning.SHIELD_BLAST_STUN - 2
    for _ in range(40):
        sim.step(1 / 60, NONE)
    assert p.world_x - e.world_x > tuning.SHIELD_BLAST_PX * 0.8    # thrown back like a trap's blast


def test_the_shield_no_longer_runs_out_on_its_own_quickly(sim):
    assert tuning.SHIELD_FRAMES >= 20 * 60


# ---- SPEED: OVERDRIVE --------------------------------------------------------------------------

def test_overdrive_dashes_never_tire(sim):
    p = sim.player
    dash = Keys({pg.K_LSHIFT})

    def chain(dashes, boosted):
        tired = 0
        for _ in range(dashes):
            while p.dash_cooldown > 0 or p.dash_timer > 0:
                sim.step(1 / 60, NONE)
            if boosted:
                p.speed_boost_timer = tuning.SPEED_BOOST_FRAMES
            sim.step(1 / 60, dash)
            sim.step(1 / 60, NONE)
            tired = max(tired, p.dash_fatigue)
        return tired
    assert chain(3, boosted=False) > 0                  # pressed the moment it is back, it tires
    p.ready_dash()
    assert chain(3, boosted=True) == 0 and p.winded == 0


# ---- MAGNET: coins count double ----------------------------------------------------------------

def test_with_the_magnet_each_coin_counts_double_on_the_combo_and_the_meter(sim):
    p = sim.player
    sim.world.coins.append(game.Coin(p.world_x + 5, p.y - p.height // 2))
    sim.step(1 / 60, NONE)
    combo, meter = p.combo, sim.super_charge
    assert combo == 1
    p.magnet_timer = tuning.MAGNET_FRAMES
    sim.world.coins.append(game.Coin(p.world_x + 5, p.y - p.height // 2))
    sim.step(1 / 60, NONE)
    assert p.combo == combo + tuning.MAGNET_COMBO_MULT and sim.super_charge == meter + tuning.MAGNET_COMBO_MULT


# ---- what the player is told --------------------------------------------------------------------

def test_a_shield_blast_is_said_over_the_phantom(monkeypatch):
    import tempfile, os
    monkeypatch.setattr(game, "SAVE_FILE", os.path.join(tempfile.mkdtemp(), "save.json"))
    g = game.Game()
    g.start_game()
    g.state = game.STATE_PLAYING
    events = g.sim._events()
    events['shield'] = 'blast'
    g._crossfire_news(events)
    said = []
    monkeypatch.setattr(game.impact, "draw", lambda surface, text, *a, **k: said.append(text))   # stamped in (impact.py)
    g.world_ready = True
    g._draw_crossfire()
    assert said == ["SHIELD BLAST!"]


def test_the_hud_names_overdrive():
    names = [row[3] for row in game.Game.HUD_POWER_UPS]
    assert names == ["SHIELD", "OVERDRIVE", "MAGNET"]


# ---- the heal: it turns up once you are hurt ------------------------------------------------
# It was only made while the runner was under half health, and then in one chunk in 25: Aman
# never saw one in a run, not even after a revive (which puts the runner back to full).

def _heals_made(seed, ratio, chunks):
    set_seed(seed)
    w = make_sim().reset().world
    w.player_health_ratio = ratio
    first = max(p.chunk_id for p in w.platforms) + 1
    for cid in range(first, first + chunks):
        w.generate_chunk(cid)
    return [pu for pu in w.powerups if pu.ptype == 'heal' and pu.chunk_id >= first]


@pytest.mark.parametrize("seed", range(6))
def test_one_pip_down_a_heal_turns_up_within_the_promised_stretch(seed):
    pips = game.PLAYER_PIPS
    assert _heals_made(seed, (pips - 1) / pips, tuning.HEAL_EVERY_CHUNKS)


def test_a_whole_runner_is_never_offered_one():
    assert not _heals_made(3, 1.0, 4 * tuning.HEAL_EVERY_CHUNKS)
