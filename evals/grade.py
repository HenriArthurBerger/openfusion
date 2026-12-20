"""Grading for the evaluation set: does a script someone (or some model) wrote make the part
the task asked for?

A task (tasks/<id>.toml) is a prompt with exact numbers in it and the checks that hold for a
correct part. The checks are OpenFusion check steps, appended to the candidate's script and
built with it, so they see the part as the candidate made it:

    expect(plate, solids=1, size=(80, 50, 4))
    hole_at(plate, (34, 19, 2), d=3.4)        # helpers below: probes that touch or miss the part
    empty_at(plate, (39.5, 24.5, 2))           # (the corner is rounded off)

A candidate passes a check when that step passes; it solves the task when it builds without
errors, leaves exactly the solid bodies the task names, and passes every check.
"""
from __future__ import annotations

import dataclasses
import pathlib
import re
import time
import tomllib

HERE = pathlib.Path(__file__).resolve().parent
TASKS = HERE / "tasks"
SOLUTIONS = HERE / "solutions"
CHECK_OPS = {"expect", "clearance", "no_interference", "min_wall", "max_overhang"}
CHECK_CALLS = CHECK_OPS | {"solid_at", "empty_at", "hole_at"}     # lines of the checks that are checks

# Helpers the checks can call. Each makes small probe bodies at world positions and checks how
# they meet the part, so a check can ask "is there a hole of this size here?" without knowing
# how the candidate named anything.
PREAMBLE = '''
from openfusion.refs import WorldRef as _W

def _frame(at, axis):
    plane = {"X": "YZ", "Y": "XZ", "Z": "XY"}[axis]
    return _W(plane, at)

def _probe(at, r, h, axis="Z"):
    fr = _frame(at, axis)
    return cylinder(r=r, h=h, at=fr.offset(z=-h / 2), role="solid")

def solid_at(part, at):
    """There is material at this point."""
    clearance(sphere(r=0.05, at=_W("origin", at)), part, min=None, max=0)

def empty_at(part, at):
    """There is no material at this point."""
    clearance(sphere(r=0.05, at=_W("origin", at)), part, min=0)

def hole_at(part, at, d, depth=2.0, axis="Z", tol=0.15):
    """A round hole of diameter d (within tol) through the point at, along axis: a pin a
    little thinner fits, a pin a little thicker hits the part."""
    clearance(_probe(at, d / 2 - tol, depth, axis), part, min=tol / 2)
    clearance(_probe(at, d / 2 + tol, depth, axis), part, min=None, max=0)
'''


@dataclasses.dataclass
class Task:
    id: str
    level: int
    prompt: str
    bodies: list
    checks: str
    path: pathlib.Path

    @property
    def solution(self) -> pathlib.Path:
        return SOLUTIONS / f"{self.id}.ofs"


def load_tasks(folder=TASKS) -> list[Task]:
    out = []
    for p in sorted(pathlib.Path(folder).glob("*.toml")):
        d = tomllib.loads(p.read_text(encoding="utf-8"))
        out.append(Task(d["id"], int(d["level"]), d["prompt"].strip(), list(d["bodies"]), d["checks"].strip(), p))
    return out


@dataclasses.dataclass
class Grade:
    task: str
    built: bool                      # the candidate's own steps all built
    bodies_ok: bool
    checks: list                     # [(label, passed, message)]
    problems: list                   # what went wrong, in words
    seconds: float = 0.0

    @property
    def passed(self) -> int:
        return sum(1 for _, ok, _ in self.checks if ok)

    @property
    def score(self) -> float:
        """The share of the task's checks passed (0 to 1)."""
        return self.passed / len(self.checks) if self.checks else 0.0

    @property
    def solved(self) -> bool:
        return self.built and self.bodies_ok and bool(self.checks) and self.passed == len(self.checks)

    def as_dict(self):
        return {"task": self.task, "solved": self.solved, "score": round(self.score, 3), "built": self.built,
                "bodies_ok": self.bodies_ok, "seconds": round(self.seconds, 2), "problems": self.problems,
                "checks": [{"check": c, "passed": ok, "message": m} for c, ok, m in self.checks]}


def extract_script(text: str) -> str:
    """The script in a reply: the last ```python (or bare ```) block, else the whole text."""
    blocks = re.findall(r"```(?:python|py|ofs)?[ \t]*\n(.*?)```", text, re.S)
    return (blocks[-1] if blocks else text).strip() + "\n"


def _labels(task: Task) -> dict:
    """Line in the checks text -> the line itself (to label each check step)."""
    return {k + 1: line.strip() for k, line in enumerate(task.checks.splitlines())}


def _is_check(line: str) -> bool:
    m = re.match(r"(\w+)\(", line)
    return bool(m) and m.group(1) in CHECK_CALLS


def grade(task: Task, script: str, engine=None) -> Grade:
    from openfusion import Engine
    eng = engine or Engine()
    t0 = time.perf_counter()
    path = str(HERE / f"<candidate {task.id}>")
    problems = []
    alone = eng.run_source(script, path=path)
    built = alone.script_error is None and all(r.status in ("ok", "warning") for r in alone.results)
    if alone.script_error:
        problems.append(f"script error (line {alone.script_error_line}): {alone.script_error}")
    problems += [f"step {r.name} (line {r.line}): {r.status}: {r.message}" for r in alone.results
                 if r.status in ("error", "skipped")]
    have = sorted(b.id for b in alone.bodies.values() if b.role == "solid")
    bodies_ok = have == sorted(task.bodies)
    if not bodies_ok:
        problems.append(f"solid bodies left: {', '.join(have) or 'none'}; the task asks for {', '.join(task.bodies)}")
    # the checks run in the candidate's namespace, after its steps; the helpers are compiled as
    # a file of their own, so each check step is reported at its line in the checks
    head = script.rstrip("\n") + "\n" + f"exec(compile({PREAMBLE!r}, '<grader>', 'exec'))\n"
    offset = head.count("\n")
    full = head + task.checks + "\n"
    res = eng.run_source(full, path=path)
    labels = _labels(task)
    checks = []
    if res.script_error and (res.script_error_line or 0) > offset:
        problems.append(f"the checks couldn't run: {res.script_error}")
    seen = {}
    for r in res.results[len(alone.results):]:
        if r.op not in CHECK_OPS:
            continue
        line = labels.get((r.line or 0) - offset, r.name)
        seen[line] = seen.get(line, 0) + 1
        checks.append((line if seen[line] == 1 else f"{line} [{seen[line]}]", r.status == "ok", r.message))
    # a check that never ran (the script stopped first, a name the candidate doesn't have) failed
    ran = {c.split(" [")[0] for c, _, _ in checks}
    for k, line in labels.items():
        if _is_check(line) and line not in ran:
            checks.append((line, False, res.script_error or "did not run"))
    return Grade(task.id, built, bodies_ok, checks, problems, time.perf_counter() - t0)


def table(grades) -> str:
    rows = [f"{'task':<16} {'solved':<7} {'checks':<8} {'built':<6} problems"]
    for g in grades:
        first = g.problems[0] if g.problems else next((f"failed: {c}" for c, ok, _ in g.checks if not ok), "")
        rows.append(f"{g.task:<16} {'yes' if g.solved else 'no':<7} {f'{g.passed}/{len(g.checks)}':<8} "
                    f"{'yes' if g.built else 'no':<6} {first[:90]}")
    solved = sum(g.solved for g in grades)
    mean = sum(g.score for g in grades) / len(grades) if grades else 0.0
    rows.append(f"solved {solved}/{len(grades)}, mean check score {mean:.0%}")
    return "\n".join(rows)
