"""Run the evaluation set: have an agent write each task's script, grade it, report.

    python evals/run.py check                          grade the reference solutions (all should pass)
    python evals/run.py grade DIR                      grade DIR/<task>.ofs for each task
    python evals/run.py solve --agent "CMD" --out DIR  ask an agent, then grade what it wrote
    ... --task plate_holes --task knob                 only these tasks
    ... --json results.json                            also write the results as JSON

`solve` runs CMD once per task (in a shell) with the task's prompt on stdin, and takes the
script from what it prints (the last ```python block, or all of it). So any command that
answers a prompt works: `claude -p`, a local model's CLI, a script of your own. The prompt is
HEADER below and then the task. It saves DIR/<task>.ofs and DIR/<task>.reply.txt.

An agent that can run tools (build, inspect, check its own work) should do better than one
that answers in one go; that difference is part of what the set is for.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import grade as G  # noqa: E402

HEADER = """Write an OpenFusion script (.ofs, Python: `from openfusion import *`) that models the part
below exactly: every number in it matters, and so do the names it asks for. Leave only the
bodies it names (join or remove helpers). Reply with the whole script in one ```python block.

"""


def pick(tasks, names):
    if not names:
        return tasks
    known = {t.id: t for t in tasks}
    bad = [n for n in names if n not in known]
    if bad:
        raise SystemExit(f"no task {', '.join(bad)} (tasks: {', '.join(known)})")
    return [known[n] for n in names]


def ask(agent: str, prompt: str, timeout: float) -> str:
    r = subprocess.run(agent, shell=True, input=prompt, capture_output=True, text=True, timeout=timeout)
    return r.stdout


def main(argv=None):
    ap = argparse.ArgumentParser(prog="evals/run.py", description="the OpenFusion evaluation set")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="grade the reference solutions")
    g = sub.add_parser("grade", help="grade DIR/<task>.ofs")
    g.add_argument("dir")
    s = sub.add_parser("solve", help="have an agent write each script, then grade them")
    s.add_argument("--agent", required=True, help="a shell command: prompt on stdin, answer on stdout")
    s.add_argument("--out", required=True, help="where to save the scripts and replies")
    s.add_argument("--timeout", type=float, default=1800, help="seconds per task (default 1800)")
    for p in (g, s, sub.choices["check"]):
        p.add_argument("--task", action="append", help="only this task (repeatable)")
        p.add_argument("--json", help="also write the results here")
    a = ap.parse_args(argv)

    from openfusion import Engine
    tasks = pick(G.load_tasks(), a.task)
    grades = []
    for t in tasks:
        if a.cmd == "check":
            script = t.solution.read_text(encoding="utf-8")
        elif a.cmd == "grade":
            f = pathlib.Path(a.dir) / f"{t.id}.ofs"
            script = f.read_text(encoding="utf-8") if f.is_file() else ""
        else:
            out = pathlib.Path(a.out)
            out.mkdir(parents=True, exist_ok=True)
            t0 = time.perf_counter()
            try:
                reply = ask(a.agent, HEADER + t.prompt + "\n", a.timeout)
            except subprocess.TimeoutExpired:
                reply = ""
            (out / f"{t.id}.reply.txt").write_text(reply, encoding="utf-8")
            script = G.extract_script(reply) if reply.strip() else ""
            (out / f"{t.id}.ofs").write_text(script, encoding="utf-8")
            print(f"{t.id}: answered in {time.perf_counter() - t0:.0f} s", file=sys.stderr)
        gr = G.grade(t, script, Engine())
        if not script.strip():
            gr.problems.insert(0, "no script")
        grades.append(gr)
    print(G.table(grades))
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps([gr.as_dict() for gr in grades], indent=2), encoding="utf-8")
    return 0 if all(gr.solved for gr in grades) else 1


if __name__ == "__main__":
    sys.exit(main())
