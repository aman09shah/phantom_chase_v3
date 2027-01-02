"""Loads: a crate on a cord over the street, shot or dashed loose, that comes down on the Phantom (loads.py).  On a real SimCore."""
import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS, CountingSound, Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import bots, hunt, loads, tuning

pg, STEP = game.pygame, 1 / 60
ALL = {"double_jump": 1, "dash": 2, "shoot": 2, "trap": 1}


def _street(crate=900, gap=150):
    """Bare road, a crate *crate* px ahead, and the Phantom *gap* behind, running."""
    set_seed(0)
    sim = make_sim(ALL, sound=CountingSound()).reset()
    sim.game_time = 20.0
    w, p, e = sim.world, sim.player, sim.enemy
    w.platforms = [game.Platform(-3000, game.GROUND_Y, 20000, 100)]
    w.obstacles, w.lasers, w.pads, w.vents, w.coins, w.powerups = [], [], [], [], [], []
    w.generated_chunks = set(range(-5, 40))
    p.y, p.vy, p.on_ground = float(game.GROUND_Y), 0.0, True
    ld = loads.Load(p.world_x + crate)
    w.loads = [ld]
    e.world_x, e.y, e.on_ground, e.active = p.world_x - gap, float(game.GROUND_Y), True, True
    return sim, ld


def _held_behind(sim, gap):
    """The Phantom kept *gap* behind, and nothing of its own begun."""
    e = sim.enemy
    e.world_x, e.telegraph, e.current_ability, e.ability_cycle_timer, e.shot_charge = sim.player.world_x - gap, None, None, 0, 0


def _until(sim, when, gap=150, limit=400):
    for _ in range(limit):
        if when():
            return
        _held_behind(sim, gap)
        sim.step(STEP, NO_KEYS)
    raise AssertionError('never came to it')


def _down(sim, ld, key):
    """*key* pressed now, then nothing until the crate is on the street: the events of each step."""
    seen = [sim.step(STEP, Keys({key}))]
    for _ in range(80):
        seen.append(sim.step(STEP, NO_KEYS))
        if ld.landed:
            return seen
    return seen


@pytest.mark.parametrize("gap", (60, 150, 260))
def test_shot_when_its_cord_is_lit_it_comes_down_on_the_phantom(gap):
    sim, ld = _street()
    p, e = sim.player, sim.enemy
    _until(sim, lambda: ld.ripe and p.world_x > ld.x, gap)
    coins, combo = p.coins, p.combo
    seen = _down(sim, ld, pg.K_f)
    assert [ev['crossfire'] for ev in seen].count('load') == 1
    assert (p.coins - coins, p.combo - combo) == (tuning.LOAD_COINS, tuning.COMBO_STYLE_LOAD)
    assert e.stunned >= tuning.LOAD_STUN - 8 and e.crushed and sim.loads_landed == 1


def test_dashed_through_it_comes_down_too():
    sim, ld = _street()
    p = sim.player
    _until(sim, lambda: ld.ripe and 0 < ld.x - p.world_x < 60, 200)
    _down(sim, ld, pg.K_LSHIFT)
    assert sim.loads_landed == 1


def test_running_past_it_does_not_cut_it():
    sim, ld = _street()
    _until(sim, lambda: sim.player.world_x > ld.x + 300)
    assert ld.fell is None and ld in sim.world.loads


def test_cut_with_nobody_coming_it_only_breaks_on_the_street():
    sim, ld = _street()
    sim.enemy.active = False
    p = sim.player
    while p.world_x < ld.x + 30:
        sim.step(STEP, NO_KEYS)
        sim.enemy.active = False
    assert not ld.ripe                                          # and it did not say it would land
    coins = p.coins
    _down(sim, ld, pg.K_f)
    assert ld.landed and ld not in sim.world.loads and sim.loads_landed == 0 and p.coins == coins


def test_its_cord_is_not_lit_for_a_phantom_too_far_back_to_be_under_it():
    sim, ld = _street()
    _until(sim, lambda: sim.player.world_x > ld.x + 20, gap=450)
    assert ld.fell is None and not ld.ripe


@pytest.mark.parametrize("beside, caught", ((tuning.LOAD_SPLASH - 10, True), (tuning.LOAD_SPLASH + 10, False)))
def test_breaking_on_the_street_it_takes_a_phantom_just_beside_it_and_no_further(beside, caught):
    sim, ld = _street()
    e, p = sim.enemy, sim.player
    p.world_x, ld.by, ld.fell = ld.x + 900, sim.seats[0], tuning.LOAD_FALL_FRAMES - 1
    e.world_x, e.stunned = ld.left - e.width / 2 - beside, 30       # held where it stands
    sim.step(STEP, NO_KEYS)
    assert bool(sim.loads_landed) == caught


def test_it_lies_on_the_phantom_until_that_heaves_it_off():
    sim, ld = _street()
    _until(sim, lambda: ld.ripe and sim.player.world_x > ld.x)
    _down(sim, ld, pg.K_f)
    e = sim.enemy
    while e.stunned > tuning.LOAD_HEAVE + 1:
        assert ld in sim.world.loads and ld.left < e.world_x < ld.right
        sim.step(STEP, NO_KEYS)
    for _ in range(3):
        sim.step(STEP, NO_KEYS)
    assert ld not in sim.world.loads


def test_it_never_hurts_a_runner_or_holds_them_up():
    sim, ld = _street()
    p = sim.player
    ld.fell, ld.by = 0, sim.seats[0]                            # coming down right on them
    p.world_x, sim.enemy.active = ld.x - 60, False
    health, was = p.health, p.world_x
    for _ in range(30):
        sim.enemy.active = False
        sim.step(STEP, NO_KEYS)
        assert p.world_x > was
        was = p.world_x
    assert p.health == health


def test_one_hangs_in_the_first_street_and_often_after_it_clear_of_everything():
    firsts, per_km = [], []
    for seed in range(20):
        set_seed(seed)
        w = game.InfiniteWorldGenerator()
        w.allowed_obstacle_types = ['barrier', 'hazard']
        for c in range(80):
            w.generate_chunk(c)
        xs = [ld.x for ld in w.loads]
        firsts.append(xs[0] / tuning.PX_PER_M)
        per_km.append(len(xs) / 1.28)
        for ld in w.loads:
            assert ld.x >= tuning.LOAD_FROM_M * tuning.PX_PER_M
            assert any(p.is_ground and p.x <= ld.left and p.x + p.width >= ld.right for p in w.platforms)
            for thing in [p.get_rect() for p in w.platforms if not p.is_ground] + [o.get_rect() for o in w.obstacles]:
                assert thing.right <= ld.left or thing.left >= ld.right, (seed, ld.x, thing)
            assert not any(a < ld.right and b > ld.left for a, b in w.gaps)
    assert max(firsts) < 400 and sorted(firsts)[len(firsts) // 2] < 220, firsts
    assert sum(per_km) / len(per_km) >= 5, per_km


def test_the_game_says_what_it_paid_and_its_tip_names_the_shoot_key():
    assert f"+{tuning.LOAD_COINS} " in game.Game.EVENT_WORDS['load']
    assert game.Game.TIP_TEXT['load'][0] == 'shoot'


def test_its_tip_comes_up_at_a_cord_with_the_phantom_coming_and_goes_once_one_is_cut(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = game.Game()
    g.start_game()
    g.tips_done = set(g.TIP_ORDER) - {'load'}
    sim, p = g.sim, g.sim.player
    sim.world.loads, sim.enemy.active, sim.enemy.world_x = [], True, p.world_x - 200
    g._update_tips(g._tip_snapshot(), NO_KEYS)
    assert g._tip is None
    sim.world.loads = [loads.Load(p.world_x + 100)]
    g._update_tips(g._tip_snapshot(), NO_KEYS)
    assert g._tip == 'load'
    sim.loads_cut = 1
    g._update_tips(g._tip_snapshot(), NO_KEYS)
    assert g._tip is None and 'load' in g.tips_done


def test_a_run_put_back_has_its_crates_as_they_were():
    sim, ld = _street()
    _until(sim, lambda: ld.ripe and sim.player.world_x > ld.x)
    _down(sim, ld, pg.K_f)
    kept = sim.snapshot()
    first = [(sim.step(STEP, NO_KEYS), sim.enemy.world_x, len(sim.world.loads))[1:] for _ in range(120)]
    sim.restore(kept)
    assert [(sim.step(STEP, NO_KEYS), sim.enemy.world_x, len(sim.world.loads))[1:] for _ in range(120)] == first


def test_the_droid_of_a_hunt_drops_one_on_you_and_you_are_told_what_it_was():
    sim, ld = _street()
    bot = bots.RunnerBot('hard', 1)
    bot._loads[round(ld.x)] = (True, 0)                         # one it has made up its mind to drop
    for _ in range(300):
        _held_behind(sim, 150) if ld.fell is None else None
        sim.step(STEP, bot(sim, sim.seats[0]))
        if sim.loads_landed:
            break
    assert sim.loads_landed == 1
    assert 'load' in hunt.STUNS
