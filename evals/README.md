# The evaluation set

Tasks a language model (or a person) is given as a prompt with exact numbers in it, each
graded by building the script it produces and checking the part it makes. The point is to
measure what goes wrong when a model writes CAD: a script that runs and looks right but has a
hole 1 mm off, a fit 0.1 mm too tight, a fillet missing, a part misnamed.

```bash
python evals/run.py check                                  # the reference solutions: all solve
python evals/run.py solve --agent "claude -p" --out runs/today --json runs/today.json
python evals/run.py grade runs/today                       # grade scripts again, after a change
python evals/run.py solve --agent "CMD" --out DIR --task knob --task vase
```

`--agent` is any shell command that reads a prompt on stdin and prints an answer; the script is
the last ```python block in it. An agent with tools (the openfusion skill and a shell, or the
MCP server) can build and check its own work before answering; one that answers in one go
can't.

## A task

`tasks/<id>.toml` holds the prompt, the solid bodies the finished model must have (by name),
and the checks: OpenFusion check steps appended to the candidate's script, so they measure the
part as it was built. Besides `expect`, `clearance`, `no_interference`, `min_wall` and
`max_overhang`, three helpers probe the part at world positions without knowing how the
candidate named anything:

| Helper | Passes when |
|---|---|
| `solid_at(part, (x, y, z))` | there is material at the point |
| `empty_at(part, (x, y, z))` | there isn't |
| `hole_at(part, (x, y, z), d, depth=2, axis="Z", tol=0.15)` | a round hole of diameter d (± tol) runs through the point along the axis |

Other lines (setting up a probe body) can sit among the checks. `solutions/<id>.ofs` is a
script that solves the task; `tests/test_evals.py` builds every one and checks that the graders
catch broken versions of them.

A candidate's **score** on a task is the share of its checks it passes; it **solves** the task
when it builds without errors, leaves exactly the named solid bodies, and passes every check.

## Adding a task

1. Write the prompt so that one part answers it: say where it sits (centred on the origin, on
   the bed), which way it faces and every size, and name each body.
2. Write the checks as the measurements a reviewer would take: overall size, every hole, the
   features that are easy to get slightly wrong.
3. Write a solution and run `python evals/run.py check --task <id>`, then break the solution in
   the ways a model might and see the checks catch it (add those to `tests/test_evals.py`).
