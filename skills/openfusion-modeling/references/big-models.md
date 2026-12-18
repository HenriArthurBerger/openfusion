# Big models: components, assembly and detail

A ship, a robot or a building is too big for one flat script. Break it into **components**:
Python functions that each build one part around the origin, called with `component()`, which
names every step inside after the call and places the result. `examples/battleship.ofs` (about
550 steps, one sound solid) and `examples/frigate.ofs` (135 steps) are built this way. Read one
before starting a big model.

## The component contract

```python
def engine(r=5, length=14):
    collar = cylinder(r=1.15 * r, h=3)
    bell = cone(r1=0.75 * r, r2=r, h=length, at=collar.anchor("+Z").offset(z=-0.2))
    join(collar, tools=[bell])
    return collar

stern = hull.anchor("-X")                                     # a design anchor: Z out of the stern
main = component(engine, r=6.5, at=stern.offset(z=-0.5))      # sunk 0.5 into the hull
port = component(engine, r=4, at=stern.offset(x=-11, y=-3, z=-0.5))
ship = join(hull, tools=[main.collar, port.collar])
```

- **Build at the origin, Z away from the mount.** The function builds its part as if it were
  alone in the world: the mounting point at the origin, Z pointing away from what it mounts on,
  X along the part's "forward". Inside the function, `world.point(..)`, `world.anchor("XY")`
  and `frame="world"` patterns mean the component's own frame, because it is placed afterwards.
- **`at=` and `spin=`** put the component's origin on an anchor and turn it about Z. Mount on a
  `.level()`ed face anchor or a design anchor, and sink the part 0.2 to 0.5 mm into what it
  mounts on (`.offset(z=-0.3)` on a face anchor) so the join overlaps.
- **Names:** every step inside is `<component>/<its variable>` (`main/collar`, `main/bell`), an
  unassigned step is `main/join1`, the placement is `main/at`. The component's name is the
  variable it is assigned to, or `name="..."`, or the function name and a number in call order.
  Components nest: `ship/port/collar`.
- **Parts:** `main.collar`, `main["bell"]`, `main.parts`. Consumed tools' design anchors keep
  working: `hull_c.stern.anchor("-X")` mounts engines on a box that was joined away long ago.
- **A function can hand back several parts** as a dict, e.g. a cutter and what goes into the
  hole it cuts: `return {"recess": recess, "tracery": tracery}`, used as `rw.recess`, `rw.tracery`.
- **A component may only create and change its own bodies.** Joining it to the rest of the model
  happens outside it, after it is placed. (It says so if you forget.)
- Calls in a loop each need a `name=` (`name=f"spire{i}"`), or they are numbered in call order.
  Inside a function, steps made in a loop and not kept in a variable get automatic names
  (`box3`); that is fine for details nothing else refers to.

## Assembly recipes that work

**One side, then mirror.** Build the starboard detail of a flank (an armour belt with gun bays,
buttresses, windows and cannons) in that flank's frame: x along the hull, y up, Z out. Inside the
component, join everything onto one **carrier body** (the belt's slab, a keel plate): `mirror()`
copies one body, not a pattern group. Then:

```python
belt_s = component(broadside, 0.58 * P.L, 0.6 * P.depth, at=hull.anchor("-Y"))   # -Y anchor: x=+X, y=+Z, Z out
belt_p = mirror(belt_s.slab, plane="XZ")
```

**Which anchor frame you get** (box design anchors; face anchors after `.level()` behave the same
on vertical faces):

| Anchor | x | y | z (out) |
|---|---|---|---|
| `"-Y"` | +X | +Z | -Y | 
| `"+Y"` | -X | +Z | +Y |
| `"-X"` | -Y | +Z | -X |
| `"+Z"` | +X | +Y | +Z |
| `"-Z"` | +X | -Y | -Z |

On the -Y flank a part built "x forward, y up" lands upright: build on that side and mirror.

**Rows of things:** `pattern_rect(seed, x=(n, pitch), frame="world")` inside a component (its own
frame), or `along=face.anchor().level()` on the model. Derive counts from the parameters
(`n = max(3, int(0.4 * P.L / 18))`) so the row stays evenly filled when the size changes.

**Cut, then add.** When a detail has a recess and something inside it (a rose window's tracery,
a gun in a bay), cut the recess first, then join what goes in it, or the cut eats it.

**Cuts early, on small bodies; joins last, in one step.** A cut into a 500-step ship costs
seconds; the same cut into the bare hull costs milliseconds. Cut windows and bores into the
pieces before joining, then join every part to the hull in one or two big `join` steps at the
end. Watch the per-step milliseconds in `openfusion build` (without `--quiet`) for hot spots.

**Lofts for hulls.** A ruled loft through `profile(points=...)` sections (a chamfered-box
"octagon" per station) gives flat sides named `side(e<i>)#k`: edge i of the profile, span k.
Mount details on those faces with `ship.face("hull_c/prow.side(e6)#0").anchor().level()`.

## Detail vocabulary (all in examples/battleship.ofs)

Greebles and gothic detail are small components repeated many times:

- `lancet(w, h, depth)`: a pointed-arch window cutter (a box plus a cylinder), cut along -Z.
- `rose(r, spokes)`: a round recess and tracery (`pattern_circ` spokes, a torus rim).
- `spire(r, h)`: gabled base, `polygon` shaft, band, needle `cone`, finial `sphere`, aerial.
- `rib(H, t)`: a buttress with a chamfered slope and a pinnacle.
- `gun`, `battery`, `turret`: casemates and turrets from boxes, chamfers and cylinders.
- `vent`, `parapet`, `pylon`, `band`, `keel_panel`: housings, battlements, masts, armour rings.
- `wing(span, n)`: a fan of feathers, boxes turned with `world.anchor("XY").spin(a)` and
  pointed with two chamfers; `eagle_head(s)`: spheres and cones.

Scale comes from repetition at three sizes: big masses (hull, castle), medium repeats (bays,
buttresses, turrets), and fine clutter on everything (windows, ports, vents, pipes, spires).

## Checking a big model

- Write and check each component in a scratch file first: define it, call `component(fn)` at the
  origin, `build`, `inspect`, `render`. Then mount it.
- `inspect --at 'REF'` every mounting anchor you aren't sure of. `inspect --no-faces --no-edges`
  lists **every solid body**: at the end it should list only the finished model. A part made
  inside a component and never joined (a forgotten `mantlet`) shows up there and would be
  exported as a loose piece.
- `inspect --body <model> --no-faces --no-edges` should say one solid. Several pieces: the list
  of pieces gives each one's box, so you can see which part didn't reach the hull.
- Flex the main parameters (`--set L=180`, `--set L=320`) and check it is still one solid.
- For a nicer picture than `render`: `openfusion build model.ofs -o model.stl` (or `--each` with
  `--body` names for one file per part) and open it in any viewer or game engine.
