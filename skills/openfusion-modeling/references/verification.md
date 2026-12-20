# Verification: building, inspecting, checking and debugging

You never see the model while you write it, and a script that runs is not a part that is
right. Studies of agents doing CAD measure exactly this gap: the agent reports success while
the geometry is wrong (a hole off by a millimetre, a part that floats free of the body it
should touch, a wall too thin to print). Visual feedback helps catch some errors but does not
make a model better at spatial reasoning; **deterministic checks** catch far more. This page is
the loop that closes the gap.

## The tools

```bash
openfusion build   part.ofs --quiet                 # errors (X), warnings (!), the summary
openfusion build   part.ofs                         # the full timeline with ms per step
openfusion build   part.ofs --set length=140 --quiet  # another parameter value
openfusion inspect part.ofs --body case --no-edges  # one body: size, volume, soundness, faces
openfusion inspect part.ofs --no-faces --no-edges   # every solid body, one line each + pieces
openfusion inspect part.ofs --body case --points    # + every named point on each flat face
openfusion inspect part.ofs --no-faces --no-edges --at 'case.anchor("+Z").offset(x=10)'
openfusion render  part.ofs -o v.png                # iso, front, top, right
openfusion render  part.ofs -o v.png --view front --view top --size 800 --face case:+Z --at 'REF'
openfusion build   part.ofs -o part.3mf -o part.step  # export once everything passes
```

With the MCP server the same tools are `openfusion_build`, `openfusion_inspect`,
`openfusion_render` and `openfusion_guide`. If `openfusion` is not on the PATH, run
`python -m openfusion.cli ...` from the repository.

- **build** exits with status 1 if any step failed. Every `X` and `!` line matters. Fix the
  first error first; steps marked `-` (skipped) after it usually depend on it.
- **inspect** gives each body's bounding box and size, volume, whether it is one sound solid
  (and each loose piece's box if not), its design anchors, every face (name, kind, area, centre,
  normal) and every edge. Narrow it with `--body` and `--no-edges` on big models. For a library
  shape it also prints the sizes the shape chose.
- **render** draws orthographic views with flat shading and edges, an axis triad (X red, Y
  green, Z blue), and anything you name painted: `--face body:name`, `--edge body:name` in
  orange, `--at REF` as a red dot. Views: `iso`, `front` (looking along +Y: the XZ elevation),
  `back`, `right` (looking along -X), `left`, `top`, `bottom`, `iso_back`, `iso_below`.

## What to check after each stage

1. **It built**: zero `X`, every `!` understood.
2. **The new names**: `inspect --body <changed body>`; note the face names you will use next.
3. **The size and soundness**: the bounding box matches what you intended; the body is one
   solid; the volume went down after a cut and up after a join by roughly the amount you
   expected.
4. **The position**: for every anchor you mount on and are not sure of, `inspect --at 'REF'`.
   The origin should be where you think, Z pointing the way you think.
5. **The look**, when the shape matters: a render from the views that show the change. For a
   model from references, the same views as the references (see `reference-replicas.md`).

## Checks in the script

Write the spec into the model as check steps. They run on every build, and an edit that breaks
the part fails the build at the check that says so:

```python
from openfusion import *

case = box(length=80, width=50, height=30, origin="center_xy")
shell(case, 2, faces=[case.face("+Z")])
lid = box(length=75.5, width=45.5, height=3, origin="center_xy", at=case.anchor("+Z").offset(z=-3))

expect(case, solids=1, size=(80, 50, 30), fits_in=(250, 210, 220))
clearance(lid, case, min=0.2, max=0.3)        # the lid must drop in with a sliding fit
min_wall(case, 1.6)                           # four perimeters of a 0.4 mm nozzle
max_overhang(case, 45)                        # prints without supports as it sits
```

Good checks to write by default:

- `expect(part, solids=1)` for every part you keep, with `size=` when the spec gives the
  envelope. It catches floating details, cuts that went through, joins that missed.
- `clearance` and `no_interference` for every pair of parts that fit together or move.
- `min_wall` for printed parts (1.2 mm or more on FDM; see `engineering.md`).
- `max_overhang` after `place_on_bed` for parts meant to print without support.

Checks also make your own claims honest: when you tell the person "the lid fits with 0.25 mm
clearance", the build log says it.

## Checking numbers without images

If you cannot view images, or to be sure when you can, check with numbers. They are more exact:

- **Size**: `inspect` box and size against the spec, or `expect(size=...)`.
- **One piece**: `inspect --body X --no-faces --no-edges` says solid, not "N separate pieces". If
  pieces, their boxes show which part did not touch.
- **Nothing left over**: `inspect --no-faces --no-edges` lists only the bodies you meant to keep.
- **Holes and cuts happened**: the volume dropped; the tool's faces appear in the target's face
  list (`case` has `cavity.-Z`).
- **Joins happened**: the part's faces appear in the target's list (`hull` has `bridge/base.+Z`).
- **Fits**: `clearance` checks.
- **Positions**: `inspect --at` on the anchors that matter.

## Probing

To test a question about the model without changing it, add a probe below the model in a
scratch copy of the file (or temporarily at the end), and look at the result:

```python
from openfusion import *

case = box(length=80, width=50, height=30, origin="center_xy")
shell(case, 2, faces=[case.face("+Z")])
pin = cylinder(r=1.5, h=40, at=world.point(39, 0, -5))
clearance(pin, case, min=None, max=0)     # passes when the pin hits material: the wall is at x=39
```

`clearance(probe, part, min=None, max=0)` passes when a probe touches the part,
`clearance(probe, part, min=0)` when it misses. A small sphere or pin is a precise way to ask
"is there material here?" or "is this hole really 3.4 mm?".

## Flexing the parameters

A model that builds at one size only is fragile. Before handing over, build at the smallest
and largest sensible values of each main parameter:

```bash
openfusion build part.ofs --set length=90 --quiet
openfusion build part.ofs --set length=200 --quiet
```

A failure here almost always means a position or count was written as a number instead of
derived: a hole placed at `x=34` instead of `length / 2 - 6`, a row of six vents that no longer
fits. Fix it with anchors and derived values (`n = max(2, int(P.length / 18))`).

## When something fails

| Message | Cause and fix |
|---|---|
| `face "X" not found (...)` | The name does not exist on that body now. Pick from the list in the message, or use a design anchor or a query |
| `no corner named "X" any more (it has: ...)` | An earlier fillet or cut removed that point. Pick again from the list |
| `matched no face` / `matched no edge` (a query) | The rule found nothing; the message lists what the body has. Loosen the rule or fix the direction (`frame="world"`?) |
| `expected exactly one face, found N` | `.one()` on a query that matches several; narrow it (`.max("Z")`, `type=`) |
| `skipped: 'x' failed upstream` | Fix the first error above it |
| `the tools do not touch the target`, `N separate solids`, a cut that removes nothing | The tool is not where you think: usually an offset in an anchor's frame went the wrong way. `inspect --at` the tool's anchor |
| `couldn't do this cut correctly`, `broken solid` | Coinciding faces. Make the tool a little bigger, smaller or longer so faces do not coincide |
| `fillet r=... failed` | Radius too big for an adjacent face, or edges meeting a different rounded corner: smaller radius, or round those edges together in one step |
| `component ... changes a body it didn't make` | Do the join or cut outside the component, on its parts |
| `has no part 'x' (it has: ...)` | Use a variable name from inside the component's function |
| `there are N edges between those faces now` | A `~k` edge name changed count: re-read with `inspect` or use a query |
| `SCRIPT ERROR (line n): ...` | A Python error: nothing after that line ran. Fix the script |
| A check fails | The part is not what the check says. Read the measurement in the message and fix the geometry, not the check (unless the check was wrong) |
| The build is slow | Run without `--quiet` and look at the ms per step: cut into small bodies before joining them; batch tools; shell before detailing |

## Debugging strategy

1. **Reproduce small.** Copy the failing stage into a scratch file with just what it needs, or
   comment out everything after the failing step.
2. **Look at the inputs, not the output.** A failed cut is almost always a tool in the wrong
   place or the wrong size: `inspect --at` its anchor, render it with `--body tool_name`.
3. **Bisect long scripts.** Delete or comment the second half; if the first half builds, the
   problem is in the second.
4. **Read every warning.** A warning about a broken solid at step 40 explains the failure at
   step 70.
5. **Change one thing at a time**, then build.

## Before you hand it over

- `build --quiet`: no errors, no unexplained warnings; the checks for the spec's numbers pass.
- Every body you keep is one sound solid of the right size; no leftover bodies.
- Renders from the views that matter look right (or the numeric checks pass).
- It builds at the smallest and largest values of its main parameters.
- No numbered points (`corner(0)`), no `new#k`, no names you did not read from `inspect`.
- Printed parts sit on their print face (`place_on_bed` last) and export:
  `openfusion build part.ofs -o part.3mf`.

Then tell the person what you built, which parameters they can change, what you checked, and
what you assumed. Say plainly what you did not verify.
