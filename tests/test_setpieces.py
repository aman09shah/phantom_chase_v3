"""Once per district the Phantom does something it never otherwise does: an ambush, or a split."""

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import districts as D
from phantom_chase import sprites

pg = game.pygame
C = D.DISTRICT_CHUNKS


@pytest.fixture
def sim():
    set_seed(0)
    sim = make_sim({"dash": 2, "shoot": 2}, sound=CountingSound())
    sim.reset()
    sim.game_time = 30.0
    return sim


def _at_chunk(sim, chunk):
    sim.player.world_x = chunk * game.CHUNK_WIDTH + 10
    sim.enemy.world_x = sim.player.world_x - 200
    sim.enemy.stunned = 0


def _run(sim, frames, *held):
    seen = []
    for _ in range(frames):
        sim.player.invincible = 2
        sim.player.health = sim.player.max_health
        ev = sim.step(1 / 60, Keys(held))
        if ev["setpiece"]:
            seen.append(ev["setpiece"])
    return seen


def test_neon_row_ambushes_late_and_later_districts_each_have_one():
    kinds = [D.of_chunk(n * C).setpiece for n in range(5)]
    assert kinds == ["ambush", "split", "ambush", "split", "ambush"]


def test_it_is_warned_like_a_tell_then_happens_once(sim):
    _at_chunk(sim, game.SETPIECE_FIRST_CHUNK - 1)
    assert _run(sim, 5) == []
    _at_chunk(sim, game.SETPIECE_FIRST_CHUNK)
    seen = _run(sim, game.SETPIECE_WARN_FRAMES + 5)
    assert seen == [("warn", "ambush"), ("start", "ambush")]
    assert sim.sound.counts.get("phantom_tell", 0) >= 1
    _at_chunk(sim, game.SETPIECE_FIRST_CHUNK + 1)
    assert _run(sim, game.SETPIECE_WARN_FRAMES + 5) == []           # once per district


def test_later_districts_play_theirs_well_into_the_district(sim):
    _at_chunk(sim, C + game.SETPIECE_AT_CHUNK - 1)
    sim.setpieces_done.add(0)
    assert _run(sim, 5) == []
    _at_chunk(sim, C + game.SETPIECE_AT_CHUNK)
    assert _run(sim, game.SETPIECE_WARN_FRAMES + 5)[-1] == ("start", "split")


def test_the_ambush_comes_at_you_from_ahead(sim):
    sim._ambush()
    e = sim.enemy
    ahead = e.world_x - sim.player.world_x
    assert ahead == pytest.approx(game.AMBUSH_AHEAD_PX)
    _run(sim, 30)
    assert 0 < e.world_x - sim.player.world_x < ahead                 # closing from the front
    assert e._last_dx < 0                                             # and facing the runner


def test_a_shot_stops_an_ambush(sim):
    sim._ambush()
    _run(sim, 20)
    stuns = sim.enemy.stun_count
    for frame in range(60):
        sim.player.charges = sim.player.charges_max         # a charge every press: one shot a press
        _run(sim, 1, *((pg.K_f,) if frame % 2 == 0 else ()))
        if sim.enemy.stun_count > stuns:
            break
    assert sim.enemy.stun_count > stuns


def test_the_split_echo_catches_but_has_no_abilities_or_gun(sim):
    sim._split()
    echo = sim.echo
    assert echo.is_echo and echo.life == game.SPLIT_FRAMES
    echo.stunned = 0
    echo.ability_requested = True
    echo.ability_cycle_timer = 10_000
    sim.step(1 / 60, Keys(()))
    assert echo.current_ability is None and echo.telegraph is None and not echo.can_shoot
    echo.world_x, echo.y, echo.attack_cooldown = sim.player.world_x, sim.player.y, 0
    sim.player.invincible, before = 0, sim.player.health
    sim.step(1 / 60, Keys(()))
    assert sim.player.health == before - 1 and sim.player.last_hurt_by == "phantom"


def test_the_echo_fades_after_a_while(sim):
    sim._split()
    _run(sim, game.SPLIT_FRAMES + 2)
    assert sim.echo is None


def test_facing_left_is_a_mirror_image():
    right = sprites.phantom_frame((100, 40, 40), game.NEON_RED, 0, 0)
    left = sprites.phantom_frame((100, 40, 40), game.NEON_RED, 0, 0, 0, True)
    assert left is not right
    assert pg.image.tobytes(pg.transform.flip(left, True, False), "RGBA") == pg.image.tobytes(right, "RGBA")


def test_the_shell_announces_and_draws_them(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = game.Game()
    g.start_game()
    g.sim.game_time = 30.0
    g.update(1 / 60)
    g.sim.setpiece = ["split", 1]
    g.update(1 / 60)
    assert g._setpiece_banner[:2] == ("start", "split")
    assert g.sim.echo is not None
    g.draw()
    g.sim._ambush()
    g.update(1 / 60)
    g.draw()


@pytest.mark.parametrize("district", [0, 1])           # Neon Row's ambush, the Stacks' split
def test_a_phantom_a_person_steers_never_plays_a_set_piece(district):
    """The set pieces are the scripted Phantom's: in versus (and the HUNT) a person steers it, and the
    ambush used to throw their Phantom from behind the runners to in front of them, the split to set a
    scripted echo running beside it."""
    from phantom_chase import versus
    sim = make_sim()
    sim.rules = versus.VersusRules()
    Seat = game.Seat
    sim.reset(seed=4, seats=[Seat(Seat.PHANTOM), Seat(Seat.RUNNER, {"dash": 2}), Seat(Seat.RUNNER, {"dash": 2})])
    at = district * C + (game.SETPIECE_FIRST_CHUNK if district == 0 else game.SETPIECE_AT_CHUNK)
    for k, seat in enumerate(sim.runners):
        seat.player.world_x = at * game.CHUNK_WIDTH + 10 + 60 * k
    sim.camera.x = sim.runners[-1].player.world_x - game.VERSUS_LEAD_AT
    sim.enemy.world_x = sim.camera.x + 200
    seen = []
    for _ in range(game.SETPIECE_WARN_FRAMES + 30):
        for seat in sim.runners:
            seat.player.invincible, seat.player.health = 2, seat.player.max_health
        before = sim.enemy.world_x
        events = sim.step(1 / 60, [Keys(())] * 3)
        seen += [ev["setpiece"] for ev in events if ev["setpiece"]]
        assert abs(sim.enemy.world_x - before) < 60, "the Phantom was thrown"
    assert seen == [] and sim.echo is None
