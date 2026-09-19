"""Roadmap 7.5: the demo shows the episode that was evaluated, not a lookalike.

The demo replays the capstone evaluation's logged episodes, recorded when the
player had 200 HP and a hit cost 20.  Those replays belong to the v1.0-capstone
tag, where they pass; this branch plays by integrity pips, so it checks the
learned chaser against episodes recorded on its own rules instead
(tests/test_hunter.py, the Hunter replays).
"""

from phantom import demo


def test_the_level_is_chosen_by_rule_not_by_eye():
    rows = []
    for level, (learned, scripted) in enumerate([(20, 60), (29, 58), (45, 50), (36, 60), (31, 52)]):
        rows.append({"condition": "dqn_history", "agent_seed": 0, "seed": level, "sim_seconds": learned})
        rows.append({"condition": "scripted", "agent_seed": None, "seed": level, "sim_seconds": scripted})
    assert demo.typical_level(rows) == 1

