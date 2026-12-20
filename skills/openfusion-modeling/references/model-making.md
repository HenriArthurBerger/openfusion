# Model making: scale models, sci-fi vehicles, props and miniatures

Model making is judged by the eye: proportion, silhouette, the way detail is distributed, how
real it looks at its scale. A starship model can have every bolt and still look wrong if its
masses are off by 15%, and look superb with very little detail if the masses and the rhythm of
detail are right. This page is the craft knowledge of hard-surface modelling, kitbashing and
scratch-building, translated into how you build in OpenFusion. When you are replicating
something specific from images, read `reference-replicas.md` too.

## Why agents fail at models (and how not to)

Every one of these has been seen in practice:

| Failure | What it looks like | The fix |
|---|---|---|
| Detail before form | A lumpy blob covered in boxes | Get the big masses right first, verified against references, before any detail |
| Wrong proportions | Recognisable parts, wrong ship | Measure proportions from the references into a table; build from it |
| Missing major forms | The engine block, the dorsal spine, the second hull are simply absent | Inventory every major form and count repeated ones before modelling |
| Uniform greeble | Even noise over every surface; no focal point, no scale | Rest areas, clusters, hierarchy (below) |
| Floating parts | Details that do not touch the hull; several solids | Sink every mount; `expect(model, solids=1)` |
| Wrong orientation of repeated parts | Turrets backwards, the mirrored side inside out | Module contract, one side then mirror, render checks |
| One giant script | 600 lines, 80 errors, nothing fixable | Modules developed and checked one by one (`modular-builds.md`) |
| Never comparing | "Done" without looking against the reference | Render the reference's views and compare, every stage |

## The workflow: big to small

Hard-surface artists, concept designers and scratch-builders all work in the same order. Do
the same, and do not move to the next stage until the current one is right.

### 1. Study the design

Before modelling, describe the subject in words:

- **The primary masses**: the three to six big volumes that make the silhouette (main hull,
  superstructure, engine block, wings or sponsons, a prow).
- **The shape language**: what kind of forms it is made of. Faceted armour plates and chamfers?
  Smooth aerodynamic curves? Gothic verticals and spires? Industrial boxes and pipes? Long and
  lean, or squat and heavy? The language decides which operations you will use (ruled lofts and
  chamfers for faceted forms, smooth lofts and revolves for organic ones).
- **Symmetry**: almost every vehicle is mirror-symmetric about its centre plane; note any
  deliberate asymmetry.
- **Rhythm and repetition**: rows of turrets, bands of windows, ribs at intervals, clustered
  engines. Count them.
- **Scale**: how big is the real (or fictional) thing, and what scale is the model? This sets
  the size of everything human-scale: windows, hatches, railings.

### 2. Block out the primary forms

Build only the big masses, with simple operations (boxes, a ruled loft for the hull, a few
cylinders), at the right proportions. This is the stage that decides whether the model will
look right. Concept artists test a silhouette by shrinking it to a thumbnail or filling it
black: if it still reads as the subject, the masses are right.

In OpenFusion: render the blockout from the reference's views (`--view front` for a side view
when the length runs along X, `--view top`, `--view right` for the bow-on view) at a small
size, and compare outlines and proportions with the reference. Fix lengths, heights, the
position of the widest point, the angle of the prow, now, while it costs one number.

### 3. Secondary forms

Break up the big masses into the medium-sized forms that give them structure: the steps and
tiers of a superstructure, armour belts, sponsons, engine housings, trenches, the bridge,
hangar openings, turrets and towers. These are the modules in your parts tree, each built at
the origin and mounted on a hardpoint (`modular-builds.md`).

Techniques that translate directly from scratch-building with plastic sheet:

- **Layering and plating**: a thin plate (0.5 to 1.5 mm at model scale) joined proud of a surface
  makes an armour panel; several stacked and stepped plates make a tiered structure. Chamfer
  their edges.
- **Stepping**: a stack of boxes, each smaller and set back, gives a superstructure its tiers.
- **Cut-ins**: recesses cut into a surface (a trench, a bay, a panel set in) add depth and shadow.
  Cut the recess, then add what sits in it.
- **Tubes and rods**: cylinders and sweeps for pipes, conduits, barrels, struts.
- **Contrast of form**: put round against square, tall against long, smooth against busy.
  Interest comes from contrast.

### 4. Tertiary detail

Only now add the fine detail: panel lines, vents, hatches, greebles, windows, sensors,
antennas, piping. This is where scale and realism come from, and where most models go wrong.

**Hierarchy.** Primary forms define the silhouette, secondary forms break up large areas,
tertiary detail adds texture. Keep the primary hull most prominent, the secondary systems
readable but subordinate, and the fine detail sparse enough to support the scale rather than
swallow it.

**Rest areas.** Leave large calm areas. A useful rule of thumb from environment artists: keep
roughly two thirds of a surface clean or quiet and concentrate detail in the rest. Uniform
detail everywhere is the most common mistake; it reads as noise and destroys the sense of
scale.

**Clusters and gradients.** Cluster small details and grade their density: dense around focal
points and functional areas, thinning out toward calm areas. Vary sizes within a cluster
(a few medium pieces, more small ones, many tiny ones).

**Function.** Put detail where a real machine would have it: around engines and exhausts,
hatches and docking points, weapon mounts, joints and seams between big panels, maintenance
access, sensor clusters, cooling (fins, radiators, vents near engines and reactors). Concept
designers' rule: purpose first, and make sure the detail looks functional. Random greebles in
random places look like random greebles.

**Scale cues.** Small, human-scale details tell the viewer how big the thing is: rows of tiny
windows imply decks, a small hatch or a railing implies people, a hangar opening with a tiny
craft in it implies vastness. Compute their size from the model's scale (a 2 m door on a 1:1000
model is 2 mm).

**Panel lines.** Thin grooves that divide large surfaces into plates: cut with thin box
cutters (on a model-sized print, 0.3 to 0.6 mm wide and 0.2 to 0.4 mm deep; on resin they can
be finer). Make them follow the structure: along and across the hull at frame intervals, round
hatches, round raised plates. Batch every panel-line cutter of a surface into one `cut`.

**Edges catch light.** Real machined and moulded parts have softened edges. A small chamfer
(0.2 to 0.5 mm at model scale) on exposed edges makes parts read as real; perfectly sharp edges
look like computer graphics. Chamfers also print better than sharp edges.

### 5. Finish and prepare for printing

- Join everything into one solid per printed part (`expect(part, solids=1)`).
- Check sizes against the minimum feature sizes of the process (below).
- Split into kit parts if needed, with alignment keys (below).
- Orient each part for the best visible surfaces; `place_on_bed` last.

## Building models in OpenFusion: the toolkit

| Form | Build it with |
|---|---|
| Faceted hull, armour body, fuselage with crisp edges | ruled `loft` through polygon stations; chamfer the long edges |
| Smooth hull, nacelle, pod | smooth `loft`, `revolve`, `shapes.capsule` |
| Superstructure tiers | stacked `box`es, each sunk into the one below, chamfered |
| Armour plates and panels | thin boxes or extruded profiles joined proud by 0.5 to 1.5 mm |
| Trenches, bays, recessed panels | box cutters, then inserts joined into the recess |
| Engine bells, thrusters | `revolve` of the half outline, or `cone` with a `torus` lip |
| Turrets | `cylinder` base, `box` housing with chamfers, `cylinder` barrels; one module, many calls |
| Pipes, conduits, cables | `sweep` along a polyline profile; `cylinder` segments for straight runs |
| Vents and grilles | a recess cut, then a `pattern_rect` of slats joined in it |
| Rows of windows | a `pattern_rect` of tiny box cutters, batched in one cut |
| Radiators and fins | `pattern_rect` of thin boxes |
| Antennas and masts | thin cylinders and cones (thicken for printing), small spheres for tips |
| Domes, sensor blisters | `shapes.dome`, `sphere` sunk into the surface |
| Spires, finials | `polygon` shaft, `cone` needle, `sphere` finial, `shapes.pyramid` |
| Emblems and lettering | `shapes.star`, `text` embossed or engraved |
| Greebles | small boxes, cylinders and polygons from a few parameterised detail modules |

## Techniques in code

Stepped tiers, plating, a band of windows and batched panel lines on one block. Each technique
is a few lines; the point is the pattern, not the part:

```python
from openfusion import *

block = box(length=60, width=30, height=12, origin="center_xy")
# stepped tiers: each smaller, set back, sunk 0.2 into the one below
below = block
for l, w, h, dx in [(40, 22, 7, -6), (24, 16, 6, -10)]:
    tier = box(length=l, width=w, height=h + 0.2, origin="center_xy", at=below.anchor("+Z").offset(x=dx, z=-0.2))
    join(block, [tier])
    below = tier                    # (a joined tier's design anchors still work)
# plating: a thin plate proud of the side face
plate = box(length=30, width=8, height=0.8 + 0.2, origin="center_xy",
            at=block.anchor("-Y").offset(x=8, y=-1, z=-0.2))
join(block, [plate])
# a band of windows: tiny cutters, patterned, cut in one step
win = box(length=1.2, width=1.5, height=1.0, origin="center", at=block.anchor("+Y").offset(x=-22, y=2))
cut(block, [pattern_rect(win, x=(12, 3.5), frame="world")])
# panel lines across the top: thin grooves, batched
groove = box(length=0.5, width=32, height=0.8, origin="center", at=block.anchor("+Z").offset(x=20))
cut(block, [pattern_rect(groove, x=(3, 4), frame="world")])
chamfer(block, edges=block.edges(along="X").max("Z"), d=0.4)
expect(block, solids=1)
```

A detail module that is a cutter plus an insert (a vent), placed on any face. The module
returns both; the cut and the join happen outside it, in that order:

```python
from openfusion import *

def vent(w=12.0, h=6.0, depth=1.0, slats=5):
    """A recessed vent: its face on the XY plane, depth going down -Z."""
    recess = box(length=w, width=h, height=-(depth + 0.5), origin="center_xy", at=world.point(0, 0, 0.5))
    slat = box(length=0.6, width=h - 0.4, height=depth - 0.2 + 0.1, origin="center_xy",
               at=world.point(-w / 2 + w / (slats + 1), 0, -depth - 0.05))
    grille = pattern_rect(slat, x=(slats, w / (slats + 1)), frame="world")
    frame = box(length=w + 1.2, width=h + 1.2, height=0.6, origin="center_xy", at=world.point(0, 0, -0.2))
    cut(frame, [box(length=w, width=h, height=2, origin="center", at=world.point(0, 0, 0))])
    return {"cutter": recess, "insert": grille, "frame": frame}

hull = box(length=80, width=30, height=16, origin="center_xy")
v = component(vent, w=14, at=hull.anchor("+Z").offset(x=20))
cut(hull, [v.cutter])                          # the recess first...
join(hull, [v.insert, v.frame])                # ...then what sits in and around it
expect(hull, solids=1)
```

## Detail modules: your parts box

Scratch-builders keep a box of spare parts; you keep a set of small, parameterised functions.
Write each once, test it on its own, then call it everywhere it belongs at different sizes:
a vent, a hatch, an access panel, a turret, an engine, a sensor dish, an antenna, a radiator, a
pipe run, a docking clamp, a window band, a light. Give each a `scale` or size argument and
build it at the origin with its mount face on the XY plane, so it can be placed on any face of
any part with `component(fn, ..., at=face_anchor)`. Many details are a cutter plus an insert:
return both and do the cut, then the join, outside the module.

Because they are functions, families come for free: the same turret at three sizes, the same
vent with four or eight slats, all reading as parts of one design.

## Symmetry, repetition and variation

- Build the starboard side's detail on a carrier, `mirror` it to port, join both (see
  `placement.md`).
- Use patterns for truly identical repeats (window rows, ribs, fins); use loops when repeated
  parts vary (turrets of different sizes, towers of different heights).
- Introduce controlled variation (`random.Random(seed)`) for clutter, so it does not look
  copy-pasted, but keep the seed fixed so the model is the same every build.

## Scale and minimum detail for printed models

What survives printing at the model's size:

| Detail | FDM, 0.4 mm nozzle | Resin (MSLA/SLA) |
|---|---|---|
| Free-standing pin, antenna | 1.5 to 2 mm diameter (fragile below) | 0.6 to 0.8 mm |
| Raised detail | 0.4 mm proud, 0.5 mm wide | 0.1 to 0.2 mm |
| Engraved panel line | 0.4 to 0.6 mm wide, 0.3 mm deep | 0.15 to 0.3 mm wide and deep |
| Wall of a hollow part | 1.2 mm | 1 to 2 mm (thinner warps) |
| Gap that must stay open | 0.4 mm | 0.4 mm |

Choose the model's overall size with these in mind: a ship 150 mm long cannot carry 0.1 mm
window detail on an FDM printer. Scale the detail modules from a parameter so the whole model
can be built at a different size consistently. Thicken fragile parts (antennas, guns, masts)
past the minimum or print them separately and pin them on.

## Making a model kit: splitting and keys

Large models print better in pieces, and pieces paint better:

- Split along natural seams (a hull halved along the waterline or the centre plane, the
  superstructure separate, engines separate) with `split` or by building those parts as
  separate bodies from the start.
- Lay each piece on a flat face; put supports on faces nobody will see.
- Add alignment features: pins in holes with 0.2 to 0.5 mm clearance, square or D-shaped so they
  cannot rotate, or keys (a boss on one side, a matching recess with clearance on the other).
- For resin, hollow large parts and add drain holes of 2.5 mm or more where they will be hidden.
- Check each piece fits the printer: `expect(piece, fits_in=(bed_x, bed_y, bed_z))`.

## Model-making checklist

- [ ] A written description: primary masses, shape language, symmetry, repeated features with
      counts, scale.
- [ ] A blockout whose silhouettes match the references from every reference view.
- [ ] A parts tree; modules for each secondary form, developed on their own.
- [ ] Detail distributed with hierarchy, rest areas and clusters, placed where function implies.
- [ ] Scale cues sized from the model's scale.
- [ ] Edges softened with small chamfers.
- [ ] One solid per printed part; minimum detail sizes respected; kit split with keys if large.
- [ ] Final renders from the reference views compared side by side with the references.
