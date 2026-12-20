# Using the scripting language well

An `.ofs` file is ordinary Python 3 with `from openfusion import *` at the top. Everything
Python offers is available: variables, arithmetic, loops, functions, lists, dicts, `math`,
f-strings. What makes it CAD is that the OpenFusion calls record steps on a timeline instead
of computing geometry on the spot. This page is about writing those scripts so they are
correct, readable and robust.

## Anatomy of a good script

```python
"""Wall-mounted spool holder: a back plate, an arm, and a stop at the end of the arm."""
from openfusion import *

# ---------------------------------------------------------------- parameters
params({
    "spool_w":  70 * mm,    # widest spool the arm must carry
    "arm_d":    24 * mm,    # arm diameter
    "plate_t":   6 * mm,    # back plate thickness
})
SCREW = "M4"                # countersunk screws into the wall

# ---------------------------------------------------------------- back plate
plate = box(length=60, width=P.plate_t, height=90, origin="center_xy")

# ---------------------------------------------------------------- arm
arm = cylinder(r=P.arm_d / 2, h=P.spool_w + 15, at=plate.anchor("+Y").offset(y=10, z=-0.5))
join(plate, [arm])

# ---------------------------------------------------------------- stop
stop = cylinder(r=P.arm_d / 2 + 6, h=4, at=arm.anchor("+Z").offset(z=-0.2))
join(plate, [stop])

# ---------------------------------------------------------------- holes and finish
for z in (15, 75):
    hole(plate.anchor("-Y").offset(y=z - 45), size=SCREW, head="countersink", body=plate)
chamfer(plate, edges=plate.edges(along="Z"), d=1.5)

# ---------------------------------------------------------------- what it must be
expect(plate, solids=1)
min_wall(plate, 1.6)
```

The pattern to copy is not the part, it is the shape of the file:

1. A docstring saying what the part is.
2. One parameter table: every size someone might change, each with a comment saying what it
   is and why it has that value.
3. Stages under comment headers, in build order: main mass, additions, cuts, holes, finishing.
4. Checks at the end that state what the part must be.

## Steps, variables and handles

- **Every OpenFusion call is a step.** Calls that make something (`box`, `loft`, `copy`,
  `mirror`, `split`, `text`...) return a **handle** to the new body. Calls that change something
  (`join`, `cut`, `fillet`, `move`, `hole`, `shell`...) change their target **in place** and
  return a handle to that same target. Patterns return a **group**.
- **The variable names the step.** `arm = cylinder(...)` makes a step and a body called `arm`;
  its faces are `arm.+Z`, `arm.side` once joined into another body. Unassigned steps get
  automatic names (`join1`, `fillet2`). Name everything you will refer to later; leave
  automatic names on steps nothing else mentions.
- **Keep using the target's name after a change.** After `join(plate, [arm])` the plate is
  still `plate`; `hollow = cut(case, [cavity])` gives a second name for the same body, which is
  rarely useful. Write `cut(case, [cavity])` and keep saying `case`.
- **Do not reassign a variable that names a step.** The engine names steps after the variables
  that hold them when the script ends; a variable assigned twice names only its last step, and
  the earlier one gets an automatic name. Use new names (`rib_a`, `rib_b`) or a list.
- **Tools are consumed.** `join`, `cut` and `intersect` remove their tools from the model
  (`keep_tools=True` keeps them). A consumed body's **design anchors still work**:
  `cavity.anchor("-Z")` is usable long after the cavity was cut away, which is often exactly
  the reference you need.

## Numbers and units

- Lengths are millimetres. `mm`, `cm`, `m` and `inch` are multipliers (`2 * inch` is 50.8);
  angles are degrees everywhere in OpenFusion (`deg` is 1, for readability).
- Python's `math.sin`, `math.cos` take **radians**: `math.cos(math.radians(30))`. Mixing these up
  is a classic silent error; wrap trigonometry in small helpers if you use it a lot.
- `params({...})` declares parameters; read them as `P.name`. They can be overridden from the
  command line without editing the file (`openfusion build part.ofs --set wall=2.4`) and appear
  as an editable table in the app.
- Parameters are plain numbers while the script runs, so ordinary Python works on them:
  `n = max(2, int(P.length / 18))`, `if P.length > 150: ...`, `pitch = P.length / (n + 1)`.

## What you can and cannot know while the script runs

The script describes geometry; it does not compute it. While your Python runs, there are no
shapes yet, so **you cannot ask a body for its size, a face for its area or an edge for its
length** and branch on the answer. Everything Python decides must be decided from parameters
and your own arithmetic.

This sounds limiting and is in fact a strength: the model's logic lives in visible formulas.
When you need a measured value (where a loft's side ends up at station 3, the height of a
shelled cavity), get it from `openfusion inspect` once, then either derive it from the
parameters that produced it or use a reference that the engine resolves at build time:

- anchors and their modifiers (`hull.anchor("+Z").offset(x=40)`) are resolved at build time;
- queries (`case.faces(facing="+Z").max("Z")`, `plate.edges(along="Z")`) are resolved at build
  time;
- check steps (`expect`, `clearance`, `min_wall`) measure at build time and fail if wrong.

## Python patterns that pay off

**Loops for repetition that varies.** A pattern repeats one body identically; a loop can vary
each copy:

```python
from openfusion import *

deck = box(length=120, width=40, height=4, origin="center_xy")
for i, h in enumerate([6, 9, 12, 9, 6]):
    tower = box(length=10, width=10, height=h, origin="center_xy",
                at=deck.anchor("+Z").offset(x=-40 + 20 * i, z=-0.3))
    join(deck, [tower])
```

**Tables for data.** Stations of a hull, positions of hardpoints, a list of screw holes:
write the data as a list of tuples and loop over it. Data reads better than code, and changing
the design is editing a table.

```python
from openfusion import *

plate = box(length=100, width=60, height=4, origin="center_xy")
mounts = [(-40, -20, 3.4), (40, -20, 3.4), (-40, 20, 3.4), (40, 20, 3.4), (0, 0, 8)]
for x, y, d in mounts:
    hole(plate.anchor("+Z").offset(x=x, y=y), d=d)
```

**Functions for parts.** A function that builds a part around the origin and returns its main
body is a module; call it through `component()` so its steps get readable names and it can be
placed as a unit. See `modular-builds.md`. A plain helper function (no `component`) is fine for
small things nobody refers to later, such as making a cutter or computing points; its steps
get automatic names.

**Comprehensions for profiles.** Cross-sections are lists of points; build them with
arithmetic so they scale with parameters:

```python
import math
from openfusion import *

def ngon(r, n, start=0.0):
    return [(r * math.cos(math.radians(start + 360 * i / n)),
             r * math.sin(math.radians(start + 360 * i / n))) for i in range(n)]

nut_blank = extrude(profile(points=ngon(6.35, 6, 30)), 5)
```

**Determinism.** A script must build the same model, with the same names, every time it runs.
If you use randomness (scattering greebles, varying panel sizes), seed it:
`rng = random.Random(7)`. Unseeded randomness changes names and positions on every rebuild and
breaks every reference to them.

## Naming conventions

- Use short, meaningful snake_case names: `hull`, `bridge`, `engine_l`, `cavity`, `rib_3`.
  They become part of face labels once joined (`hull.face("bridge.+Z")`), so `b2` makes for
  unreadable references later.
- Name cutters for what they cut (`window_cut`, `bore`), not what they are (`cyl4`).
- Name interface anchors on a module for their job: `mount`, `tip`, `root`, `nozzle`,
  `deck_fwd`.
- One body per physical part you will print or keep. Everything else (cutters, helpers,
  construction planes) should end consumed by a boolean or as a `role="reference"` ghost.

## The app's editable subset

The modeling app can edit any script, but it shows steps as editable dialogs only when every
top-level statement is a single step (`name = op(...)` or `op(...)`), a `params(...)` call, an
import or a docstring. Loops, functions and `if` statements put the file in **code-only mode**:
it still builds and displays, and new steps can still be appended, but existing steps are
edited as code. That is the right trade for big models built from modules. For a small part a
person will adjust by clicking, prefer flat, one-step-per-line scripts.

## Reading the build report

```text
   plate          box          ok           1.7 ms          line 13
 X fillet1        fillet       error        3.9 ms          line 22
      fillet r=8 failed on +X+Z: the radius is probably too large for an adjacent face...
 - chamfer1       chamfer      skipped      0.0 ms          line 23
      'plate' failed upstream
```

- `X` is an error, `!` a warning, `-` a step skipped because something it needs failed.
- **Fix the first `X` first.** Everything marked skipped after it usually disappears with it.
- A Python error (a typo, a wrong argument name) stops the script itself and is reported with
  its line before any step builds: `SCRIPT ERROR (line 14): TypeError: ...`.
- A passing check prints what it measured under its line (`expect(case): 1 solid, size 80 × 50
  × 30`), which is a free sanity check on every build.
- Without `--quiet`, the report shows milliseconds per step: the place to look when a big model
  gets slow.

## Common mistakes

| Mistake | Symptom | Do instead |
|---|---|---|
| Positions as world coordinates computed by hand | Right today, wrong after any size change | Anchors and offsets from the part they relate to |
| Offsets in the wrong frame | A part ends up inside, behind or below where you meant | Offsets are in the anchor's own frame; on a `-Z` anchor, +z is down. `inspect --at 'REF'` |
| A box on a side face sized as if it were on the floor | A flat slab sticking out of a wall | On a side anchor, `width` runs up the face and `height` out of it |
| `move()` without `frame="world"` on a loft or rotated body | It moves along the body's own (turned) axes | `move(b, dx=10, frame="world")`, or place by anchors |
| Face anchors for positions on a face that later gets cut | Positions drift as cuts move the face's centre | Design anchors (`plate.anchor("+Z")`) |
| Cutters exactly flush with the faces they cut | Slivers, "broken solid" warnings, cuts that do nothing | Overshoot by 0.5 mm or more |
| Parts that touch but do not overlap | Several solids instead of one | Sink joins 0.1 to 0.5 mm |
| Fillets early | Later steps fail, names change | Fillets and chamfers last, batched |
| Guessed face or edge names | "not found" errors, or the wrong face | `inspect` first, or a query |
| Radians and degrees mixed | Odd angles, parts in the wrong place | `math.radians` for Python's trig |
| 300 lines before the first build | Dozens of cascading errors | Build every stage |
