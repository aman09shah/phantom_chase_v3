"""Versus: a round with people on both sides (phantom_chase/versus.py)."""

import pygame
import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS, Keys
from phantom.runner import make_sim
from phantom_chase import versus
from phantom_chase.tuning import (VERSUS_LEAD_AT, VERSUS_PHANTOM_EDGE_PX, VERSUS_PIPS, VERSUS_PIPS_TEAMS, VERSUS_ROUND_S,
                                  VERSUS_SNARE_FRAMES, VERSUS_SNARE_PACE)

Seat = game.Seat
MAXED = {'shoot': 3, 'dash': 3, 'double_jump': 3, 'trap': 3, 'super': 1}
FIRE = Keys({pygame.K_f})
PHASE = Keys({pygame.K_r})


def _round(*roles, seed=5, round_s=VERSUS_ROUND_S):
    sim = make_sim()
    sim.rules = versus.VersusRules(round_s)
    return sim.reset(seed=seed, seats=[Seat(role, dict(MAXED) if role == Seat.RUNNER else None)
                                       for role in roles])


def _steps(sim, n, keys=None):
    for _ in range(n):
        sim.step(1 / 60, keys or [NO_KEYS] * len(sim.seats))


def test_on_your_own_there_are_no_rules():
    assert make_sim().reset(seed=1).rules is None


def test_the_camera_holds_the_runner_furthest_on_where_the_pack_fits_behind_them():
    sim = _round(Seat.RUNNER, Seat.RUNNER, Seat.PHANTOM)
    _steps(sim, 8 * 60)
    lead = max(s.player.world_x for s in sim.runners)
    assert abs((lead - sim.camera.x) - VERSUS_LEAD_AT) < 80      # it eases after them: a little behind


def test_a_runner_left_behind_the_screen_is_out_and_the_phantom_never_is():
    sim = _round(Seat.RUNNER, Seat.RUNNER, Seat.PHANTOM)
    _steps(sim, 3 * 60)
    a, b = sim.runners
    b.player.world_x = sim.camera.x - 200          # off the left edge
    sim.enemy.world_x = sim.camera.x - 500
    _steps(sim, 1)
    assert b.out == versus.EDGE and a.out is None
    assert b not in sim.runners
    assert sim.enemy.world_x >= sim.camera.x + VERSUS_PHANTOM_EDGE_PX - 1
    assert ('out', 1, versus.EDGE) in sim.rules.events


@pytest.mark.parametrize('runners, phantoms, most', [(n, 1, VERSUS_PIPS[n]) for n in (1, 2, 3, 4)] + [(2, 2, VERSUS_PIPS_TEAMS)])
def test_every_runner_has_the_same_pips_and_as_many_as_their_number_says(runners, phantoms, most):
    """Whatever armour their kit has: the more there are for it to be after, the fewer each."""
    sim = make_sim()
    sim.rules = versus.VersusRules()
    sim.reset(seed=5, seats=[Seat(Seat.PHANTOM) for _ in range(phantoms)]
              + [Seat(Seat.RUNNER, {**MAXED, 'armor_level': k}) for k in range(runners)])
    sim.rules.open(sim)
    assert [(s.player.health, s.player.max_health) for s in sim.runners] == [(most, most)] * runners
    assert versus.pips(runners, phantoms) == most


def test_a_catch_costs_a_runner_a_pip_as_in_a_hunt_and_the_last_puts_them_out():
    sim = _round(Seat.RUNNER, Seat.RUNNER, Seat.PHANTOM)
    _steps(sim, 2 * 60)
    (a, b), e = sim.runners, sim.enemy
    for left in (1, 0):
        a.player.health, a.player.invincible = left + 1, 0
        e.stunned = e.attack_cooldown = 0
        e.world_x, e.y = a.player.world_x, a.player.y
        _steps(sim, 1)
        assert a.player.health == left and ('hit', 0) in sim.rules.events
        assert a.out == (None if left else versus.CAUGHT) and b.out is None


def test_a_runner_s_shot_snares_another_runner_it_meets():
    sim = _round(Seat.RUNNER, Seat.RUNNER, Seat.PHANTOM)
    _steps(sim, 60)
    a, b = sim.runners
    b.player.world_x = a.player.world_x - 120     # behind: a runner shoots back, at the Phantom
    b.player.y = a.player.y
    sim.enemy.world_x = b.player.world_x - 300
    for frame in range(30):
        sim.step(1 / 60, [FIRE if frame == 0 else NO_KEYS, NO_KEYS, NO_KEYS])
        if b.snared:
            break
    assert b.snared > 0 and a.snared == 0
    assert ('snare', 1) in sim.rules.events
    _steps(sim, 1)
    assert b.player.pace == VERSUS_SNARE_PACE
    _steps(sim, VERSUS_SNARE_FRAMES)
    assert b.player.pace == 1.0


def test_dashing_through_another_runner_snares_them():
    sim = _round(Seat.RUNNER, Seat.RUNNER, Seat.PHANTOM)
    _steps(sim, 60)
    a, b = sim.runners
    b.player.world_x, b.player.y = a.player.world_x + 10, a.player.y
    a.player.dash_timer = 10
    sim.rules._runners_meet(sim, sim.runners)
    assert b.snared == VERSUS_SNARE_FRAMES and a.snared == 0


def test_the_round_is_the_phantom_s_once_every_runner_is_out():
    sim = _round(Seat.RUNNER, Seat.RUNNER, Seat.PHANTOM)
    _steps(sim, 60)
    for seat in sim.runners:
        seat.player.world_x = sim.camera.x - 300
    _steps(sim, 1)
    assert sim.rules.over == 'phantom'
    sim.step(1 / 60, [NO_KEYS] * 3)                        # nothing left to step: no harm in asking


def test_the_round_is_the_runners_when_the_clock_runs_out():
    sim = _round(Seat.RUNNER, Seat.PHANTOM, round_s=2.0)
    _steps(sim, 2 * 60)
    assert sim.rules.over == 'runners'


def test_a_round_is_the_same_round_every_time():
    def play(sim):
        seen = []
        for frame in range(30 * 60):
            sim.step(1 / 60, [Keys({pygame.K_SPACE}) if frame % 50 == 0 else NO_KEYS,
                              FIRE if frame % 33 == 0 else NO_KEYS,
                              Keys({pygame.K_LSHIFT}) if frame % 120 < 60 else PHASE if frame % 700 == 0 else NO_KEYS])
            seen.append((round(sim.camera.x, 4), round(sim.enemy.world_x, 4), tuple(sim.rules.events),
                         tuple((s.out, s.snared) for s in sim.seats)))
        return seen
    assert play(_round(Seat.RUNNER, Seat.RUNNER, Seat.PHANTOM)) == play(_round(Seat.RUNNER, Seat.RUNNER, Seat.PHANTOM))


# ---- the match ---------------------------------------------------------------------------------

def test_everyone_is_the_phantom_once():
    match = versus.Match(3)
    hunters = []
    while not match.done():
        hunters.append(match.phantom())
        seats = [Seat(Seat.PHANTOM if i == match.phantom() else Seat.RUNNER) for i in range(3)]
        match.score_round(None, seats)
    assert hunters == [0, 1, 2]


def test_a_catch_is_the_phantom_s_point_and_lasting_is_the_runner_s():
    match = versus.Match(3)
    seats = [Seat(Seat.PHANTOM), Seat(), Seat()]
    seats[1].out, seats[1].out_at = versus.CAUGHT, 600
    match.score_round(None, seats)
    assert match.points == [1, 0, 1]


def test_level_on_points_the_faster_catcher_is_ahead():
    match = versus.Match(2)
    first = [Seat(Seat.PHANTOM), Seat()]
    first[1].out, first[1].out_at = versus.CAUGHT, 900
    match.score_round(None, first)
    second = [Seat(), Seat(Seat.PHANTOM)]
    second[0].out, second[0].out_at = versus.EDGE, 300
    match.score_round(None, second)
    assert match.points == [1, 1] and match.standings() == [1, 0]


# ---- 2v2 -----------------------------------------------------------------------------------------

def test_in_2v2_the_two_phantoms_are_a_team_and_the_teams_swap_once():
    match = versus.Match(4, phantoms=2)
    hunts = []
    while not match.done():
        hunts.append(match.phantom_seats())
        seats = [Seat(Seat.PHANTOM if i in match.phantom_seats() else Seat.RUNNER) for i in range(4)]
        match.score_round(None, seats)
    assert hunts == [(0, 1), (2, 3)]
    assert match.teams() == ((0, 1), (2, 3))


def test_in_2v2_a_catch_is_a_point_for_the_phantoms_team():
    match = versus.Match(4, phantoms=2)
    seats = [Seat(Seat.PHANTOM), Seat(Seat.PHANTOM), Seat(), Seat()]
    seats[2].out, seats[2].out_at = versus.CAUGHT, 300
    match.score_round(None, seats)
    assert match.team_points() == (1, 1)                 # the catch, and the runner who lasted


def test_both_phantoms_hold_the_left_edge():
    sim = make_sim()
    sim.rules = versus.VersusRules()
    sim.reset(seed=8, seats=[Seat(Seat.RUNNER, dict(MAXED)), Seat(Seat.RUNNER, dict(MAXED)),
                             Seat(Seat.PHANTOM), Seat(Seat.PHANTOM)])
    _steps(sim, 120)
    sim.rival.world_x = sim.camera.x - 900
    _steps(sim, 1)
    assert sim.rival.world_x >= sim.camera.x + VERSUS_PHANTOM_EDGE_PX - 1


def test_runners_as_teammates_cannot_snare_each_other():
    sim = make_sim()
    sim.rules = versus.VersusRules(teammates=True)
    sim.reset(seed=5, seats=[Seat(Seat.RUNNER, dict(MAXED)), Seat(Seat.RUNNER, dict(MAXED)), Seat(Seat.PHANTOM)])
    _steps(sim, 60)
    a, b = sim.runners
    b.player.world_x, b.player.y = a.player.world_x + 10, a.player.y
    a.player.dash_timer = 10
    sim.rules._runners_meet(sim, sim.runners)
    assert b.snared == 0


def test_a_runner_who_is_out_is_left_where_they_went_out(monkeypatch):
    """Aman, 15 November: "strange loud persistent noise in versus, not always".  A runner caught
    over a pit fell for good, and each frame of the fall cost a pip and played the hit -- the
    damage sound every frame for up to 13 s, health down to -1592.  Out is out: not moved again."""
    sim = _round(Seat.RUNNER, Seat.RUNNER, Seat.PHANTOM)
    played = []
    monkeypatch.setattr(sim.sound, "play", lambda name, *a, **k: played.append(name))
    out = sim.seats[0]
    out.out = 'caught'
    p = out.player
    p.y, p.vy = float(game.HEIGHT + game.PIT_FALL_PX + 50), 10.0
    health, at = p.health, (p.world_x, p.y)
    _steps(sim, 120)
    assert p.health == health and (p.world_x, p.y) == at
    assert 'damage' not in played
