# The core philosophy: a model is a program that describes intent

Read this first if you have never built in OpenFusion, and again whenever a model starts
fighting you. Almost every failure an agent has in this system traces back to forgetting one
of the ideas below.

## 1. A script is a recipe, not a picture

An OpenFusion part is a Python script (`.ofs`). Running it does not draw anything. Each call
(`box(...)`, `fillet(...)`, `join(...)`) records a **step** on a timeline; the engine then
builds the steps in order, each one against the model exactly as the steps before it left it.

That has consequences you should lean on:

- **Order is meaning.** A hole drilled before a fillet and the same hole drilled after it are
  different recipes and can give different shapes. Write steps in the order a machinist or a
  model maker would make them: rough mass first, then the big cuts, then the details, then the
  finishing (fillets, chamfers, lettering), then print orientation.
- **Nothing is "selected".** There is no cursor, no current object, no implicit "the face I just
  made". Every step names what it acts on, through a reference that is looked up when the step
  runs. That is what makes the model rebuild correctly when a number changes.
- **The script is the source of truth.** The modeling app edits the same file, character by
  character, and the script you write opens there as a timeline. Write it so a person could
  read it top to bottom and understand the part.
- **Edits are cheap, rebuilds are cached.** The engine remembers every step it built; change a
  number near the end and only the end is rebuilt. Iterate in small increments.

## 2. Describe relationships, not coordinates

The single biggest difference between a robust model and a fragile one is whether positions
are written as numbers in space or as relationships between parts.

```python
# fragile: correct only for these exact sizes
post = cylinder(r=5, h=20, at=world.point(30, 20, 4))

# robust: says what is meant, survives any change to the plate
post = cylinder(r=5, h=20, at=plate.anchor("+Z").offset(x=-10))
```

Both build the same thing today. Change the plate's thickness and only the second still puts
the post on the plate. Every anchor-based position carries **design intent**: "on top of the
plate, 10 mm in from its centre". Coordinates carry none.

Professional CAD calls this design intent; research on language models writing CAD finds the
same thing from the other side: models produce code that runs and renders plausibly but is
dimensionally or positionally wrong, and the errors cluster where positions were computed by
hand instead of stated as relationships. Let the engine do the arithmetic.

Use world coordinates for exactly two things: the first body of a model (often at the origin),
and true world facts (the print bed, a symmetry plane, a lines-plan station at x = 120).

## 3. Anchors are the interfaces of a model

An **anchor** is a frame: an origin and three axes, with Z pointing out of a face or along a
part's build direction. Every primitive comes with named design anchors (`"+Z"`, `"center"`,
`"-X+Z"`...), every face has an anchor at its centre, faces have named points (corners, edge
midpoints, hole centres), and you can name your own with `set_anchor`.

Think of anchors the way an engineer thinks of datums and mating features: the places where
parts meet. A good model is a set of parts that each expose a few meaningful anchors ("mount",
"tip", "nozzle", "deck_fwd") and an assembly that connects them. When you design a part, ask:
**where will other things attach to this, and in which direction do they face?** Then give
those places names.

Two kinds of anchors, and when each is right:

| | Design anchor `body.anchor("+Z")` | Face anchor `body.face("+Z").anchor()` |
|---|---|---|
| Comes from | the step's parameters (the box's size) | the actual face as it is now |
| Moves when you cut a hole in the face? | never | yes: the face's centre shifts |
| Use it for | positioning, almost always | mounting on a face whose shape is the point (a sloped hull side) |

Prefer design anchors. A real failure seen while writing these docs: four holes placed with
`plate.face("+Z").anchor().offset(...)` drifted by up to 0.16 mm, because each hole cut moved
the face's centre before the next hole was placed. `plate.anchor("+Z")` does not move.

## 4. Names come from causes, so they can be trusted

Every face carries a name derived from what made it: a box's top is `+Z`; the wall a tool cut
is `cavity.-Z`; a fillet face is `fillet1(+X+Z)`; a piece of a split face is named by the tool
faces that border it, `+Z[slot.-X]`. Names survive parameter changes and steps added earlier.

The rule that follows: **never guess a name.** Read names from `openfusion inspect`, or pick
geometry by rule with a query (`case.faces(facing="+Z").max("Z")`). If a name disappears (a
fillet consumed the corner you referred to), the step fails and lists the names that exist
now. Nothing is silently remapped. See `naming.md`.

## 5. Parameters are the part's real interface

Every size a person might want to change goes in a parameter table at the top:

```python
from openfusion import *

params({
    "length": 120 * mm,   # overall length
    "wall":   2.0 * mm,   # printed wall: 5 perimeters of a 0.4 mm nozzle
    "fit":    0.25 * mm,  # clearance between parts that slide together
})

shell_body = box(length=P.length, width=0.4 * P.length, height=30, origin="center_xy")
```

Then **derive** everything else: inner sizes from outer sizes and walls, counts from lengths
(`n = max(2, int(P.length / 18))`), positions from anchors. A number written twice is a bug
waiting for the next edit. A model is finished when it builds at the smallest and largest
sensible values of its main parameters, not just at one.

## 6. Build in stages and verify every stage

You cannot see the model while you write it. Work in a loop:

1. Write one stage (five to twenty lines: a mass, a cut, a set of holes).
2. `openfusion build part.ofs --quiet`: zero errors, every warning understood.
3. `openfusion inspect part.ofs --body <what changed>`: read the new names and sizes.
4. Check it: a render from the views that matter, the numbers in `inspect`, or a check step
   (`expect`, `clearance`, `min_wall`) written into the script.
5. Only then write the next stage.

Agents fail most often by writing three hundred lines, building once, and drowning in
cascading errors whose first cause is line 12. A stage that fails is cheap to fix when it is
ten lines. Studies of language models doing CAD find that feedback from execution helps, but
that "it ran" is not "it is right": write down what the part must be (sizes, fits, one solid)
as check steps, so the build itself tells you when it is wrong. See `verification.md`.

## 7. Big things are small things, composed

A starship, a robot, a building or an enclosure with forty features is not harder than a
bracket; it is more brackets. Because a model is code:

- a **module** is a Python function that builds one part around the origin and names its
  interfaces with anchors;
- you write and test each module on its own, at the origin, with its own little test harness;
- the final model is one file that calls the modules, connects them anchor to anchor with
  `place`, and joins them.

There is no assembly environment to fight and no limit on size; there is just code that calls
code. `modular-builds.md` is the full method, and it is the most important page for any model
with more than one part.

## 8. Prefer the simplest operation that says what you mean

OpenFusion has primitives (boxes, cylinders, cones, spheres, tori, polygons, coils, gears), a
shape library (`shapes.slot`, `shapes.capsule`...), profiles and sketches, and the operations
that make solids from them (extrude, revolve, loft, sweep). There is usually more than one way
to build a form. Choose by intent:

- A turned part (a knob, a bottle, a nozzle, an engine bell) is a **revolve** of its half
  outline, not a stack of cones.
- A shape that changes cross-section along its length (a hull, a fuselage, a nacelle, a
  transition duct) is a **loft** through stations, not a pile of boxes.
- A constant cross-section run along a path (a pipe, a rail, a cable) is a **sweep**.
- A plate with an outline is a **profile or sketch, extruded**.
- A housing is a **box, shelled**, not five boxes glued together.
- A row or ring of identical things is a **pattern**, not a loop of copies, when they are the
  same body; a loop when each one differs.

The simpler the recipe, the more robust it is and the better it reads.

## 9. The kernel is exact, so tell it the truth

OpenFusion builds exact solids (B-rep, the same kind of geometry professional CAD uses), not
meshes. That is why fillets, shells, holes and threads work, and why exported STEP files open
in any CAD program. It also means the kernel is literal:

- Two faces that exactly coincide confuse booleans. Cutters should **overshoot** the faces they
  cut through by 0.5 mm or more; parts that should fuse should **overlap** by 0.1 to 0.5 mm, not
  merely touch.
- A fillet radius must fit the faces it rounds.
- A part made of pieces that do not overlap is several solids, not one; `expect(part, solids=1)`
  catches that.

These are not workarounds; they are how you say "through" and "fused" precisely.

## 10. Two kinds of work, one engine

OpenFusion is used for two different crafts, and the right habits differ:

- **Engineering** (brackets, enclosures, mechanisms, jigs): every dimension is a requirement,
  fits and tolerances matter to a tenth of a millimetre, strength depends on print orientation,
  and checks are written for the numbers in the spec. See `engineering.md`.
- **Model making** (scale models, sci-fi ships, props, terrain): proportion, silhouette and the
  distribution of detail matter more than any single dimension; the work goes from big masses
  to small detail; the reference images are the spec. See `model-making.md` and, when you are
  replicating something from pictures, `reference-replicas.md`.

Many projects mix both (a prop with a battery bay, a model kit with alignment pins). Use the
habits of each where they apply.
