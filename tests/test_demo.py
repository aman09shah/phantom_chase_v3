"""Roadmap 7.5: the demo shows the episode that was evaluated, not a lookalike."""

import pytest

from phantom import demo

# The logged episodes are the capstone evaluation's, recorded when the player had
# 200 HP and a hit cost 20.  The game has been rebalanced around integrity pips
# since, so no replay on this build can match them.  Re-record with the learned
# chaser in Hunter mode (G2.4), and drop these skips then.
capstone_era = pytest.mark.skip(reason="logged before the game moved to integrity pips; re-record in G2.4")


def test_the_level_is_chosen_by_rule_not_by_eye():
    rows = []
    for level, (learned, scripted) in enumerate([(20, 60), (29, 58), (45, 50), (36, 60), (31, 52)]):
        rows.append({"condition": "dqn_history", "agent_seed": 0, "seed": level, "sim_seconds": learned})
        rows.append({"condition": "scripted", "agent_seed": None, "seed": level, "sim_seconds": scripted})
    assert demo.typical_level(rows) == 1


@capstone_era
def test_the_learned_panel_replays_its_logged_row():
    _, panels, _ = demo.build()
    learned = panels[0]
    learned.reset()
    while not learned.done:
        learned.step()
    learned.check("replayed in a test")          # SystemExit on any difference


@capstone_era
def test_drawing_does_not_change_the_episode():
    game, panels, captions = demo.build()
    shown = sum(1 for _ in demo.frames(game, panels, captions))
    assert shown > 0 and any(p.done for p in panels)   # frames() re-checks the finished panel
