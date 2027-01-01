"""Spike beds that sink into the street and spring up again on a beat, and spring on the Phantom.

Scored 5/10: "the top run-ender for bots, and nothing to learn but 'jump'".  A run's spike beds
now keep a beat of their own: up SPIKE_UP_FRAMES, sinking over SPIKE_MOVE_FRAMES, down
SPIKE_DOWN_FRAMES -- the last SPIKE_WARN_FRAMES of it with the tips creeping up, the tell -- and
springing up again over SPIKE_MOVE_FRAMES.  Down, they are harmless: a runner can jump them, dash
through them, or read the beat and run over them while they are down, holding back to arrive in
the gap.  The Phantom runs over them as it always did, but a bed that springs up under it, or one
it is thrown down onto while it is up, staggers it (SPIKE_STAGGER): run over one late in its gap
with the Phantom on your heels, and it springs on the Phantom.

A bed built by hand -- the tutorial's, a test's -- has no beat: always up, and the Phantom ignores
it, as before.  The beat is drawn from a stream of its own, so it moves nothing in a level.
"""

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import districts

pg = game.pygame
NONE = Keys()
UP, DOWN, MOVE, WARN = game.SPIKE_UP_FRAMES, game.SPIKE_DOWN_FRAMES, game.SPIKE_MOVE_FRAMES, game.SPIKE_WARN_FRAMES
CYCLE = game.SPIKE_CYCLE_FRAMES


def _bed(x=400, beat=0):
    o = game.Obstacle(x, game.GROUND_Y, 'hazard')
    o.beat = beat
    return o


def _rises(o, frames):
    return [f for f in frames if o.live(f) and not o.live(f - 1)]


def _beat_where(o, frames, live):
    """A beat that has *o* live (or not) on every one of *frames*."""
    for b in range(CYCLE):
        o.beat = b
        if all(o.live(f) == live for f in frames):
            return b
    raise AssertionError("no beat fits")


def _beat_rising_at(o, frame):
    """A beat that has *o* spring up (live for the first time) on *frame*."""
    for b in range(CYCLE):
        o.beat = b
        if o.live(frame) and not o.live(frame - 1):
            return b
    raise AssertionError("no beat fits")


# ---- the beat ----------------------------------------------------------------------------------

def test_a_bed_built_by_hand_is_always_up():
    o = game.Obstacle(400, game.GROUND_Y, 'hazard')
    assert o.beat is None
    assert all(o.live(f) for f in range(2 * CYCLE))
    assert not any(o.warning(f) for f in range(2 * CYCLE))


def test_a_bed_with_a_beat_is_up_then_down_then_up_again():
    o = _bed()
    live = [o.live(f) for f in range(1, CYCLE + 1)]
    assert UP <= sum(live) <= UP + 2 * MOVE
    assert DOWN <= live.count(False) <= DOWN + 2 * MOVE
    assert len(_rises(o, range(1, CYCLE + 1))) == 1                     # one spring a beat
    assert all(o.live(f) == o.live(f + CYCLE) for f in range(CYCLE))    # and the same beat again


def test_it_tells_before_it_springs():
    o = _bed()
    rise = _rises(o, range(CYCLE + 1, 2 * CYCLE + 1))[0]
    told = [f for f in range(rise - CYCLE + 1, rise) if o.warning(f)]
    assert len(told) == WARN
    assert not any(o.live(f) for f in told)                             # the tell is harmless
    assert rise - told[-1] <= MOVE                                      # and runs up to the spring


def test_it_rises_and_sinks_rather_than_blinking():
    o = _bed()
    ext = [o.extension(f) for f in range(CYCLE)]
    assert min(ext) == 0.0 and max(ext) == 1.0
    assert sum(1 for e in ext if 0.0 < e < 1.0) >= 2 * (MOVE - 1)       # seen on its way up and down


def test_beds_in_a_run_keep_beats_of_their_own():
    w = _built(3, 3 * districts.DISTRICT_CHUNKS)
    beds = [o for o in w.obstacles if o.otype == 'hazard']
    assert len(beds) >= 4
    assert all(o.beat is not None for o in beds)
    assert len({o.beat for o in beds}) >= 3                             # not all in step
    again = _built(3, 3 * districts.DISTRICT_CHUNKS)
    assert [o.beat for o in again.obstacles if o.otype == 'hazard'] == [o.beat for o in beds]


def test_the_beat_moves_nothing_in_a_level(monkeypatch):
    def layout(w):
        return ([(o.x, o.y, o.otype, o.width) for o in w.obstacles], [(p.x, p.y, p.width) for p in w.platforms],
                [(c.x, c.y) for c in w.coins], list(w.gaps))
    with_beats = layout(_built(5))
    monkeypatch.setattr(game, "spike_beat", lambda x: None)
    assert layout(_built(5)) == with_beats


def _built(seed, chunks=2 * districts.DISTRICT_CHUNKS):
    set_seed(seed)
    w = game.InfiniteWorldGenerator()
    w.allowed_obstacle_types = ['barrier', 'hazard']
    for c in range(chunks):
        w.generate_chunk(c)
    return w


# ---- the runner ----------------------------------------------------------------------------------

@pytest.fixture
def sim():
    return _street()


def _street():
    set_seed(5)
    s = make_sim(dict(game.STARTER_LOADOUT)).reset()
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
    s.enemy.world_x = s.player.world_x - 600
    s.enemy.stunned = 10 ** 6                       # out of it, for the runner's tests
    return s


def _ahead(sim, live):
    p = sim.player
    bed = _bed(int(p.world_x + 40))
    _beat_where(bed, range(sim.frame + 1, sim.frame + 31), live)
    sim.world.obstacles.append(bed)
    return bed


def _run_over(sim, bed):
    p, health = sim.player, sim.player.health
    grounded = True
    for _ in range(30):
        sim.step(1 / 60, NONE)
        grounded = grounded and p.on_ground
    assert p.world_x - p.width / 2 > bed.get_rect().right, "the runner never got past the bed"
    return health - p.health, grounded


def test_a_bed_that_is_up_costs_a_pip_and_a_bounce(sim):
    lost, grounded = _run_over(sim, _ahead(sim, live=True))
    assert lost == game.SPIKE_DAMAGE and not grounded
    assert sim.player.last_hurt_by == 'spikes'


def test_a_bed_that_is_down_is_run_over_unharmed(sim):
    lost, grounded = _run_over(sim, _ahead(sim, live=False))
    assert lost == 0 and grounded


def _approach(hold, beat=None):
    """From a bed seen 300 px ahead, at full speed or held back: (the frames the runner is over
    it, pips lost).  With no *beat*, no bed: only where it would be."""
    s = _street()
    p = s.player
    x = int(p.world_x + 300)
    over_it = _bed(x).get_rect().inflate(-10, -8)          # what of it hurts (SimCore._pickups)
    if beat is not None:
        s.world.obstacles.append(_bed(x, beat))
    over, health = [], p.health
    for _ in range(240):
        s.step(1 / 60, Keys({pg.K_LEFT} if hold else set()))
        if p.get_rect().colliderect(over_it):
            over.append(s.frame)
        if p.world_x - p.width > over_it.right + 20:
            break
    return over, health - p.health


def test_holding_back_waits_out_a_bed_that_is_up():
    """A bed seen up ahead that full speed would meet still up: held back from there, the runner
    gets to it in its gap."""
    full, _ = _approach(False)
    held, _ = _approach(True)
    assert full and held and held[0] > full[-1]
    probe = _bed()
    beat = next((b for b in range(CYCLE) if (setattr(probe, 'beat', b) or True)
                 and all(probe.live(f) for f in full) and not any(probe.live(f) for f in held)), None)
    assert beat is not None, f"holding back from 300 px buys {held[0] - full[0]} frames: not enough for its gap"
    assert _approach(False, beat)[1] == game.SPIKE_DAMAGE
    assert _approach(True, beat)[1] == 0


# ---- the Phantom ---------------------------------------------------------------------------------

def _phantom_on(sim, bed, y=None):
    p, e = sim.player, sim.enemy
    p.world_x = float(bed.x + 220)
    sim.camera.x = p.world_x - game.SPAWN_X
    p.invincible = 10 ** 6
    e.world_x, e.y, e.vy, e.vx = float(bed.x), float(game.GROUND_Y if y is None else y), 0.0, 0.0
    e.stunned, e.knockback, e.active = 0, 0.0, True
    sim.world.obstacles.append(bed)
    return e


def test_a_bed_springing_up_under_the_phantom_staggers_it(sim):
    bed = _bed(int(sim.player.world_x + 400))
    _beat_rising_at(bed, sim.frame + 1)
    e = _phantom_on(sim, bed)
    stuns = e.stun_count
    events = sim.step(1 / 60, NONE)
    assert e.stunned >= game.SPIKE_STAGGER - 1, "it sprang up under the Phantom and nothing came of it"
    assert e.stun_count == stuns + 1 and sim.spike_staggers == 1
    assert events['crossfire'] == 'spikes'


def test_a_phantom_running_over_a_bed_that_is_up_is_not_staggered(sim):
    bed = _bed(int(sim.player.world_x + 400))
    _beat_where(bed, range(sim.frame - 5, sim.frame + 12), True)
    e = _phantom_on(sim, bed)
    for _ in range(10):
        sim.step(1 / 60, NONE)
    assert e.stunned == 0 and sim.spike_staggers == 0


def test_a_phantom_in_the_air_over_a_springing_bed_is_not_staggered(sim):
    bed = _bed(int(sim.player.world_x + 400))
    _beat_rising_at(bed, sim.frame + 1)
    e = _phantom_on(sim, bed, y=game.GROUND_Y - 150)
    sim.step(1 / 60, NONE)
    assert e.stunned == 0 and sim.spike_staggers == 0


def test_a_phantom_thrown_back_onto_a_bed_that_is_up_is_staggered(sim):
    bed = _bed(int(sim.player.world_x + 400))
    _beat_where(bed, range(sim.frame - 5, sim.frame + 40), True)
    e = _phantom_on(sim, bed)
    e.world_x = float(bed.x + 40)                  # just past it, and thrown back 40 px
    e.knockback, e.stunned = 40.0, game.TRAP_BLAST_STUN
    for _ in range(20):
        sim.step(1 / 60, NONE)
    assert sim.spike_staggers == 1
    assert e.stunned > game.TRAP_BLAST_STUN, "thrown onto spikes that were up, and it got up as if they were not"


def test_one_bed_staggers_a_phantom_once(sim):
    bed = _bed(int(sim.player.world_x + 400))
    _beat_rising_at(bed, sim.frame + 1)
    e = _phantom_on(sim, bed)
    for _ in range(2 * CYCLE):
        e.world_x, e.y = float(bed.x), float(game.GROUND_Y)        # held on it through two beats
        sim.player.world_x = float(bed.x + 220)
        sim.step(1 / 60, NONE)
    assert sim.spike_staggers == 1


def test_a_bed_built_by_hand_never_staggers_the_phantom(sim):
    bed = game.Obstacle(int(sim.player.world_x + 400), game.GROUND_Y, 'hazard')
    e = _phantom_on(sim, bed)
    e.stunned = 30
    for _ in range(5):
        sim.step(1 / 60, NONE)
    assert sim.spike_staggers == 0 and e.stunned < 30


def test_the_shell_says_spiked_over_the_phantom(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = game.Game()
    g.start_game()
    g.state = game.STATE_PLAYING
    events = g.sim._events()
    events['crossfire'] = 'spikes'
    g._crossfire_news(events)
    said = []
    monkeypatch.setattr(game.impact, "draw", lambda surface, text, *a, **k: said.append(text))   # stamped in (impact.py)
    g.world_ready = True
    g._draw_crossfire()
    assert said == ["SPIKED!"]


# ---- how it looks ----------------------------------------------------------------------------------

def _drawn(o, frame):
    surface = game.gfx.surface((game.WIDTH, game.HEIGHT))
    surface.fill((0, 0, 0))
    o.phase = 0.0
    o.now = frame
    o.draw(surface, 0, frame / 60)
    r = o.get_rect()
    base = r.bottom - game.Obstacle.SPIKE_BASE_H
    return sum(1 for x in range(r.x, r.right) for y in range(r.y - 2, base - 2)
               if max(surface.get_at((x, y))[:3]) > 150), surface


def test_an_up_bed_looks_as_spikes_always_have():
    o = _bed()
    frame = next(f for f in range(CYCLE) if o.extension(f) == 1.0)
    _, up = _drawn(o, frame)
    _, plain = _drawn(game.Obstacle(400, game.GROUND_Y, 'hazard'), frame)
    assert game.pygame.image.tobytes(up, 'RGB') == game.pygame.image.tobytes(plain, 'RGB')


def test_its_tips_creep_up_before_it_springs():
    o = _bed()
    rise = _rises(o, range(CYCLE + 1, 2 * CYCLE + 1))[0]
    told = [f for f in range(rise - CYCLE + 1, rise) if o.warning(f)]
    sunk = next(f for f in range(rise - CYCLE + 1, rise) if o.extension(f) == 0.0 and not o.warning(f))
    frames = (('sunk', sunk), ('early', told[0]), ('late', told[-1]), ('up', rise + MOVE))
    shown = {name: _drawn(o, f)[0] for name, f in frames}
    assert shown['sunk'] < shown['late'] < shown['up'], shown
    assert shown['early'] < shown['late'], shown
    # and it is the tips themselves that come up: above the nubs and any spark off them
    r = o.get_rect()
    base = r.bottom - game.Obstacle.SPIKE_BASE_H
    above = base - (base - r.y) * game.Obstacle.SPIKE_NUB - 9

    def high(surface):
        return sum(1 for x in range(r.x, r.right) for y in range(r.y - 2, int(above))
                   if max(surface.get_at((x, y))[:3]) > 150)
    tall = {name: high(_drawn(o, f)[1]) for name, f in frames}
    assert tall['sunk'] == 0 and tall['late'] > 0, tall


# ---- what the guide says -----------------------------------------------------------------------------

def test_the_guide_describes_the_beat_with_the_game_s_numbers(tmp_path, monkeypatch):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    text = "\n".join(line for _, _, lines in game.Game()._get_guide_sections() for line in lines)
    assert "the Phantom ignores them" not in text
    for said in (f"up {UP / 60:g} s", f"down {DOWN / 60:g} s", f"staggered {game.SPIKE_STAGGER / 60:g} s"):
        assert said in text, said
    monkeypatch.setattr(game, "SPIKE_STAGGER", 150)
    text = "\n".join(line for _, _, lines in game.Game()._get_guide_sections() for line in lines)
    assert "staggered 2.5 s" in text
