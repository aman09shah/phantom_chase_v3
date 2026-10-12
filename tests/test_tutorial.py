"""The tutorial: a safe, hand-built course that teaches every move, hazard and threat once.

docs/specs/2026-10-12-tutorial-design.md is what it is for; this file holds it to that.
"""

from phantom_chase import tutorial as tut


# ---- the course, as data ----------------------------------------------------------

def test_the_course_is_the_ten_sections_in_unlock_order():
    assert [s.key for s in tut.COURSE] == ['jump', 'sprint', 'double_jump', 'dash', 'aero_dash',
                                          'lift', 'combo', 'powerups', 'threats', 'phantom']


def test_every_section_says_what_to_do_and_needs_only_known_things():
    for s in tut.COURSE:
        assert s.prompts and s.prompts[0][0] == 0, s.key
        assert all(kind in tut.NEED_KINDS and n > 0 for kind, n in s.needs), s.key
        assert all(p[0] in tut.PIECE_KINDS for p in s.pieces), s.key
        # a clear start to read the prompt on, and nothing past the gate
        assert all(tut.RUNWAY <= p[1] < s.length for p in s.pieces), s.key
        assert s.threats <= {'gun', 'heli', 'phantom'}, s.key


def test_sections_are_laid_end_to_end():
    for i, s in enumerate(tut.COURSE):
        assert tut.section_index_at(tut.section_start(i)) == i
        assert tut.section_index_at(tut.section_start(i) + s.length - 1) == i
    assert tut.section_index_at(tut.course_end()) == len(tut.COURSE)
    assert tut.section_index_at(-50) == 0               # the drop-in lands a little before x=0


def test_the_loadout_is_every_move_with_aero_dash_and_nothing_else():
    assert tut.LOADOUT == {'shoot': 1, 'dash': 2, 'double_jump': 1}
