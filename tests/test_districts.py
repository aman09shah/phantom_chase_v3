"""Districts: the city changes every ~300 m, with a clear breather as each begins."""

import random

import pytest

from phantom.headless import game
from phantom_chase import districts as D

C = D.DISTRICT_CHUNKS


def test_a_run_starts_in_neon_row_exactly_as_the_game_was():
    first = D.DISTRICTS[0]
    assert all(D.of_chunk(c) is first for c in range(C))
    assert (first.gap_mult, first.spike_mult, first.ledges, first.walls) == (1.0, 1.0, 0, 0)
    assert first.edge == game.NEON_CYAN and first.music == "game"
    assert not any(D.in_breather(c) for c in range(C))


def test_then_the_others_in_a_cycle():
    order = [D.of_chunk(n * C).key for n in range(1, 9)]
    assert order == ["stacks", "foundry", "skyway", "blackout"] * 2
    assert all(d.music in game.MUSIC_NAMES for d in D.DISTRICTS)


def test_each_new_district_opens_with_a_breather():
    for n in (1, 2, 5):
        start = n * C
        assert [D.in_breather(c) for c in range(start - 1, start + D.BREATHER_CHUNKS + 1)] == \
            [False] + [True] * D.BREATHER_CHUNKS + [False]


def test_colours_blend_across_the_breather_without_a_jump():
    start = C * game.CHUNK_WIDTH
    end = (C + D.BREATHER_CHUNKS) * game.CHUNK_WIDTH
    first, second = D.DISTRICTS[:2]
    assert D.palette_at(start) == (second, first, 0.0)          # the old district's colours, at first
    assert D.palette_at(end) == (second, None, 1.0)
    shares = [D.palette_at(x)[2] for x in range(start, end + 1, 100)]
    assert shares == sorted(shares) and max(b - a for a, b in zip(shares, shares[1:])) < 0.1


def _world(chunks, allowed=("barrier", "hazard"), seed=3):
    random.seed(seed)
    world = game.InfiniteWorldGenerator()
    world.mid_level = False         # the street itself: the middle level's platforms are only added to it (test_midway.py)
    world.allowed_obstacle_types = list(allowed)
    for c in chunks:
        world.generate_chunk(c)
    return world


def test_the_breather_is_clear_street():
    for n in (1, 2, 3, 4):
        chunks = range(n * C, n * C + D.BREATHER_CHUNKS)
        world = _world(chunks)
        assert not world.obstacles
        assert not world.gaps
        assert all(p.height >= 100 for p in world.platforms)             # ground only


def _stats(n, samples=300):
    """Gaps, spikes, walls and ledges per chunk over many chunks of district n (breather excluded)."""
    chunks = [n * C + D.BREATHER_CHUNKS + k % (C - D.BREATHER_CHUNKS) + (k // (C - D.BREATHER_CHUNKS)) * 4 * C
              for k in range(samples)]
    totals = {"gaps": 0, "spikes": 0, "obstacles": 0, "ledges": 0}
    for i, c in enumerate(chunks):
        world = _world([c], seed=i)
        totals["gaps"] += len(world.gaps)
        totals["spikes"] += sum(o.otype == "hazard" for o in world.obstacles)
        totals["obstacles"] += sum(o.y == game.GROUND_Y for o in world.obstacles)
        totals["ledges"] += sum(p.height < 100 for p in world.platforms)
    return {k: v / samples for k, v in totals.items()}


@pytest.mark.parametrize("n, key, more", [(1, "stacks", "ledges"), (2, "foundry", "spikes"),
                                           (3, "skyway", "gaps"), (4, "blackout", "obstacles")])
def test_each_district_leans_on_its_own_hazard(n, key, more):
    """Against the same stretch of the run played as Neon Row's mix."""
    assert D.of_chunk(n * C).key == key
    theirs = _stats(n)
    original = D.of_chunk
    try:
        D.of_chunk = lambda chunk: D.DISTRICTS[0]
        baseline = _stats(n)
    finally:
        D.of_chunk = original
    assert theirs[more] > baseline[more] * 1.15, (theirs, baseline)


def test_what_you_stand_on_wears_its_districts_neon():
    """And no district's is red, which hurts, or the amber of what breaks or is used."""
    for n, d in enumerate(D.DISTRICTS):
        world = _world(range(n * C + 3, n * C + 7))
        assert {(p.edge, p.accent) for p in world.platforms} == {(d.rail, d.rail_low)}, d.name
        hue = game.pygame.Color(*d.rail).hsva[0]
        assert all(abs((hue - game.pygame.Color(*c).hsva[0] + 180) % 360 - 180) > 30 for c in (game.hl.DANGER, game.hl.USE)), d.name
    assert len({d.rail for d in D.DISTRICTS}) == len(D.DISTRICTS)


def test_entering_a_district_names_it_and_changes_the_music(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = game.Game()
    g.start_game()
    tracks = []
    monkeypatch.setattr(g.sound, "play_music", lambda track, fade_ms=0: tracks.append((track, fade_ms)))
    g.update(1 / 60)
    assert g.sim.district == 0 and g._district_card is None
    g.player.world_x = (C + 0.5) * game.CHUNK_WIDTH
    g.player.invincible = 999
    g.update(1 / 60)
    assert g.sim.district == 1
    n, district, _ = g._district_card
    assert (n, district.key) == (1, "stacks")
    assert tracks == [("game_stacks", 1500)]
    g.update(1 / 60)
    assert len(tracks) == 1                          # once, not every frame
    g.draw()
    g.game_time += g.DISTRICT_CARD_S
    g.draw()                                         # and gone

def test_the_lap_counts_whole_passes_through_the_cycle():
    assert D.lap(0) == 0                       # Neon Row opens the run and never comes back
    assert D.lap(4 * C) == 0                   # ...through Blackout is still the first pass
    assert D.lap(5 * C) == 1                   # coming back round to The Stacks is the second
    assert D.lap(9 * C) == 2


def test_a_district_alternates_its_set_piece_on_later_passes():
    # A long run used to get the same trick from the same district every time it
    # came round: the second Stacks split in two exactly as the first one had.
    first, second, third = 1 * C, 5 * C, 9 * C
    assert D.of_chunk(first).key == D.of_chunk(second).key == D.of_chunk(third).key
    assert D.setpiece_at(first) == D.of_chunk(first).setpiece == "split"
    assert D.setpiece_at(second) == "ambush"
    assert D.setpiece_at(third) == "split"


def test_every_district_still_gets_one_of_the_two_tricks():
    kinds = {D.setpiece_at(n * C) for n in range(13)}
    assert kinds == {"ambush", "split"}



def test_the_district_sign_never_hides_the_runner(monkeypatch, tmp_path):
    """The card is a neon sign high over the street; on a ledge the runner can be up there with it,
    and then the sign shows only faintly, so the runner is never hidden behind it."""
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = game.Game()
    g.start_game()
    g._enter_district(1)
    g._banner_now = 'district'
    g.game_time = g._district_card[2] + 1.0                # lit and steady
    drawn = []
    monkeypatch.setattr(game.neon_sign, "draw", lambda surface, name, px, colour, emblem, age, alpha, x, top, *a:
                        drawn.append((emblem, alpha)) or game.neon_sign.rect(name, px, colour, emblem, x, top, *a[:1]))
    g._draw_district_card()
    assert drawn[-1] == ("district_stacks", 255)            # the street below it: the sign in full
    sign = game.neon_sign.rect("THE STACKS", 84, D.DISTRICTS[1].accent, "district_stacks", game.WIDTH // 2, 0)
    g.player.y = int(game.HEIGHT * 0.22) + 30 + sign.h      # the runner's feet at the sign's foot
    g.player.world_x = g.camera.get_x() + game.WIDTH // 2
    g._draw_district_card()
    assert drawn[-1][1] <= 255 * g.DISTRICT_CARD_GHOST
