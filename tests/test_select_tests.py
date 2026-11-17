"""tools/select_tests.py: which tests a change can reach (docs/workflow.md).

Every commit is tested by what this chooses, so what it chooses is pinned here: a test
that ran a changed function, a test of a function that uses a changed number, a test that
reads the repository's files.  And what it must not choose: everything, for a comment.
"""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("select_tests", ROOT / "tools" / "select_tests.py")
st = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(st)

GAME = '''
from tuning import DASH_FRAMES, TRAP_FRAMES
import art

class Player:
    def dash(self):
        return DASH_FRAMES

    def trap(self):
        return TRAP_FRAMES

def draw_coin():
    return art.coin()
'''
TUNING = '''
DASH_S = 5
DASH_FRAMES = DASH_S * 60
TRAP_FRAMES = 1500
'''
MAP = {
    "game.py::Player.dash": {"tests/test_dash.py::test_it_dashes"},
    "game.py::Player.trap": {"tests/test_trap.py::test_it_throws"},
    "game.py::draw_coin": {"tests/test_coin.py::test_it_is_gold"},
}
TESTS = {
    "tests/test_dash.py": "def test_it_dashes(): pass\n",
    "tests/test_trap.py": "def test_it_throws(): pass\n",
    "tests/test_coin.py": "def test_it_is_gold(): pass\n",
    "tests/test_shop.py": "import tuning\ndef test_the_price(): assert tuning.TRAP_FRAMES\n",
    "tests/test_readme.py": ("from pathlib import Path\nROOT = Path(__file__).parent\n"
                            "def _readme(): return (ROOT / 'README.md').read_text()\n"
                            "def test_the_readme_is_right(): assert _readme()\n"
                            "def test_something_else(): pass\n"),
}
READER = "tests/test_readme.py::test_the_readme_is_right"


def _select(changes):
    """What is chosen when each path in *changes* goes from its text above to the one given."""
    old = {"game.py": GAME, "tuning.py": TUNING}
    new = dict(old, **changes)
    chosen, everything = st.select(sorted(changes), old.get, new.get, ["game.py", "tuning.py"], TESTS, MAP)
    return set(chosen), everything


def test_a_changed_function_chooses_the_tests_that_ran_it():
    chosen, _ = _select({"game.py": GAME.replace("return DASH_FRAMES", "return DASH_FRAMES + 1")})
    assert chosen == {"tests/test_dash.py::test_it_dashes", READER}


def test_a_changed_number_chooses_the_tests_of_whatever_uses_it_and_the_files_that_name_it():
    chosen, _ = _select({"tuning.py": TUNING.replace("1500", "900")})
    assert chosen == {"tests/test_trap.py::test_it_throws", "tests/test_shop.py", READER}


def test_a_number_worked_out_from_a_changed_one_has_changed_too():
    chosen, _ = _select({"tuning.py": TUNING.replace("DASH_S = 5", "DASH_S = 4")})
    assert "tests/test_dash.py::test_it_dashes" in chosen
    assert "tests/test_trap.py::test_it_throws" not in chosen


def test_a_comment_or_a_blank_line_chooses_no_test_of_the_game():
    chosen, everything = _select({"game.py": GAME.replace("class Player:", "# the runner\n\nclass Player:")})
    assert chosen == {READER} and everything is None


def test_a_name_added_to_an_import_does_not_choose_what_the_other_names_reach():
    chosen, _ = _select({"game.py": GAME.replace("import art", "import art\nimport icons")})
    assert chosen == {READER}


def test_a_test_that_reads_the_repository_s_files_runs_on_every_change_and_its_neighbour_does_not():
    chosen, _ = _select({"game.py": GAME.replace("art.coin()", "art.coin(1)")})
    assert READER in chosen and "tests/test_readme.py::test_something_else" not in chosen
    assert "tests/test_readme.py" not in chosen


def test_an_edited_test_file_is_run_whole():
    old = {"game.py": GAME, "tests/test_dash.py": TESTS["tests/test_dash.py"]}
    new = dict(old, **{"tests/test_dash.py": "def test_it_dashes(): assert True\n"})
    chosen, _ = st.select(["tests/test_dash.py"], old.get, new.get, ["game.py"], TESTS, MAP)
    assert set(chosen) == {"tests/test_dash.py"}


def test_a_change_under_every_test_runs_every_test():
    for path in ("tests/conftest.py", "pytest.ini", "requirements.txt"):
        chosen, everything = st.select([path], {}.get, {path: "x"}.get, [], TESTS, MAP)
        assert everything and path in everything


def test_a_changed_document_chooses_nothing():
    chosen, everything = st.select(["docs/workflow.md", "CLAUDE.md"], {}.get, {}.get, [], TESTS, MAP)
    assert chosen == {} and everything is None


def test_the_tiers_are_what_the_workflow_says():
    """Plain pytest leaves out the slow and release tiers; the Store's tests are release, and
    the two release-file tests that guard game code stay everyday."""
    ini = (ROOT / "pytest.ini").read_text(encoding="utf-8")
    assert '-m "not release and not slow"' in ini
    assert "pytestmark = pytest.mark.release" in (ROOT / "tests" / "test_store_listing.py").read_text(encoding="utf-8")
    policy = (ROOT / "tests" / "test_privacy_policy.py").read_text(encoding="utf-8")
    for everyday in ("test_nothing_but_online_versus_makes_a_network_connection",
                     "test_online_versus_goes_to_no_server_of_ours"):
        assert f"@pytest.mark.release\ndef {everyday}" not in policy and f"def {everyday}" in policy
