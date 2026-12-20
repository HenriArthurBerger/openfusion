---
name: openfusion-modeling
description: Build, extend or repair OpenFusion parametric CAD models (.ofs Python scripts), from functional 3D-printed parts (brackets, enclosures, mechanisms) to large detailed scale models (sci-fi ships, vehicles, buildings, props), including replicas from reference images. Covers the scripting philosophy, every primitive and operation, lofting cross-sections, modular assembly of big models, design for printing, model-making craft, and the build, inspect, render and check loop.
compatibility: Needs the openfusion command (pip install the OpenFusion repository) and a shell, or the openfusion MCP server (openfusion mcp). Seeing images helps, especially for replicas, but is optional.
---

# Modeling in OpenFusion by script

OpenFusion is parametric CAD where a model is a Python script (`.ofs`). The engine runs the
script as a timeline of steps and builds exact solids (the same kind of geometry professional
CAD uses), so fillets, shells, threads and STEP export all work. The OpenFusion app edits the
same files, so a model built here opens there.

You never see the model while you write it. Everything in these pages serves one loop:
**plan, write a small stage, build it, inspect what it produced, check it against the spec or
the references, then write the next stage.**

## The golden rules

1. **Describe relationships, not coordinates.** Put things on anchors of the things they relate
   to (`plate.anchor("+Z").offset(x=10)`), not at world positions you computed. Use world
   coordinates only for the first body and true world facts.
2. **Every size in the parameter table, every other number derived from it.** A number written
   twice is a future bug. The model must build at the extremes of its parameters.
3. **Never guess a name.** Read face and edge names from `openfusion inspect`, or pick geometry
   by rule with a query (`case.faces(facing="+Z").max("Z")`, `case.edges(along="Z")`).
4. **Prefer design anchors** (`plate.anchor("+Z")`) to face anchors (`plate.face("+Z").anchor()`)
   for positions: face centres move when the face is cut.
5. **Build in small stages and build after every one.** Fix the first error first.
6. **Write checks for what the part must be**: `expect(part, solids=1, size=...)`,
   `clearance(lid, case, min=0.2)`, `min_wall(part, 1.2)`. "It ran" is not "it is right".
7. **Big models are modules.** A module is a function that builds one part at the origin and
   names its interfaces with `set_anchor`; the model is one file that places modules anchor to
   anchor and joins them. Develop each module on its own first.
8. **Big to small.** Masses and proportions first, verified against the spec or the references;
   then secondary forms; then detail; then fillets, chamfers and lettering; then print
   orientation.
9. **Tell the kernel the truth.** Cutters overshoot the faces they cut by 0.5 mm or more; parts
   that should fuse overlap by 0.1 to 0.5 mm. Coincident faces break booleans.
10. **Choose the operation that says what you mean**: revolve for turned parts, loft for forms
    whose cross-section changes, sweep for paths, extrude for outlines, shell for housings,
    patterns for identical repeats, mirror for symmetry.

## Which page to read

The references are written to be read when the task needs them. Read `philosophy.md` once
before your first model.

| You are about to | Read |
|---|---|
| Model anything for the first time in a session | `references/philosophy.md`, `references/language.md` |
| Choose how to build a form; look up a primitive or a library shape | `references/primitives.md` |
| Use an operation well (booleans, fillets, holes, shell, split, checks, queries) | `references/operations.md` |
| Find a technique for a common form (bolt circles, ribs, domes, knurls, wheels, arches, vents, airfoils, struts) | `references/recipes.md` |
| Draw cross-sections; extrude, revolve, **loft** or sweep; build a hull through stations | `references/lofts-and-profiles.md` |
| Position, place, move, pattern or mirror anything | `references/placement.md` |
| Build anything with more than one part, or more than ~100 lines | `references/modular-builds.md` |
| Refer to faces, edges and points | `references/naming.md` |
| Verify a stage, debug a failure, or prepare to hand over | `references/verification.md` |
| Understand why a boolean, fillet, shell or loft failed, and design so it doesn't | `references/robust-geometry.md` |
| Make a functional printed part (fits, holes, fasteners, walls, overhangs) | `references/engineering.md` |
| Make a scale model, sci-fi vehicle, prop or miniature | `references/model-making.md` |
| Build a particular kind of thing (ships, aircraft, vehicles, mechs, buildings, props, enclosures, mechanisms, miniatures) | `references/subjects.md` |
| Replicate something from reference images | `references/reference-replicas.md`, then `model-making.md` and `modular-builds.md` |
| Look up every parameter of a call | `references/api.md` (generated from the engine; always current) |

With the MCP server instead of a shell, the same pages come from `openfusion_guide(topic=...)`:
`philosophy`, `language`, `primitives`, `operations`, `recipes`, `lofts-and-profiles`,
`placement`, `modular-builds`, `naming`, `verification`, `robust-geometry`, `engineering`,
`model-making`, `subjects`, `reference-replicas`, `api`.

## The tools

```bash
openfusion build   part.ofs --quiet                    # errors (X), warnings (!), summary
openfusion build   part.ofs                            # full timeline with ms per step
openfusion build   part.ofs --set length=140 --quiet   # try another parameter value
openfusion inspect part.ofs --body case --no-edges     # one body: size, soundness, faces, anchors
openfusion inspect part.ofs --no-faces --no-edges      # every solid body, with loose pieces
openfusion inspect part.ofs --no-faces --no-edges --at 'case.anchor("+Z").offset(x=10)'
openfusion render  part.ofs -o v.png --view front --view top --view iso [--face case:+Z] [--at 'REF']
openfusion build   part.ofs -o part.3mf -o part.step   # export when everything passes
```

| MCP tool | Same as |
|---|---|
| `openfusion_build(path, script=, set=, export=, full=)` | `build` (`script=` writes the file first) |
| `openfusion_inspect(path, bodies=, at=, points=, faces=, edges=)` | `inspect` |
| `openfusion_render(path, views=, bodies=, faces=, edges=, at=, size=)` | `render` (returns the image) |
| `openfusion_guide(topic=)` | these pages |

If `openfusion` is not on the PATH, run `python -m openfusion.cli ...` from the repository.
Renders are orthographic: `front` looks along +Y (the XZ elevation), `top` down, `right` along
-X. Models with a length should run along world X with the front at +X, so `front` is a side
view and `top` a plan, like most references.

## The loop

1. **Understand the job.** Engineering: write the requirements down (sizes, fits, fasteners,
   material, print face) and ask about anything expensive to guess. Model making: study the
   references and describe the masses, shape language, symmetry and repeated features with
   counts.
2. **Plan.** A parameter table. For anything with several parts, a parts tree with each part's
   mount point and direction (`modular-builds.md`).
3. **Write one stage**, five to twenty lines, under a comment header.
4. **Build** with `--quiet`. Zero errors; understand every warning.
5. **Inspect** what changed: names, sizes, one solid, where anchors land.
6. **Check**: a render from the views that matter, numbers, or check steps.
7. Repeat from 3. Every few stages, render the whole model and compare with the spec or the
   references.
8. **Finish**: fillets and chamfers, lettering, checks for every requirement, parameters flexed,
   `place_on_bed` for printed parts, export.

## A script, in miniature

```python
"""A tray with a finger notch."""
from openfusion import *

params({
    "length": 120 * mm,   # outside length
    "width":   80 * mm,
    "depth":   25 * mm,
    "wall":   1.6 * mm,   # four perimeters of a 0.4 mm nozzle
})

tray = box(length=P.length, width=P.width, height=P.depth, origin="center_xy")
fillet(tray, edges=tray.edges(along="Z"), r=6)          # the form's corners: before the shell
shell(tray, P.wall, faces=[tray.face("+Z")])            # so the walls stay even all round
notch = cylinder(r=12, h=P.wall + 2, at=tray.anchor("+Y").offset(y=P.depth / 2, z=-P.wall - 1))
cut(tray, [notch])
chamfer(tray, edges=tray.faces(facing="-Z").min("Z").edges("outer"), d=0.5)   # finishing: last

expect(tray, solids=1, size=(P.length, P.width, P.depth))
min_wall(tray, 1.4)
```

The shape of the file is the lesson: a docstring, a commented parameter table, stages in build
order with every position derived from anchors and parameters, finishing last, checks at the
end.

## The API at a glance

- **Primitives**: `box`, `cylinder`, `cone`, `sphere`, `torus`, `polygon`, `coil`, `gear`.
- **Shape library**: `shapes.star`, `shapes.slot`, `shapes.rounded_rect`, `shapes.keyhole`,
  `shapes.cross`, `shapes.angle`, `shapes.channel`, `shapes.i_beam`, `shapes.tube`,
  `shapes.capsule`, `shapes.dome`, `shapes.bottle`, `shapes.pyramid`, `shapes.wedge`.
- **Sections**: `profile`, `sketch`, `text`; **from sections**: `extrude`, `revolve`, `loft`,
  `sweep`.
- **Booleans**: `join`, `cut`, `intersect` (`combine`).
- **Features**: `fillet`, `chamfer`, `shell`, `draft`, `hole`, `thread`, `split`.
- **Placement**: `place`, `move`, `rotate`, `scale`, `copy`, `mirror`, `pattern_rect`,
  `pattern_circ`, `place_on_bed`; `component` for modules.
- **Construction and bookkeeping**: `plane`, `axis`, `set_anchor`, `set_role`, `remove`,
  `import_file`, `params` / `P`.
- **References**: `body.anchor(name)`, `body.face(name)`, `body.edge(name)`, face points
  (`.corner()`, `.mid()`, `.arc()`, `.hole()`), queries (`body.faces(...)`, `body.edges(...)`),
  `world.point(x, y, z)`, `world.anchor("XY" | "XZ" | "YZ")`; modifiers `.offset()`, `.spin()`,
  `.flipped()`, `.level()`.
- **Checks**: `expect`, `clearance`, `no_interference`, `min_wall`, `max_overhang`.

## Before you hand it over

- `build --quiet`: no errors, no unexplained warnings, every check passing.
- Every body you keep is one sound solid of the right size; `inspect --no-faces --no-edges` lists
  only the parts you meant to keep.
- Renders from the views that matter look right; for replicas, they match the references.
- It builds at the smallest and largest values of its main parameters.
- No numbered points (`corner(0)`), no `new#k` names, no names you did not read from `inspect`.
- Printed parts sit on their print face (`place_on_bed` last) and export.

Tell the person what you built, the parameters they can change, what you checked, what you
assumed, and what you did not verify.
