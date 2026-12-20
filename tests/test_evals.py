"""The evaluation set: every task's reference solution solves it, and the graders catch the
mistakes they exist for (a hole in the wrong place, a fit too tight, a part misnamed)."""
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals"))

import grade as G  # noqa: E402
import run as R  # noqa: E402

TASKS = {t.id: t for t in G.load_tasks()}


def test_the_tasks():
    assert len(TASKS) >= 8
    for t in TASKS.values():
        assert t.path.stem == t.id and t.solution.is_file(), t.id
        assert t.bodies and t.prompt and 1 <= t.level <= 5
        for b in t.bodies:
            assert f"`{b}`" in t.prompt, f"{t.id}: the prompt doesn't name {b}"
        assert sum(G._is_check(line.strip()) for line in t.checks.splitlines()) >= 5, t.id


@pytest.mark.parametrize("tid", sorted(TASKS))
def test_the_reference_solution_solves_its_task(tid):
    t = TASKS[tid]
    g = G.grade(t, t.solution.read_text(encoding="utf-8"))
    assert g.solved, (g.problems, [c for c in g.checks if not c[1]])
    assert g.score == 1.0 and g.as_dict()["solved"]


def solution(tid, old=None, new=None):
    s = TASKS[tid].solution.read_text(encoding="utf-8")
    if old is not None:
        assert old in s
        s = s.replace(old, new)
    return s


@pytest.mark.parametrize("tid, old, new, failing", [
    ("plate_holes", "(-34, 34)", "(-33, 34)", "hole_at(plate, (-34, 19, 2), d=3.4)"),
    ("plate_holes", "d=3.4", "d=3.0", "hole_at(plate, (34, 19, 2), d=3.4)"),
    ("plate_holes", "r=5)", "r=1)", "empty_at(plate, (39.5, 24.5, 2))"),
    ("project_box", "length=65.5, width=45.5", "length=65.9, width=45.9", "clearance(lip_, case, min=0.2, max=0.3)"),
    ("knob", "width=4.7", "width=5.5", "solid_at(knob, (0, 2.0, 5))"),
    ("gear_pair", "spin=4.5", "spin=0", "clearance(pinion, wheel, min=0.01, max=0.4)"),
    ("standoff_tray", "depth=6", "depth=4", "empty_at(tray, (29, 24.5, 5.5))"),
])
def test_graders_catch_wrong_parts(tid, old, new, failing):
    g = G.grade(TASKS[tid], solution(tid, old, new))
    assert not g.solved
    assert failing in [c for c, ok, _ in g.checks if not ok], [c for c, ok, _ in g.checks if not ok]


def test_misnamed_broken_and_empty_candidates():
    t = TASKS["plate_holes"]
    g = G.grade(t, solution("plate_holes").replace("plate", "base"))
    assert not g.solved and not g.bodies_ok and "the task asks for plate" in g.problems[0]
    assert g.passed == 0 and all(msg for _, _, msg in g.checks)         # each failed check says why
    g = G.grade(t, "from openfusion import *\nplate = box(length=80, width=50, height=4)\nfillet(plate, edges=['+X+Z'], r=40)\n")
    assert not g.built and any("fillet" in p for p in g.problems)
    g = G.grade(t, "this is not python")
    assert not g.built and g.problems[0].startswith("script error") and g.passed == 0
    assert all(not ok for _, ok, _ in g.checks) and len(g.checks) == 9
    g = G.grade(t, "")
    assert not g.solved and g.score == 0.0


def test_extracting_the_script_from_a_reply():
    assert G.extract_script("Sure:\n```python\nx = 1\n```\nand\n```python\ny = 2\n```\n") == "y = 2\n"
    assert G.extract_script("```\nz = 3\n```") == "z = 3\n"
    assert G.extract_script("just code") == "just code\n"


def test_the_runner(tmp_path, capsys):
    assert R.main(["check", "--task", "plate_holes", "--json", str(tmp_path / "r.json")]) == 0
    assert "solved 1/1" in capsys.readouterr().out
    assert json.loads((tmp_path / "r.json").read_text())[0]["solved"]
    # an agent is any command: prompt on stdin, answer on stdout
    fake = tmp_path / "agent.py"
    fake.write_text("import sys\nsys.stdin.read()\n"
                    f"print('```python')\nprint(open({str(TASKS['plate_holes'].solution)!r}).read())\nprint('```')\n")
    agent = f'"{sys.executable}" "{fake}"'
    out = tmp_path / "out"
    assert R.main(["solve", "--agent", agent, "--out", str(out), "--task", "plate_holes", "--task", "knob"]) == 1
    text = capsys.readouterr().out
    assert "plate_holes      yes" in text and "knob             no" in text and "solved 1/2" in text
    assert (out / "plate_holes.ofs").read_text().startswith("from openfusion import *")
    assert "```python" in (out / "knob.reply.txt").read_text()
    # grading a folder: a missing script is a fail, not a crash
    assert R.main(["grade", str(out), "--task", "plate_holes", "--task", "vase"]) == 1
    assert "no script" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="no task nope"):
        R.main(["check", "--task", "nope"])
