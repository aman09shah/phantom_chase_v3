"""What a player can see, as numbers.

Shared by the scripted archetypes and the telemetry recorder.  An archetype
decides on exactly these quantities, and a player model learns from exactly
these quantities — for a human recording, they are what the person had on
screen.  Nothing here reads the keyboard: the chaser can observe where the
player is and what the player is doing, never which keys are held, so a model
meant to feed the chaser must not learn from keys either.
"""

from phantom.headless import game

# How far ahead terrain is scanned.  A little beyond the longest lookahead any
# archetype uses, and well inside the 1280px screen, so a human could see it.
HORIZON = 400.0
PROBE_STEP = 20.0

# Vertical band, relative to the player's feet, in which a platform top counts
# as footing.  Generous below (you can drop onto a lower platform), tight above
# (you cannot walk up a ledge).
FOOTING_ABOVE = 40.0
FOOTING_BELOW = 120.0

ABILITY_CODES = {None: 0, "stealth": 1, "rage": 2, "shield_break": 3, "phase_shift": 4}


def _rects_ahead(things, x0, x1):
    out = []
    for thing in things:
        r = thing.get_rect()
        if r.right >= x0 and r.left <= x1:
            out.append(r)
    return out


def gap_distance(player, platforms, horizon=HORIZON, step=PROBE_STEP):
    """Distance to the first probe ahead with no footing near the player's height.

    Returns ``horizon`` when the ground continues.  Meaningful for a grounded
    player; while airborne the band is relative to the current height, so the
    value reads as "no footing at this altitude", which is still what a jump
    decision would look at.
    """
    x = player.world_x
    rects = [r for r in _rects_ahead(platforms, x, x + horizon)
             if player.y - FOOTING_ABOVE <= r.top <= player.y + FOOTING_BELOW]
    ramps = [p for p in platforms if (p.ramp or p.rail) and p.over(x) and abs(p.top_at(x) - player.y) < FOOTING_ABOVE]
    d = step
    while d <= horizon:
        probe = x + d
        if not any(r.left <= probe <= r.right for r in rects) and not any(p.over(probe) for p in ramps):
            return d
        d += step
    return horizon


def wall_distance(player, platforms, obstacles, horizon=HORIZON):
    """Distance to the nearest thing ahead that would block the player's body.

    Walls, spikes, and platform edges that overlap the body's vertical span — a
    low ledge stops a runner just as a wall does, and spikes have to be jumped.
    """
    front = player.world_x + player.width / 2
    body_top, body_bottom = player.y - player.height, player.y
    best = horizon
    blockers = _rects_ahead([p for p in platforms if not p.thin], front, front + horizon)
    blockers += _rects_ahead([o for o in obstacles if o.active and o.otype in ("barrier", "hazard")],
                             front, front + horizon)
    for r in blockers:
        if r.left < front:
            continue                       # already beside or on top of it
        if r.bottom > body_top + 1 and r.top < body_bottom - 1:
            best = min(best, r.left - front)
    return best


def perceive(sim):
    """One frame of what the player can see, as a flat dict of floats."""
    p, e = sim.player, sim.enemy
    platforms, obstacles = sim.world.platforms, sim.world.obstacles
    return {
        # the player's own body
        "on_ground": float(p.on_ground),
        "vx": float(p.vx),
        "vy": float(p.vy),
        "jumps_left": float(p.jumps_left),
        "health_frac": p.health / p.max_health,
        "invincible": float(p.invincible > 0),
        "shielded": float(p.shield_timer > 0),
        "dashing": float(p.dash_timer > 0),
        "dash_cooldown": float(p.dash_cooldown),
        "dash_ready": float(p.can_dash and p.dash_cooldown <= 0 and p.dash_timer <= 0),
        "shoot_cooldown": float(p.fireball_cooldown),
        "shoot_ready": float(p.shot_ready),
        # terrain ahead
        "gap_distance": gap_distance(p, platforms),
        "wall_distance": wall_distance(p, platforms, obstacles),
        # the chaser, relative to the player (gap > 0: behind)
        "chaser_gap": float(p.world_x - e.world_x),
        "chaser_dy": float(e.y - p.y),
        "chaser_vx": float(e.vx),
        "chaser_stunned": float(e.stunned > 0),
        "chaser_ability": float(ABILITY_CODES.get(e.current_ability, 0)),
        # how hard the world has become
        "difficulty": float(sim.difficulty),
    }


# The order a recorded frame's columns are stored in.  Written out rather than
# derived from a live frame: deriving it meant building a simulation at import
# time, which reseeded the global RNG as a side effect of importing this module.
# tests/test_players.py checks this tuple against perceive() instead.
PERCEPTION_FIELDS = (
    "on_ground", "vx", "vy", "jumps_left", "health_frac", "invincible", "shielded",
    "dashing", "dash_cooldown", "dash_ready", "shoot_cooldown", "shoot_ready",
    "gap_distance", "wall_distance",
    "chaser_gap", "chaser_dy", "chaser_vx", "chaser_stunned", "chaser_ability",
    "difficulty",
)
