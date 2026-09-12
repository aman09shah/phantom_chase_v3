"""Continuous features for function approximation (roadmap 3.1).

The tabular agent buckets everything: 600px away and 601px away are different
states, 599px and 400px are the same one. That is the cost of a lookup table,
and it is the thing a network is supposed to fix — so the comparison in 3.6 is
only meaningful if this encoder carries the *same situation* at full resolution
rather than quietly adding information the table never had. Every field here
comes from the same :class:`ChaseObs` the tabular agent and the scripted
baseline receive.

Scales are the game's own units, not fitted statistics. A running mean would
drift between runs and make a saved checkpoint depend on the episodes that
happened to precede it; dividing by a constant the game defines keeps a policy
file meaningful on its own.
"""

import numpy as np

# (name, extractor, scale) — scale is the divisor that brings the raw game unit
# into roughly [-1, 1]. Order is fixed and stored with every checkpoint: a
# feature vector permuted between training and evaluation is not a worse
# policy, it is a meaningless one.
_CONTINUOUS = (
    # relative position — the gap, in both axes
    ("dx",                 lambda o: o.dx,                        600.0),
    ("dy",                 lambda o: o.dy,                        200.0),
    # relative velocity — who is pulling away from whom
    ("enemy_vx",           lambda o: o.enemy_vx,                   10.0),
    ("enemy_vy",           lambda o: o.enemy_vy,                   15.0),
    ("player_vx",          lambda o: o.player_vx,                  10.0),
    ("player_vy",          lambda o: o.player_vy,                  15.0),
    ("relative_vx",        lambda o: o.player_vx - o.enemy_vx,     10.0),
    ("closure",            lambda o: o.closure,                     1.0),
    ("player_speed",       lambda o: o.player_speed,                3.5),   # BASE_SCROLL_SPEED
    # terrain
    ("barrier_distance",   lambda o: o.barrier_distance,          600.0),
    # own state
    ("ability_cooldown",   lambda o: o.ability_cooldown,          300.0),   # full cooldown
    ("stunned",            lambda o: o.stunned,                    90.0),   # stun duration
    # episode / player state
    ("grace",              lambda o: o.grace,                       1.0),
    ("player_health_frac", lambda o: o.player_health_frac,          1.0),
)

_FLAGS = (
    ("ground_ahead",       lambda o: o.ground_ahead),
    ("ground_ahead_near",  lambda o: o.ground_ahead_near),
    ("ground_ahead_far",   lambda o: o.ground_ahead_far),
    ("barrier_ahead",      lambda o: o.barrier_ahead),
    ("on_ground",          lambda o: o.on_ground),
    ("ability_ready",      lambda o: o.ability_ready),
    ("ability_active",     lambda o: o.ability_active),
    ("player_shielded",    lambda o: o.player_shielded),
    ("player_invincible",  lambda o: o.player_invincible),
    ("player_dashing",     lambda o: o.player_dashing),
)

FEATURE_NAMES = tuple(name for name, *_ in _CONTINUOUS) + tuple(name for name, _ in _FLAGS)
FEATURE_DIM = len(FEATURE_NAMES)

# Scaled values are clipped to this range. Without it a chaser that falls
# thousands of pixels behind hands the network an input two orders of magnitude
# larger than anything it trained on, and one such state can wreck the weights.
CLIP = 3.0


def encode(obs, out=None):
    """Turn a :class:`ChaseObs` into a fixed-length float32 vector.

    Pass ``out`` to fill an existing array — this runs once per decision for
    every episode of every seed, so the allocation is worth avoiding.
    """
    vector = np.empty(FEATURE_DIM, dtype=np.float32) if out is None else out
    i = 0
    for _, get, scale in _CONTINUOUS:
        value = get(obs) / scale
        vector[i] = CLIP if value > CLIP else (-CLIP if value < -CLIP else value)
        i += 1
    for _, get in _FLAGS:
        vector[i] = 1.0 if get(obs) else 0.0
        i += 1
    return vector


def describe(obs):
    """Name-to-value mapping for one observation. For debugging and write-ups."""
    return dict(zip(FEATURE_NAMES, encode(obs).tolist()))
