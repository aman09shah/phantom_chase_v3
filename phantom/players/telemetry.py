"""Gameplay telemetry.

One row per simulated frame: what the player could see before the frame
(:func:`phantom.players.perception.perceive`), which keys were held during it,
and which actions it produced.  The same recorder serves the scripted
archetypes and people playing the rendered game, so both datasets share one
schema.

Actions are read from what *happened*, not from what was pressed.  A jump key
held in mid-air with no double jump left does nothing, and the chaser can only
respond to things that do something:

* **jump**  -- ``vy`` is lower than the frame before *and* strongly upward.
  Gravity only ever adds to ``vy``; releasing the key scales a rising ``vy``
  towards zero; landing and head bumps set it to zero, which lowers a falling
  ``vy`` but never below zero.  Only a jump or double jump leaves the frame
  both lower and below -5 (the weakest, a buffered double jump, ends at -8.1).
  The rendered game's revive boost after a continue sets ``vy`` to -7.5
  *between* frames, so the next frame starts from that value and sees gravity
  raise it: correctly not a jump.
* **dash**  -- ``dash_timer`` goes from 0 to running.
* **shoot** -- ``shots_fired`` goes up (the blaster holds charges: its recharge may already be running).

The ``shoot`` *sound* would be the obvious label, and it is wrong: the
CyberGun and HeliBomber play it too.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from phantom.headless import game
from phantom.players.archetypes import ALL_ABILITIES
from phantom.players.perception import PERCEPTION_FIELDS, perceive
from phantom.runner import make_sim
from phantom.seeding import set_seed

# Format 1's first key column was sprint held (Right or D).  Holdback replaced sprint
# and means the opposite, so a format-1 recording is refused rather than converted.
FORMAT_VERSION = 2
EVENTS = ("jump", "dash", "shoot")
KEY_FIELDS = ("holdback", "jump", "dash", "shoot")

pg = game.pygame
_KEY_GROUPS = (
    (pg.K_LEFT, pg.K_a),
    (pg.K_SPACE, pg.K_w, pg.K_UP),
    (pg.K_LSHIFT, pg.K_RSHIFT),
    (pg.K_f,),
)

# A jump was inferred from the velocity until it turned out to miss one cancelled
# inside its own frame, and to count a launch pad as a jump; the player counts them.


def keys_vector(keys):
    """Held keys as (holdback, jump, dash, shoot), from real or scripted input."""
    return tuple(int(any(keys[k] for k in group)) for group in _KEY_GROUPS)


def body_state(player):
    return (float(player.vy), int(player.dash_timer), int(player.shots_fired),
            int(player.jump_count))


def detect_events(before, after):
    """(jumped, dashed, shot) for one frame, from body state either side of it.

    The jump is counted by the player rather than read off the velocity.  A guess
    from velocity misses one cancelled inside the same frame it was made -- jumping
    under a ledge and hitting your head puts vy back to zero before anything looks
    -- and reads a launch pad as a jump, which it is not.
    """
    _, dash0, shots0, jumps0 = before
    _, dash1, shots1, jumps1 = after
    return (int(jumps1 > jumps0), int(dash0 == 0 and dash1 > 0),
            int(shots1 > shots0))


class Recorder:
    """Accumulates frames for one session.

    Call :meth:`before_step` with the keys about to be applied, advance the
    simulation, then call :meth:`after_step`.  Perception is taken *before*
    the step, so row ``t`` holds what the player saw when choosing frame
    ``t``'s input and the actions that input produced.
    """

    def __init__(self, session_id, player_id, family="human", **meta):
        self.meta = {
            "format_version": FORMAT_VERSION,
            "session_id": session_id,
            "player_id": player_id,
            "family": family,
            "perception_fields": list(PERCEPTION_FIELDS),
            "events": list(EVENTS),
            "keys": list(KEY_FIELDS),
            **meta,
        }
        self._features, self._keys, self._events = [], [], []
        self._pending = None

    def before_step(self, sim, keys):
        seen = perceive(sim)
        self._pending = ([seen[f] for f in PERCEPTION_FIELDS],
                         keys_vector(keys), body_state(sim.player))

    def after_step(self, sim):
        if self._pending is None:
            raise RuntimeError("after_step() without a matching before_step()")
        features, keys, body = self._pending
        self._features.append(features)
        self._keys.append(keys)
        self._events.append(detect_events(body, body_state(sim.player)))
        self._pending = None

    def __len__(self):
        return len(self._events)

    def arrays(self):
        return (np.asarray(self._features, dtype=np.float32).reshape(-1, len(PERCEPTION_FIELDS)),
                np.asarray(self._keys, dtype=np.uint8).reshape(-1, len(KEY_FIELDS)),
                np.asarray(self._events, dtype=np.uint8).reshape(-1, len(EVENTS)))

    def save(self, path, **extra_meta):
        path = Path(path).with_suffix(".npz")
        path.parent.mkdir(parents=True, exist_ok=True)
        features, keys, events = self.arrays()
        meta = dict(self.meta, frames=len(self), **extra_meta)
        np.savez_compressed(path, features=features, keys=keys, events=events,
                            meta=np.array(json.dumps(meta)))
        return path


def index_row(recorder, rel_path, **extra):
    """One ``index.jsonl`` row for a saved session.

    Scripted collection and human recording write the same row, so every
    loader, split and evaluation reads both kinds of data unchanged.
    """
    _, _, events = recorder.arrays()
    meta = recorder.meta
    return {
        "session_id": meta["session_id"], "player_id": meta["player_id"],
        "family": meta["family"], "seed": meta.get("seed"),
        "path": Path(rel_path).as_posix(), "frames": len(recorder),
        "died": meta.get("died"),
        **{f"{name}s": int(events[:, j].sum()) for j, name in enumerate(EVENTS)},
        **extra,
    }


@dataclass
class Session:
    features: np.ndarray    # (frames, len(PERCEPTION_FIELDS))
    keys: np.ndarray        # (frames, len(KEY_FIELDS))
    events: np.ndarray      # (frames, len(EVENTS))
    meta: dict


def load_session(path):
    """Load one recording, refusing one written with a different schema.

    A recording whose columns mean something else is not a noisier sample, it
    is a meaningless one, and nothing downstream would notice.
    """
    with np.load(path, allow_pickle=False) as data:
        meta = json.loads(str(data["meta"]))
        if meta.get("format_version") != FORMAT_VERSION:
            raise ValueError(f"{path}: telemetry format v{meta.get('format_version')}, "
                             f"this build reads v{FORMAT_VERSION}")
        if list(meta["perception_fields"]) != list(PERCEPTION_FIELDS):
            raise ValueError(f"{path}: recorded with different perception fields; "
                             f"re-record rather than load it")
        return Session(data["features"], data["keys"], data["events"], meta)


def record_episode(player, seed, session_id, player_id, family, max_steps=3600,
                   owned_abilities=None, fps=60):
    """Play one headless episode against the scripted chaser and record it."""
    set_seed(seed)
    sim = make_sim(ALL_ABILITIES if owned_abilities is None else owned_abilities)
    sim.reset()
    recorder = Recorder(session_id, player_id, family, seed=seed, fps=fps,
                        max_steps=max_steps, opponent="scripted")
    dt = 1.0 / fps
    died = False
    for step in range(max_steps):
        keys = player(sim, step)
        recorder.before_step(sim, keys)
        events = sim.step(dt, keys)
        recorder.after_step(sim)
        if events["died"]:
            died = True
            break
    recorder.meta["died"] = died
    return recorder
