# Modular builds: how to make big, detailed models

**Read this before any model with more than one part.** A starship, a mech, a building, a
vehicle or a product with dozens of features is not built differently from a bracket. It is
built from many bracket-sized pieces, each made and checked on its own, then connected at
named points. Because an OpenFusion model is code, that is easy: a module is a function, an
assembly is a few calls, and the whole model is one file you can rebuild at any time.

Research on language models designing machines and CAD parts points the same way: describing
a design as a **tree of parts with explicit attachment points and orientations** gives far
more valid results than computing coordinates for everything at once, and most failures split
into **planning errors** (a missing part, wrong proportions) and **construction errors** (a
sound plan built with a wrong orientation or attachment). The method below attacks both: plan
the tree and the interfaces first, then build and check each piece in isolation.

## The method in seven steps

### 1. Decompose

Before writing code, write the parts tree as a short list, from the whole down to the pieces
you will actually model:

```text
ship
  hull (ruled loft through 6 stations, armour belt on each side)
  superstructure
    bridge tower (stacked boxes, chamfered; window band)
    sensor mast (cylinders, dishes)
  engine block
    main engine x3 (revolved bells on a housing)
  weapons
    turret x4 (one module, parameterised by size)
  surface detail (vents, panels, pipe runs, hatches: small generic modules)
```

For each module, note: what it is, its rough size (from the reference or the spec), which
parameters vary it, and **where and how it attaches**: the anchor it mounts by and the
direction it faces. The attachment list is the most important part of the plan.

### 2. Set up the skeleton

Top-down CAD (skeleton or master models) puts the few dimensions that position everything in
one place, and lets every part follow them. Do the same:

- a parameter table with the global sizes (overall length, beam, height, scale);
- the **core body** (often the hull or chassis) built first, because most modules mount on it;
- the **hardpoints**: named places where modules go, derived from the global sizes. Make them
  design anchors on the core with `set_anchor`, or ghost bodies (`role="reference"`) whose
  anchors you mount on, or simply well-named anchor expressions in variables.

```python
from openfusion import *

params({"L": 180 * mm, "B": 40 * mm, "H": 22 * mm})

core = box(length=P.L, width=P.B, height=P.H, origin="center_xy")
set_anchor(core, "bridge", at=core.anchor("+Z").offset(x=-0.25 * P.L, z=-0.3))
set_anchor(core, "stern", at=core.anchor("-X").offset(z=-0.3))
```

Change `L` and every hardpoint moves with it; every module mounted on a hardpoint follows.

### 3. Write each module as a function with a contract

A module is a Python function that builds one part **as if it were alone in the world**:

- its **mounting point at the origin**, with **Z pointing away** from what it mounts on (a
  tower grows up +Z from its base; an engine points its nozzle along +Z away from the stern);
- **X along the part's "forward"** (toward the bow, the front, the reading direction);
- every piece it makes **joined onto one carrier body** that it returns (or a dict of bodies);
- its **other interfaces named** with `set_anchor` on the carrier ("top", "tip", "nozzle"), so
  other modules can mount on it without knowing its internals;
- its sizes as **arguments with sensible defaults**, so one function makes small and large
  variants;
- it creates and changes **only its own bodies**. Joining it to the rest happens outside.

```python
def thruster(r=6.0, length=22.0):
    """An engine: housing at the origin, bell pointing along +Z."""
    housing = cylinder(r=r, h=0.45 * length)
    bell = cone(r1=0.7 * r, r2=1.15 * r, h=0.55 * length, at=housing.anchor("+Z").offset(z=-0.3))
    lip = torus(R=1.15 * r, r=0.6, at=bell.anchor("+Z"))
    join(housing, [bell, lip])
    set_anchor(housing, "nozzle", at=bell.anchor("+Z"))
    return housing
```

### 4. Develop and check each module on its own

Give every non-trivial module its own scratch file while you develop it: the function, one
call at the origin, a check or two, and nothing else. Build it, inspect it, render it from
the views that matter, and iterate until it is right. A module that is wrong on its own will
only be harder to diagnose once it is buried in a 400-step model.

```text
work/thruster.ofs    def thruster(...)  +  t = component(thruster)  +  expect(t.housing, solids=1)
work/turret.ofs      def turret(...)    +  a call at the origin     +  checks
work/hull.ofs        the core and its hardpoints
```

Render each module in isolation (`openfusion render work/turret.ofs -o turret.png --view iso
--view front --view top`) and compare with the reference before moving on. Keep these scratch
files: when a module needs changing later, change it there first.

### 5. Compile into one file

The finished model is **one `.ofs` file**: paste the finished module functions into it, in
order from the smallest helpers to the biggest assemblies, then the assembly section. One file
means one rebuild, one cache, one place to read; it opens in the app; nothing depends on
Python's import system (which caches modules and would keep serving an old version of a
helper file inside a long-running app or MCP worker).

A compiled file reads like this:

```text
"""What this model is."""
from openfusion import *

# --- parameters        global sizes
# --- detail modules    vent(), hatch(), pipe_run(): small, generic, reusable
# --- part modules      thruster(), turret(), bridge(): use the detail modules
# --- core              the hull or chassis, and its hardpoints
# --- assembly          components placed on hardpoints, one side then mirrored
# --- join              everything joined to the core, in as few steps as possible
# --- checks            one solid, overall size, anything the spec demands
```

### 6. Assemble anchor to anchor

Two ways to put a module where it belongs; both keep the module's own geometry untouched.

**`component(fn, ..., at=anchor, spin=)`** builds the module and moves its origin onto the
anchor. Use it when the module's mount is its origin (the contract above).

```python
from openfusion import *

def tower(w=14.0, h=12.0):
    base = box(length=w, width=0.8 * w, height=h, origin="center_xy")
    top = box(length=0.6 * w, width=0.5 * w, height=0.5 * h, origin="center_xy",
              at=base.anchor("+Z").offset(z=-0.2))
    join(base, [top])
    set_anchor(base, "mast", at=top.anchor("+Z"))
    return base

def thruster(r=6.0, length=22.0):
    housing = cylinder(r=r, h=0.45 * length)
    bell = cone(r1=0.7 * r, r2=1.15 * r, h=0.55 * length, at=housing.anchor("+Z").offset(z=-0.3))
    join(housing, [bell])
    return housing

params({"L": 180 * mm, "B": 40 * mm, "H": 22 * mm})
core = box(length=P.L, width=P.B, height=P.H, origin="center_xy")

bridge = component(tower, w=16, at=core.anchor("+Z").offset(x=-0.25 * P.L, z=-0.3))
mast = cylinder(r=1, h=15, at=bridge.base.anchor("mast").offset(z=-0.2))
main = component(thruster, r=7, at=core.anchor("-X").offset(z=-0.3))
side = [component(thruster, r=4, name=f"aux{i}", at=core.anchor("-X").offset(x=x, z=-0.3))
        for i, x in enumerate((-13, 13))]
join(core, [bridge.base, mast, main.housing] + [s.housing for s in side])
expect(core, solids=1)
```

**`place(module.part.anchor("mount"), onto=target_anchor, mode="mate", gap=-0.3)`** moves a
built module so one of its named interfaces lands on a target. Use it when the interface is
not the origin, or when you connect module to module ("the pod's mount onto the wing's tip").

```python
from openfusion import *

def wing(span=50.0, chord=24.0, t=3.0):
    w = box(length=chord, width=span, height=t, origin="center_xy")
    set_anchor(w, "root", at=w.anchor("-Y"))
    set_anchor(w, "tip", at=w.anchor("+Y"))
    return w

def pod(r=4.0, length=20.0):
    p = cylinder(r=r, h=length)
    set_anchor(p, "mount", at=p.anchor("-Z"))
    return p

fuselage = box(length=90, width=18, height=12, origin="center_xy")
w = component(wing)
place(w.w.anchor("root"), onto=fuselage.anchor("+Y"), gap=-0.3)
pd = component(pod)
place(pd.p.anchor("mount"), onto=w.w.anchor("tip"), gap=-0.3)
join(w.w, [pd.p])                       # the side's pieces onto one carrier...
other = mirror(w.w, plane="XZ")         # ...so the other side is one mirror
join(fuselage, [w.w, other])
expect(fuselage, solids=1)
```

The second example is the whole idea in miniature: build modules at the origin, connect named
interface to named interface, put one side on a carrier, mirror, join.

### 7. Verify the assembly

- `openfusion inspect model.ofs --no-faces --no-edges` lists every solid body. At the end it
  should list exactly the parts you mean to keep. A module piece that was never joined (a
  forgotten antenna) shows up here and would export as a loose part.
- `expect(model, solids=1)` (or one per printed part): several pieces means something does not
  reach what it mounts on; `inspect` lists each piece's box so you can see which.
- Render from the reference's views and compare (`reference-replicas.md`).
- Flex the global parameters (`--set L=150`, `--set L=240`): everything should follow.

## Components in detail

- **Names.** Every step inside is named `<component>/<its variable>` (`bridge/base`,
  `bridge/top`); unassigned steps are `bridge/join1`. The component's name is the variable it
  is assigned to, or `name="..."`, or the function name and a number in call order.
  Components nest: `ship/engines/main/housing`.
- **Parts.** `bridge.base`, `bridge["top"]`, `bridge.parts`; a function that returns a dict
  makes those its parts (`return {"cutter": c, "insert": i}`: `m.cutter`, `m.insert`).
- **Frames inside a component.** The function runs as if its origin were the world's: inside
  it, `world.point(...)`, `world.anchor("XY")` and `frame="world"` patterns refer to the
  component's own frame, because everything is moved by `at=` afterwards.
- **Loops of components** each need `name=` (`name=f"turret{i}"`) or they are numbered in call
  order, which changes names when you reorder.
- **Consumed bodies keep their design anchors.** `bridge.top.anchor("+Z")` still works after
  `top` was joined into `base`: handy for mounting the next thing.
- **A component may only create and change its own bodies.** If one needs to cut into the hull
  (a hangar bay), return the cutter as a part and do the cut outside: `cut(core, [bay.cutter])`.

## Designing good interfaces

- **One convention for the whole model.** For vehicles and ships: length along world X with the
  bow at +X, beam along Y, up along Z. Then `render --view front` is the side elevation and
  `--view top` the plan, the same views most references show.
- **Side-mounted modules: build on the -Y side, then mirror.** A box's `-Y` anchor has X along
  +X, Y up and Z out (toward -Y), so a module built "x forward, y up, z out of the hull" lands
  upright there. Mirror the carrier with `plane="XZ"` for the +Y side.
- **Mount on design anchors and hardpoints**, not on face centres that later cuts will move.
- **Sink every mount 0.1 to 0.5 mm** (`offset(z=-0.3)` on face anchors, `gap=-0.3` in `place`)
  so parts fuse into one solid.
- **Expose few, meaningful interfaces.** "mount", "top", "nozzle", "tip", "root", "deck_fwd":
  the names should say what attaches there.

## Detail modules: your own kitbash library

Model makers build detail from a box of spare parts; you build it from a set of small,
generic, parameterised functions written once and called many times: a vent (a recess with
slats), a hatch (a plate with a frame and a handle), a pipe run (a sweep along a polyline), an
access panel, an antenna, a sensor dish, a bollard, a light. Each takes a size and returns a
carrier; most also return a cutter when they sit in a recess.

- **Cut, then add.** When a detail has a recess and something in it (a grille in a vent, a gun
  in a bay), cut the recess into the target first, then join the insert; the other order lets
  the cut eat the insert.
- **Vary by parameters, not by copies.** One `vent(w, h, slats)` function used at three sizes
  reads as a family of parts, the way real machinery does.
- **Seed any randomness** (`random.Random(3)`) so placements are the same on every build.

## Assembly order and speed

Booleans cost time in proportion to the complexity of the bodies involved. A cut into a
500-step finished hull costs seconds; the same cut into the bare hull costs milliseconds.

- **Cut into small bodies early.** Cut windows, bores and recesses into a module's pieces before
  they are joined to anything big.
- **Join late, and join many at once.** `join(core, [a, b, c, d, ...])` with every module in one
  step is much faster than forty joins in a row, each against a bigger body.
- **Batch cutters.** One `cut(panel, [g1, g2, g3, ...])` or a pattern group as the tools.
- **Watch the timings.** `openfusion build model.ofs` (without `--quiet`) prints milliseconds per
  step: the slow ones show where to restructure. The cache means only steps after an edit
  rebuild, so a big model stays fast to iterate on.
- **Fillets and chamfers last**, on the module they belong to, before it is joined, so they work
  on simple geometry.

## Checklist for a big model

- [ ] A written parts tree with an attachment anchor and direction for each module.
- [ ] Global parameters and a core with named hardpoints.
- [ ] Every module a function obeying the contract, developed and checked on its own.
- [ ] One compiled file; modules pasted in order; assembly by `component(at=)` and `place`.
- [ ] One side built and mirrored for symmetric models.
- [ ] Joins batched at the end; `expect(..., solids=1)` passes; `inspect` lists only the parts
      you keep.
- [ ] Renders from the reference's views match the reference's proportions.
- [ ] The model still builds when the global parameters change.
