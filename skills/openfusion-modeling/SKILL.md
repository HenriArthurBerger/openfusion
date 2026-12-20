---
name: openfusion-modeling
description: Build, extend or repair OpenFusion parametric CAD models (.ofs Python scripts) by writing the script, from single 3D-printable parts to large component-based models (ships, vehicles, buildings, enclosures), checking each stage with openfusion build, inspect and render.
compatibility: Needs the openfusion command (pip install the OpenFusion repository) and a shell, or the openfusion MCP server (openfusion mcp). Seeing images helps but is optional.
---

# Modeling in OpenFusion by script

OpenFusion is parametric CAD. A model is a Python script (`.ofs`) that the engine runs as a
timeline of steps. The OpenFusion app writes the same scripts, so a part built here opens there.

You never see the model while you write. So this skill is a loop: **write a stage, build it,
inspect the names it produced, check it, then write the next stage.** Never guess a face, edge
or point name: read it from `openfusion inspect`.

Further pages (read them when the task needs them):
- `references/operations.md`: every primitive and operation, their faces and anchors, sketches,
  the shape library, checks and queries.
- `references/api.md`: every call with all its parameters, defaults and docs (generated from
  the engine, so always current). Look a call up here before guessing an argument.
- `references/naming.md`: the exact naming rules for faces, split pieces, edges and points.
- `references/big-models.md`: components, mirroring sides, assembly order, gothic and greeble
  detail, checking a 500-step model. **Read it before any model with more than one part.**
- `examples/`: `project_box.ofs` (a printed enclosure), `frigate.ofs`, `battleship.ofs`.

(With the MCP server instead of a shell, the same pages come from `openfusion_guide(topic=...)`.)

## The tools

```bash
openfusion build   part.ofs --quiet                # errors (X), warnings (!), summary
openfusion inspect part.ofs --body plate --no-edges # names, sizes, soundness of one body
openfusion inspect part.ofs --no-faces --no-edges   # every solid body: size, volume, pieces
openfusion inspect part.ofs --no-faces --no-edges --at 'plate.face("+Z").corner("+X+Y")'
openfusion render  part.ofs -o check.png [--view iso --view top] [--face plate:+Z] [--edge plate:+X+Z]
openfusion build   part.ofs --set wall=1.6 --quiet  # another parameter value
openfusion build   part.ofs -o part.3mf -o part.step  # export when everything is ok
```

| MCP tool | Same as |
|---|---|
| `openfusion_build(path, script=, set=, export=)` | `build --quiet` (`script=` saves the file first) |
| `openfusion_inspect(path, bodies=, at=, points=, faces=, edges=)` | `inspect` |
| `openfusion_render(path, views=, faces=, edges=, at=)` | `render` (returns the image) |
| `openfusion_guide(topic=)` | this file and the pages above |

- `build` exits 1 if a step failed. Read every `X` and `!` line; fix the first failure first
  (later steps that depend on it are skipped).
- `inspect` gives each body's box, volume, whether it is **one sound solid**, its design anchors,
  every face (name, kind, area, centre, normal) and edge. `--points` adds named face points.
  `--body` narrows it (and shows removed bodies too). Keep output short: always narrow with
  `--body` and `--no-edges` on big models.
- `inspect --at REF` prints where a reference lands (origin, x, y, z) or exactly why it doesn't.
  It also takes a script variable (`--at flank`).
- `render` writes a PNG with an axis triad (X red, Y green, Z blue). Views: iso, front, top,
  right (default), iso_back, iso_below, back, left, bottom. `--face`/`--edge` paint a named face
  or edge orange to confirm a name; `--at REF` draws a red dot.

If `openfusion` isn't on the PATH, run `python -m openfusion.cli ...` from the repository.

## The workflow

1. **Write the spec down**: overall size, walls, clearances (0.2 to 0.4 mm between printed parts
   that fit), screw sizes, print face. Ask about anything a wrong guess makes expensive.
2. **Parameter table:** every dimension a person might change goes in `params({...})` with a
   `# comment`. Derive the rest (`P.inner_l + 2 * P.wall`); never write a number twice.
3. **Plan stages** as a short list: base body, cavities, bosses and ribs, holes, cut-outs, then
   fillets and chamfers, then print orientation. For a big model: one component per part.
4. **One stage at a time:** write it, `build --quiet` (fix every error and warning),
   `inspect --body <what changed>` (learn the new names), check it (render, or the numbers).
5. **Check the whole model** (see "Before you hand it over").
6. **Flex the parameters:** build at the smallest and largest sensible values (`--set`). A model
   that builds at one size only has a fragile placement or name: fix it with design anchors and
   sizes, positions and counts **derived from the parameters** (`n = max(2, int(P.w / 4))`).

Put a comment header above each stage (`# --- lid ---`). Keep stages small: a stage that fails is
cheap to fix when it is ten lines, and the build report stays short.

## The script

```python
from openfusion import *

params({
    "inner_l": 60 * mm,   # cavity length
    "wall":    2 * mm,    # side walls
})

case = box(length=P.inner_l + 2 * P.wall, width=44, height=27, origin="center_xy")
cavity = box(length=P.inner_l, width=40, height=25, origin="center_xy")
place(cavity.anchor("+Z"), onto=case.anchor("+Z"), mode="flush")   # open at the top
hollow = cut(case, tools=[cavity])                                  # case keeps its name
```

- Millimetres; `mm`, `cm`, `inch`, `deg` are multipliers.
- **Every statement is a step.** The assigned variable names the step and the body it creates.
  Unassigned calls get automatic names (`cylinder1`): assign what you refer to. Unique names.
- `cut`, `join`, `fillet`, `move`... change their target **in place**: keep using `case`, not
  `hollow`. A step that **makes** a body means that body: `blade = extrude(profile(...), 2)`.
- Plain Python (loops, functions, f-strings, `math`) works; every geometric step must run every
  time with the same names.
- Tools consumed by `join`/`cut`/`intersect` are removed (`keep_tools=True` keeps them). Their
  **design anchors stay usable** (`cavity.anchor("-Z")` above still works).

Main calls (all of them, with faces and anchors, in `references/operations.md`):
`box(length, width, height, origin="corner"|"center"|"center_xy")`, `cylinder(r, h)`,
`cone(r1, r2, h)`, `sphere(r)`, `torus(R, r)`, `polygon(n, h, r=)`,
`profile(points=[...] | rect=(l, w) | r=, at=)`, `extrude(profile_or_face, distance)`,
`loft(sections=[...], ruled=True)`, `revolve`, `sweep`, `sketch(...)`, `text(...)`,
`join/cut/intersect(target, tools=[...])`, `fillet(body, edges=[...], r=)`,
`chamfer(body, edges=[...], d=)`, `hole(at, d= | size="M3", depth=)`, `shell(body, t, faces=)`,
`pattern_rect(body, x=(n, pitch), frame="world" | along=anchor)`, `pattern_circ(body, n, axis=)`,
`mirror(body, plane="XZ")`, `move(...)`, `rotate(body, angle, about=)`, `scale(body, f)`,
`place(src, onto=)`, `component(fn, ..., at=, spin=, name=)`, `place_on_bed(body)`.

Ready-made shapes, sized by one main dimension (the rest has sensible defaults you can
override): `shapes.star(d=)`, `shapes.slot(length=)`, `shapes.rounded_rect(length=)`,
`shapes.keyhole(d=)`, `shapes.cross(size=)`, `shapes.angle(leg=)`, `shapes.channel(width=)`,
`shapes.i_beam(height=)`, `shapes.tube(d=)`, `shapes.capsule(d=)`, `shapes.dome(d=)`,
`shapes.bottle(h=)`, `shapes.pyramid(base=)`, `shapes.wedge(length=)`. Each sits centred on
`at=`, grows up its Z (`h=-3` grows into a face, to cut) and names its faces and anchors (in
its entry in `references/api.md`). Prefer one of these to building the same thing by hand.

Faces and edges can be **picked by rule** instead of by name, which needs no `inspect` first
and keeps working when the model changes: `case.faces(facing="+Z").max("Z")` (the highest
upward faces), `case.edges(along="Z")` (every vertical edge), `case.edges(convex=False)`
(inside corners), `plate.faces(type="cylinder").largest()`, combined with `|` and `-`.
A query goes wherever a face or edge reference does; add `.one()` where you mean exactly one.

## Placing things: anchors

An anchor is a frame (origin, X, Y, Z); Z points out of the face or along the build direction.
Every creation step takes `at=` (an anchor) and `spin=` (degrees about its Z).

| Reference | Meaning |
|---|---|
| `body.anchor("+Z")`, `"center"`, `"+X+Z"` (edge), `"+-+"` (vertex) | **design anchor**, from the step's parameters: never moves when you add cuts or fillets earlier |
| `body.face("+Z").anchor()` | the centre of the real face now |
| `body.face("+Z").corner("+X+Y")`, `.mid(..)`, `.arc(..)`, `.hole(..)` | a named point on a flat face |
| `world.anchor("XY"/"XZ"/"YZ")`, `world.point(x, y, z)` | the world |

Modifiers apply **in the order written**, each in the frame the previous one left:
`.offset(x, y, z)`, `.spin(angle)`, `.flipped()` (Z turned round, X kept), `.level()` (on a
slanted face: Z stays out of the face, X turns toward world +X; `.level("Y")` for another axis).

**Offsets are in the anchor's own frame**, and on a face anchor Z points **out of the face**:

| Anchor | x | y | z |
|---|---|---|---|
| `"+Z"` | +X | +Y | +Z (up) |
| `"-Z"` | +X | **-Y** | **-Z (down)** |
| `"+X"` | +Y | +Z | +X |
| `"-X"` | -Y | +Z | -X |
| `"+Y"` | -X | +Z | +Y |
| `"-Y"` | +X | +Z | -Y |

- `case.anchor("-Z").offset(z=2)` goes 2 mm **down**. To go up from a floor, flip first:
  `cavity.anchor("-Z").flipped().offset(z=0.1)`.
- Sink a mounted part into its base: `.offset(z=-0.3)` on a face anchor.
- Put `.level()` on every face anchor of a loft, chamfer or other slanted face you mount on.
- **Not sure? `inspect --at 'REF'`** before using it.
- Prefer design anchors; use face anchors and points only where no design anchor fits.
- `move(body, dx=, dy=, dz=, rx=, ry=, rz=, pivot=, frame=, copy=False)`;
  `place(src_anchor, onto=anchor, mode="mate"|"flush")`.

## Names in one minute

Names come from what made the geometry, so they survive size changes and earlier edits.
Full rules: `references/naming.md`.

- Box faces by normal (`+Z`); cylinder `+Z`, `-Z`, `side`. After a boolean, faces keep their
  names; faces from a tool get its prefix: `case.face("cavity.-Z")`, `hull.face("main/collar.side")`.
- Fillet and chamfer faces: `fillet1(+X+Z)`. Extrude faces: `blade.end`, `blade.side(e2)`.
  Loft sides: `side(e3)#1` (profile edge 3, span 1). Profiles name edges `e0, e1...` (points),
  `-Y, +X, +Y, -X` (rect), `rim` (circle).
- **Split pieces are named by what split them:** `+Z[a.-X]` is the piece of +Z beside tool a's
  -X wall. `+Z` alone means all pieces; one bracket entry is enough to pick a piece.
- Edges join two faces: `+X+Z` for box faces, otherwise `faceA|faceB` (`+Z|post.side`).
- Points: `corner("+X+Y")`, `mid("+Y")`, `arc("fillet1(+X+Y)")`, `hole("pin.side")`.
- **Never write** numbered points (`corner(0)`), `new#k` faces or names `inspect` didn't list.
  A name that stops existing fails loudly and lists the names there are now.

## Big models: components (read references/big-models.md)

```python
def engine(r=5, length=14):           # built at the origin, Z away from where it mounts
    collar = cylinder(r=1.15 * r, h=3)
    bell = cone(r1=0.75 * r, r2=r, h=length, at=collar.anchor("+Z").offset(z=-0.2))
    join(collar, tools=[bell])
    return collar

main = component(engine, r=6.5, at=hull.anchor("-X").offset(z=-0.5))   # sunk 0.5
ship = join(hull, tools=[main.collar])                                  # joined outside
```

Steps inside are named `main/collar`, `main/bell`; parts are `main.collar`. A component may only
change its own bodies. Build one side's detail onto one carrier body and `mirror()` it; cut into
small bodies early and join everything to the hull in one step at the end.

## Making booleans robust

The kernel fails where surfaces **exactly coincide or just touch**. Design that out:

- **Cutters overshoot** both sides by 0.5 mm or more. A pocket's cutter rises above the top.
- **Joined parts overlap** 0.1 to 0.5 mm instead of touching (or they stay separate pieces).
- Don't cut a hole the exact size of an existing one; differ by 0.01 mm or use `hole()`.
- Small push or pull of a face (print clearance): `extrude(face=part.face("+Z"), distance=-0.2)`.
- **Fillets and chamfers last**, batched; the radius must be smaller than the faces it touches.
- After each stage, `inspect` should say `valid`, one piece. "BROKEN SOLID" or a warning on a
  step: fix it before going on.

## Say what the part must be: checks

A model can build cleanly and still be wrong. Put the spec in the script as check steps; a
check changes nothing and fails the build (an X in the report) when the model doesn't match,
saying what it measured and where:

```python
expect(case, solids=1, size=(80, 50, 30), fits_in=(250, 210, 220))
clearance(lid, case, min=0.2)          # a fit; max= too for a range
no_interference([gear_a, gear_b, axle])
min_wall(case, 1.2)                    # nothing thinner than 3 nozzle widths
max_overhang(part, 45)                 # after place_on_bed: what would need support
```

Write them as soon as the spec gives a number, and keep them in the part: they catch the
change that breaks it later. `warn=True` makes a check a warning instead.

## Checking without seeing images

If you can't look at images (or to be sure), check with numbers. They are more exact anyway:

- **Size:** the body's box and size in `inspect` match the spec.
- **One piece:** `inspect --body X --no-faces --no-edges` says solid, not "N separate pieces".
  If there are pieces, their boxes show which part doesn't touch.
- **Nothing left over:** `inspect --no-faces --no-edges` lists only the bodies you meant to keep.
- **Placement:** `inspect --at 'REF'` for every anchor you mount on: origin inside the face you
  expect, z pointing the way you expect.
- **Holes and cuts happened:** the volume went down by about what you removed; the tool's faces
  appear in the target's face list (`case` has `cavity.-Z`).
- **Joins happened:** the part's faces appear in the target's list (`hull` has `main/collar.side`).
- **Fits:** `clearance` and `no_interference` checks.

## Before you hand it over

- `build --quiet`: no errors, no unexplained warnings; checks for the spec's numbers pass.
- Every body you keep is one sound solid of the right size; no leftover bodies.
- Renders from iso, top and front (iso_below for undersides) look right, or the numeric checks
  above pass.
- Builds at the smallest and largest main parameter values.
- No numbered points, no `new#k`, no names you didn't read from `inspect`.
- Printed parts sit on their print face (`place_on_bed` last) and export: `build -o part.3mf`.

Tell the person what you built, the parameters they can change, and what you assumed.

## When something fails

| Message | What to do |
|---|---|
| `face "X" not found (...)` / `no corner named "X" any more (it has: ...)` | Pick from the list, or place from a design anchor |
| `skipped: 'body' failed upstream` | Fix the first error above it |
| `the tools do not touch the target` / `N separate solids` / a cut removes nothing | `inspect --at` the tool's anchor; usually an offset in a face anchor's frame went the wrong way |
| `couldn't do this cut correctly` / `broken solid` | Coinciding faces: make the tool a little bigger, smaller or longer |
| `fillet r=... failed` | Smaller radius, or round those edges together in one step |
| `component ... changes a body it didn't make` | Join or cut against the model outside the component |
| `has no part 'x' (it has: ...)` | Use a variable name from inside the component's function |
| `there are N edges between those faces now` | A `~k` edge name changed count: re-read with `inspect` |
| A Python error with a line number | Fix the script; nothing after it ran |
