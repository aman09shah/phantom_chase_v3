"""Run the tests a change can affect, instead of all of them.

    python tools/select_tests.py              the tests your uncommitted changes can affect
    python tools/select_tests.py --since REF  ... everything changed since a commit
    python tools/select_tests.py --list       say what would run, and why, without running it
    python tools/select_tests.py --batch      every everyday and slow test (before reporting a batch)
    python tools/select_tests.py --release    every test there is (before a Store update)

How it knows.  A --batch run records, for every test, which functions of the game it
actually ran (the map, kept in .testmap/, never committed).  A change is then read as
syntax, not as lines: which functions differ, which constants differ.  The tests chosen are

  * every test that ran a changed function;
  * for a changed constant, every test that ran a function naming it -- followed through
    constants worked out from it (a table built from tuning numbers, a default argument);
  * every test file whose text names a changed constant, or a changed function nobody else
    has the name of (a test that reads the source or patches the function);
  * every test file that was itself changed;
  * every test that reads the repository's own files (the source, the README, the build
    spec): no map can tie those to a function, so they run on every change;
  * for a changed asset or packaging file, the tests and the functions that name it.

Comments, blank lines and moved code change nothing, so they select nothing.  A change to
tests/conftest.py, pytest.ini or requirements.txt selects everything.  How this was
checked against real history is in docs/workflow.md.

The tiers themselves are pytest markers (pytest.ini): plain `pytest` leaves out `slow` and
`release`; --batch adds `slow`; --release adds both.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

try:
    from pytest import hookimpl
except ImportError:                 # the selector itself needs no pytest to read a change
    def hookimpl(**_):
        return lambda function: function

ROOT = Path(__file__).resolve().parents[1]
MAP_DIR = ROOT / ".testmap"
MAP_FILE = MAP_DIR / "map.json"
WORKERS = min(8, int(os.environ.get("TEST_WORKERS", 8)))     # 8 is the laptop's limit; fewer while something else runs on it
EVERYTHING = ("tests/conftest.py", "pytest.ini", "requirements.txt")
# A changed function this few tests ran is likely cached (built once, reused by every test
# after): the tests of whatever calls it by name are run as well.
FEW_TESTS = 16
# A function name more than this many places mention says nothing about who uses it.
COMMON_NAME = 15


# ---------------------------------------------------------------- recording the map

class Recorder:
    """A pytest plugin: which of the repository's functions each test runs.

    sys.monitoring calls us the first time a function starts and is then told not to call
    again for that function until the next test, so a recorded run costs about what a plain
    one does.
    """

    TOOL = 3

    def __init__(self, config):
        self.root = str(ROOT).lower()
        self.keys = {}                # code object -> "path::Qualified.name" or None
        self.current = None
        self.fixtures = {}            # a module- or session-wide fixture -> what building it ran
        self.tests = {}
        self.seconds = {}
        worker = getattr(config, "workerinput", {}).get("workerid", "main")
        self.shard = MAP_DIR / f"shard-{worker}-{os.getpid()}.json"
        mon = sys.monitoring
        mon.use_tool_id(self.TOOL, "phantom-testmap")
        mon.register_callback(self.TOOL, mon.events.PY_START, self._started)
        mon.set_events(self.TOOL, mon.events.PY_START)

    def _key(self, code):
        name = os.path.abspath(code.co_filename)
        if not name.lower().startswith(self.root):
            return None
        rel = Path(name).relative_to(ROOT).as_posix()
        if rel.startswith(("tests/", ".")) or "site-packages" in rel:
            return None
        return f"{rel}::{code.co_qualname.split('.<locals>')[0]}"

    def _started(self, code, _offset):
        if self.current is not None:
            try:
                key = self.keys[code]
            except KeyError:
                key = self.keys[code] = self._key(code)
            if key is not None:
                self.current.add(key)
        return sys.monitoring.DISABLE

    @staticmethod
    def test_id(nodeid):
        head, _, last = nodeid.rpartition("::")
        return f"{head}::{last.split('[')[0]}"

    # pytest hooks -------------------------------------------------------------
    @hookimpl(wrapper=True)
    def pytest_runtest_protocol(self, item, nextitem):
        self.current = ran = set()
        sys.monitoring.restart_events()
        began = time.perf_counter()
        try:
            return (yield)
        finally:
            self.current = None
            for defs in item._fixtureinfo.name2fixturedefs.values():
                for fixturedef in defs:
                    held = self.fixtures.get(id(fixturedef))
                    if held and held[0] is fixturedef:
                        ran |= held[1]
            test = self.test_id(item.nodeid)
            self.tests.setdefault(test, set()).update(ran)
            self.seconds[test] = self.seconds.get(test, 0.0) + time.perf_counter() - began

    @hookimpl(wrapper=True)
    def pytest_fixture_setup(self, fixturedef, request):
        if fixturedef.scope == "function" or self.current is None:
            return (yield)
        # Built once and shared: what building it ran belongs to every test that uses it.
        outer, self.current = self.current, set()
        sys.monitoring.restart_events()
        try:
            return (yield)
        finally:
            self.fixtures[id(fixturedef)] = (fixturedef, frozenset(self.current))
            outer |= self.current
            self.current = outer
            sys.monitoring.restart_events()

    def pytest_sessionfinish(self, session):
        sys.monitoring.set_events(self.TOOL, 0)
        sys.monitoring.free_tool_id(self.TOOL)
        if self.tests:
            MAP_DIR.mkdir(exist_ok=True)
            self.shard.write_text(json.dumps({
                "tests": {t: sorted(f) for t, f in self.tests.items()},
                "seconds": self.seconds}), encoding="utf-8")


def merge_shards():
    """Fold what the last recorded run(s) left behind into the map."""
    shards = sorted(MAP_DIR.glob("shard-*.json")) if MAP_DIR.exists() else []
    if not shards:
        return
    tests, seconds = {}, {}
    if MAP_FILE.exists():
        old = json.loads(MAP_FILE.read_text(encoding="utf-8"))
        names = old["functions"]
        tests = {t: {names[i] for i in ids} for t, ids in old["tests"].items()}
        seconds = old["seconds"]
    fresh = {}
    for shard in shards:
        data = json.loads(shard.read_text(encoding="utf-8"))
        for test, funcs in data["tests"].items():
            fresh.setdefault(test, set()).update(funcs)      # a parametrised test split over workers
        for test, took in data["seconds"].items():
            fresh.setdefault(("s", test), 0.0)
            fresh[("s", test)] += took
    for key, value in fresh.items():
        if isinstance(key, tuple):
            seconds[key[1]] = round(value, 3)
        else:
            tests[key] = value
    # A test that is gone from its file is gone from the map.
    texts = {}
    for test in list(tests):
        path, _, name = test.partition("::")
        if path not in texts:
            file = ROOT / path
            texts[path] = file.read_text(encoding="utf-8") if file.exists() else ""
        if f"def {name.rpartition('::')[2]}(" not in texts[path]:
            del tests[test]
            seconds.pop(test, None)
    names = sorted({f for funcs in tests.values() for f in funcs})
    index = {n: i for i, n in enumerate(names)}
    MAP_FILE.write_text(json.dumps({
        "functions": names,
        "tests": {t: sorted(index[f] for f in funcs) for t, funcs in sorted(tests.items())},
        "seconds": seconds}), encoding="utf-8")
    for shard in shards:
        shard.unlink()


def load_map():
    """{function: tests that ran it}, {test: seconds}; None when nothing has been recorded."""
    merge_shards()
    if not MAP_FILE.exists():
        return None
    data = json.loads(MAP_FILE.read_text(encoding="utf-8"))
    names = data["functions"]
    by_function = {}
    for test, ids in data["tests"].items():
        for i in ids:
            by_function.setdefault(names[i], set()).add(test)
    return by_function, data["seconds"], set(data["tests"])


# ---------------------------------------------------------------- reading a change

def _names(node):
    """Every name, attribute and identifier-like string a piece of syntax mentions."""
    found = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            found.add(n.id)
        elif isinstance(n, ast.Attribute):
            found.add(n.attr)
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.isidentifier():
            found.add(n.value)
        elif isinstance(n, ast.alias):
            found.add((n.asname or n.name).split(".")[0])
    return found


def _strings(node):
    return [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def _targets(stmt):
    """The names a statement outside any function gives a value to."""
    bound = set()
    for n in ast.walk(stmt):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(n.name)
        elif isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            for target in (n.targets if isinstance(n, ast.Assign) else [n.target]):
                for t in ast.walk(target):
                    if isinstance(t, ast.Name):
                        bound.add(t.id)
                    elif isinstance(t, ast.Attribute):
                        bound.add(t.attr)
        elif isinstance(n, ast.alias):
            bound.add((n.asname or n.name).split(".")[0])
    return bound


class Index:
    """One source file as functions and as the statements outside them."""

    def __init__(self, text):
        self.functions = {}      # qualified name -> its syntax, as text
        self.uses = {}           # qualified name -> the names it mentions
        self.strings = {}        # qualified name -> its string constants
        self.headers = {}        # qualified name -> names in its decorators and defaults
        self.statements = []     # (names bound, syntax as text, names mentioned, strings)
        try:
            tree = ast.parse(text)
        except SyntaxError:
            self.broken = True
            return
        self.broken = False
        self._walk(tree.body, "")

    def _walk(self, body, prefix):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + node.name
                self.functions[name] = ast.dump(node)
                self.uses[name] = _names(node)
                self.strings[name] = _strings(node)
                header = ast.Module(body=[ast.Expr(d) for d in node.decorator_list], type_ignores=[])
                self.headers[name] = _names(header) | _names(node.args)
            elif isinstance(node, ast.ClassDef):
                head = ast.ClassDef(name=node.name, bases=node.bases, keywords=node.keywords, body=[],
                                    decorator_list=node.decorator_list, type_params=[])
                self.statements.append(({node.name}, ast.dump(head), _names(head) - {node.name}, []))
                self._walk(node.body, prefix + node.name + ".")
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                # One entry a name: adding a name to an import line changes none of the others.
                origin = f"{getattr(node, 'level', 0)}:{getattr(node, 'module', '')}"
                for alias in node.names:
                    name = (alias.asname or alias.name).split(".")[0]
                    self.statements.append(({name}, f"import {origin}:{alias.name}:{alias.asname}",
                                            {name}, []))
            elif not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)):
                self.statements.append((_targets(node), ast.dump(node), _names(node), _strings(node)))

    def bound(self):
        """name -> the syntax of every statement that gives it a value."""
        table = {}
        for names, dump, _, _ in self.statements:
            for name in names:
                table.setdefault(name, []).append(dump)
        return table

    def loose(self):
        """Statements that give nothing a name (a bare call, a loop at module level)."""
        return sorted(dump for names, dump, _, _ in self.statements if not names)


_READS_FILES = {"getsource", "getsourcelines", "getsourcefile", "__file__", "glob", "rglob"}


def file_readers(text):
    """The tests in a test file that read the repository's own files.

    A test that greps the source for "health -=", checks the README's figures, or walks every
    tool for a forbidden import runs no function the map could tie it to, so it cannot be
    chosen by what it ran.  These are found by how they are written -- they reach for
    __file__, inspect.getsource or a folder listing, straight or through a name or a helper
    built on one -- and are run on every change.  There are about 80 and they take seconds.
    """
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    marked = set(_READS_FILES)
    outside = [n for n in tree.body if not isinstance(n, (ast.FunctionDef, ast.ClassDef))]
    functions = {n.name: _names(n) for n in tree.body if isinstance(n, ast.FunctionDef)}
    grew = True
    while grew:
        grew = False
        for node in outside:                         # ROOT = Path(__file__)...; SPEC = ROOT / ...
            if _names(node) & marked and not _targets(node) <= marked:
                marked |= _targets(node)
                grew = True
        for name, mentioned in functions.items():    # a helper that reads, and whoever calls it
            if name not in marked and mentioned & marked:
                marked.add(name)
                grew = True
    return sorted(name for name in functions if name in marked and name.startswith("test_"))


def is_source(path):
    return (path.endswith(".py") and not path.startswith(("tests/", ".claude/", "resume/", "docs/")))


def is_test(path):
    return path.startswith("tests/") and path.endswith(".py")


def select(changed, old, new, sources, tests, by_function):
    """The tests a change can affect.

    changed      the paths that differ
    old, new     path -> text (or None) before and after
    sources      every source path after the change
    tests        test path -> text, after the change
    by_function  the map
    Returns ({test id or test file: reason}, run_everything_reason or None).
    """
    chosen = {}
    functions = {}        # "path::name" -> reason
    names = {}            # changed constant -> reason
    tokens = {}           # text a changed data file is known by -> reason

    existed = set()       # changed functions that were there before the change
    game_files = [p for p in changed if not p.startswith(("tests/", "docs/", ".claude/", "resume/"))
                  and p not in ("CLAUDE.md", ".gitignore")]

    def choose(key, why):
        chosen.setdefault(key, why)

    for path in changed:
        if path in EVERYTHING or (path.startswith("tests/") and not path.endswith(".py")
                                  and "__pycache__" not in path):
            return {}, f"{path} changed, which every test stands on"
        if is_test(path):
            if new(path) is not None:
                choose(path, "the test file itself changed")
            continue
        if is_source(path):
            before, after = Index(old(path) or ""), Index(new(path) or "")
            if before.broken or after.broken:
                return {}, f"{path} does not parse"
            for name in set(before.functions) | set(after.functions):
                if before.functions.get(name) != after.functions.get(name):
                    functions[f"{path}::{name}"] = f"{name} changed in {path}"
                    if name in before.functions:
                        existed.add(f"{path}::{name}")
            was, now = before.bound(), after.bound()
            # A name that is new can only matter to code that changed to use it, and that
            # code is already chosen; one that was there before reaches whoever names it.
            for name in was:
                if was[name] != now.get(name):
                    names[name] = f"{name} changed in {path}"
            if before.loose() != after.loose():
                for name in after.functions:
                    functions.setdefault(f"{path}::{name}", f"{path} changed outside any function")
            stem = Path(path).stem
            if path.startswith(("tools/", "packaging/")):
                tokens[stem] = f"{path} changed"
            continue
        # A data file: an asset, a packaging file, the README.
        suffix = Path(path).suffix.lower()
        if path.startswith(("docs/", ".claude/", "resume/", "graphify-out/")) or path in (
                "CLAUDE.md", ".gitignore"):
            continue
        tokens[Path(path).name] = f"{path} changed"
        parts = Path(path).parts
        if parts[0] == "assets" and len(parts) > 2:
            tokens[parts[-2]] = f"{path} changed"          # "icons", "audio", a skin's folder
        if suffix == ".md" and len(parts) == 1:
            tokens[Path(path).stem] = f"{path} changed"    # README

    # Index the source once, as it stands after the change.
    indexes = {}
    for path in sources:
        text = new(path)
        if text is not None:
            index = Index(text)
            if not index.broken:
                indexes[path] = index

    # Functions and constants that name a changed data file.
    for path, index in indexes.items():
        for token, why in tokens.items():
            if token.endswith((".py",)):
                continue
            for name, strings in index.strings.items():
                if any(token in s for s in strings):
                    functions.setdefault(f"{path}::{name}", why)
            for bound, _, _, strings in index.statements:
                if any(token in s for s in strings):
                    for name in bound:
                        names.setdefault(name, why)

    # A constant worked out from a changed one has changed too.
    grew = True
    while grew:
        grew = False
        for path, index in indexes.items():
            for bound, _, mentioned, _ in index.statements:
                hit = mentioned & names.keys()
                if hit and not bound <= names.keys():
                    why = names[sorted(hit)[0]]
                    for name in bound:
                        names.setdefault(name, why)
                    grew = True
            for name, mentioned in index.headers.items():
                hit = mentioned & names.keys()
                if hit:
                    key = f"{path}::{name}"
                    if key not in functions:
                        functions[key] = names[sorted(hit)[0]]

    # Every function that names a changed constant.
    for path, index in indexes.items():
        for name, mentioned in index.uses.items():
            hit = mentioned & names.keys()
            if hit:
                functions.setdefault(f"{path}::{name}", names[sorted(hit)[0]])

    # The tests that ran those functions.  Where few did, the function may be one whose
    # result is kept (built by the first test to need it, reused by the rest), so the tests
    # of whatever names it are run as well -- unless the name is so common ("draw", "update")
    # that naming it says nothing.
    mentions = {}
    for path, index in indexes.items():
        for name, mentioned in index.uses.items():
            for word in mentioned:
                mentions.setdefault(word, []).append(f"{path}::{name}")
    for key, why in list(functions.items()):
        ran = by_function.get(key, ())
        for test in ran:
            choose(test, why)
        simple = key.rpartition("::")[2].rpartition(".")[2]
        callers = mentions.get(simple, ())
        if key in existed and len(ran) <= FEW_TESTS and len(callers) <= COMMON_NAME:
            for caller in callers:
                if caller != key:
                    for test in by_function.get(caller, ()):
                        choose(test, f"{why} (through {caller.rpartition('::')[2]}, which names it)")

    # Test files that name what changed.
    words = dict(names)
    words.update(tokens)
    simple_names = {}
    for key, why in functions.items():
        simple = key.rpartition("::")[2].rpartition(".")[2]
        if not (simple.startswith("__") and simple.endswith("__")):
            simple_names.setdefault(simple, why)
    for word, why in simple_names.items():
        pattern = re.compile(rf"\b{re.escape(word)}\b")
        mentioning = [p for p, text in tests.items() if pattern.search(text)]
        if len(mentioning) <= COMMON_NAME:
            for path in mentioning:
                choose(path, f"{why}, and the file names it")
    for word, why in words.items():
        pattern = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(word)}(?![A-Za-z0-9_])")
        mentioning = [path for path, text in tests.items() if pattern.search(text)]
        plain_word = word.islower() and "_" not in word and "." not in word
        if plain_word and len(mentioning) > COMMON_NAME:
            continue               # "lit", "skin": a word, not a name only this change owns
        for path in mentioning:
            choose(path, f"{why}, and the file names it")
    if game_files:
        for path, text in tests.items():
            for name in file_readers(text):
                choose(f"{path}::{name}", "it reads the repository's own files, so any change may reach it")
    return chosen, None


# ---------------------------------------------------------------- git

def git(*args):
    out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True)
    return out.stdout.decode("utf-8", errors="replace") if out.returncode == 0 else None


_BLOBS = {}


def blob_reader(rev):
    """path -> that file's text at a commit (None if it is not there)."""
    listed = {}
    for line in (git("ls-tree", "-r", rev) or "").splitlines():
        if "\t" in line:
            meta, path = line.split("\t", 1)
            listed[path] = meta.split()[2]

    def read(path):
        sha = listed.get(path)
        if sha is None:
            return None
        if sha not in _BLOBS:
            _BLOBS[sha] = git("cat-file", "blob", sha)
        return _BLOBS[sha]
    return read


def disk_reader(path):
    file = ROOT / path
    try:
        return file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None if not file.exists() else ""


def working_change(since):
    """Paths that differ between a commit and the files on disk, new files included."""
    changed = set((git("diff", "--name-only", since) or "").split("\n"))
    changed |= set((git("ls-files", "--others", "--exclude-standard") or "").split("\n"))
    changed.discard("")
    return sorted(p for p in changed if not p.startswith("resume/"))


def selection_for_commit(rev, by_function, source_only=False):
    """What would have been chosen for one past commit (the replay in docs/workflow.md)."""
    changed = [p for p in (git("diff", "--name-only", f"{rev}~1", rev) or "").split("\n") if p]
    if source_only:
        changed = [p for p in changed if not is_test(p)]
    listed = (git("ls-tree", "-r", "--name-only", rev) or "").split("\n")
    old, new = blob_reader(f"{rev}~1"), blob_reader(rev)
    # The tests as they stood BEFORE the commit: the ones that could break.
    before = (git("ls-tree", "-r", "--name-only", f"{rev}~1") or "").split("\n")
    tests = {p: old(p) or "" for p in before if is_test(p)}
    return select(changed, old, new, [p for p in listed if is_source(p)], tests, by_function)


# ---------------------------------------------------------------- running

def expand(chosen, known):
    """Test ids and whole files as the arguments pytest takes, without repeats."""
    files = {key for key in chosen if "::" not in key}
    ids = sorted(key for key in chosen if "::" in key and key.partition("::")[0] not in files
                 and (ROOT / key.partition("::")[0]).exists())
    live = []
    texts = {}
    for test in ids:
        path, _, name = test.partition("::")
        if path not in texts:
            texts[path] = (ROOT / path).read_text(encoding="utf-8")
        if f"def {name.rpartition('::')[2]}(" in texts[path]:
            live.append(test)
    return sorted(files) + live


def run_pytest(args, record=False):
    command = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *args]
    if record:
        command.append("--testmap")
    code = subprocess.run(command, cwd=ROOT).returncode
    if record:
        merge_shards()
    return code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--since", default="HEAD", help="compare the files on disk with this commit")
    parser.add_argument("--list", action="store_true", help="say what would run and why; run nothing")
    parser.add_argument("--batch", action="store_true", help="run every everyday and slow test")
    parser.add_argument("--release", action="store_true", help="run every test, release ones included")
    parser.add_argument("--slow", action="store_true", help="with a selection: include its slow tests")
    options = parser.parse_args(argv)

    began = time.perf_counter()
    if options.batch or options.release:
        marks = "release or not release" if options.release else "not release"
        code = run_pytest(["-n", str(WORKERS), "-m", marks], record=True)
        print(f"[{'release' if options.release else 'batch'} run: {time.perf_counter() - began:.0f} s; "
              f"the map of which test runs what is refreshed]")
        return code

    loaded = load_map()
    changed = working_change(options.since)
    if not changed:
        print("Nothing has changed, so there is nothing to test.")
        return 0
    if loaded is None:
        print("No map yet of which test runs what (.testmap/): running the batch tier to record it.")
        return main(["--batch"])
    by_function, seconds, _ = loaded
    sources = [p for p in (git("ls-files", "*.py") or "").split("\n") if p and is_source(p)]
    sources += [p for p in changed if is_source(p) and p not in sources]
    tests = {p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8")
             for p in sorted((ROOT / "tests").glob("test_*.py"))}
    chosen, everything = select(changed, blob_reader(options.since), disk_reader, sources, tests,
                                by_function)
    marks = ["-m", "not release"] if options.slow else []
    if everything:
        print(f"{everything}: running every everyday test.")
        return 0 if options.list else run_pytest(["-n", str(WORKERS), *marks])
    args = expand(chosen, None)
    if not args:
        print(f"{len(changed)} file(s) changed; no test is affected.")
        return 0
    files = [a for a in args if "::" not in a]
    estimate = sum(seconds.get(a, 0.0) for a in args if "::" in a)
    estimate += sum(took for test, took in seconds.items() if test.partition("::")[0] in files)
    print(f"{len(changed)} file(s) changed -> {len(args) - len(files)} tests and {len(files)} whole "
          f"test file(s), about {estimate:.0f} s of tests.")
    if options.list:
        why = {}
        for key in args:
            why.setdefault(chosen[key], []).append(key)
        for reason, keys in sorted(why.items(), key=lambda kv: -len(kv[1])):
            print(f"\n{len(keys):5d}  because {reason}")
            for key in keys[:6]:
                print(f"         {key}")
            if len(keys) > 6:
                print(f"         ... and {len(keys) - 6} more")
        return 0
    MAP_DIR.mkdir(exist_ok=True)
    listing = MAP_DIR / "selected.txt"
    listing.write_text("\n".join(args) + "\n", encoding="utf-8")
    workers = ["-n", str(WORKERS)] if estimate > 25 else []
    code = run_pytest([f"@{listing}", *workers, *marks])
    if code == 5:                  # everything chosen was a slow or release test
        print("Every affected test is in the slow or release tier; --batch runs them.")
        code = 0
    print(f"[selected run: {time.perf_counter() - began:.0f} s]")
    return code


if __name__ == "__main__":
    sys.exit(main())
