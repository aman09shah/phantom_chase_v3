"""Roadmap 7.5: the demo shows the episode that was evaluated, not a lookalike."""

from phantom import demo


def test_the_level_is_chosen_by_rule_not_by_eye():
    rows = []
    for level, (learned, scripted) in enumerate([(20, 60), (29, 58), (45, 50), (36, 60), (31, 52)]):
        rows.append({"condition": "dqn_history", "agent_seed": 0, "seed": level, "sim_seconds": learned})
        rows.append({"condition": "scripted", "agent_seed": None, "seed": level, "sim_seconds": scripted})
    assert demo.typical_level(rows) == 1


def test_the_learned_panel_replays_its_logged_row():
    _, panels, _ = demo.build()
    learned = panels[0]
    learned.reset()
    while not learned.done:
        learned.step()
    learned.check("replayed in a test")          # SystemExit on any difference


def test_drawing_does_not_change_the_episode():
    game, panels, captions = demo.build()
    shown = sum(1 for _ in demo.frames(game, panels, captions))
    assert shown > 0 and any(p.done for p in panels)   # frames() re-checks the finished panel
