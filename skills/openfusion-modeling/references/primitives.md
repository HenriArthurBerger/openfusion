# Primitives and the shape library: what exists and why

A primitive is a solid made in one step from a few numbers. Each one exists because a family
of real forms is naturally described that way, and each comes with named faces and design
anchors so you can build on it without measuring. This page explains every one, when to reach
for it, and the frame it is built in. Exact parameters are in `api.md`.

## The frame every primitive shares

Every primitive is built in its own right-handed frame, then placed with `at=` (an anchor) and
turned with `spin=` (degrees about the anchor's Z):

- **Local Z is the build direction**: up for a box, along the axis for a cylinder or cone.
- **Angle 0 is local +X**; angles grow counterclockwise about +Z (right-hand rule).
- A **negative height** (`height`, `h`, `pitch`) builds the other way, along -Z: exactly what you
  want for a cutter that grows down into the face it sits on.
- `role="reference"` makes a ghost: placeable and snappable, never printed or used in booleans
  unless named as a tool. Good for skeletons and construction aids.

Placed on a face anchor, local Z points out of the face, so "height" grows away from the
surface. That one rule lets you put anything on any face, including sloped ones.

## Box: the default mass

`box(length, width, height, origin="corner" | "center" | "center_xy")`

- **Faces**: `+X -X +Y -Y +Z -Z` by outward normal.
- **Design anchors**: `center`, every face (`"+Z"`), every edge (`"+X+Z"`), every corner
  (`"+-+"` = +X, -Y, +Z).
- **Origin**: `"corner"` puts the box's corner on the anchor (the box grows into +X, +Y, +Z);
  `"center_xy"` centres the footprint and sits the box on the anchor (the usual choice for a
  part on a bed or a feature on a face); `"center"` centres it in all three directions (the
  usual choice for a cutter that must straddle something).

Why it matters: most engineered parts and most hard-surface models start as boxes. A plate, a
housing blank, a hull block, a pocket cutter, a panel, a rib, a slot cutter, a greeble: all
boxes. Its 26 design anchors make it the most precisely placeable thing in the system.

## Cylinder and cone: anything round on an axis

`cylinder(r, h)`, `cone(r1, r2, h)` (r1 at the base, r2 at the top; either may be 0)

- **Faces**: `+Z`, `-Z`, `side`.
- **Anchors**: `axis`, `center`, `+Z`, `-Z`, `side(angle=, z=)` (a point on the surface, Z out),
  `rim+Z(angle=)`, `rim-Z(angle=)`.

Use them for posts, pins, bosses, shafts, bores (as cutters), wheels, tanks, engine bells
(cone), countersinks and tapered plugs. `side(angle=90, z=5)` gives you a frame on the curved
surface for mounting things radially, such as a nozzle on a tank.

## Sphere and torus

`sphere(r)`: faces `surface`; anchors `center`, `+Z`, `-Z`, `surface(lon=, lat=)`.
`torus(R, r)`: faces `surface`; anchors `center`, `tube(theta=)`, `surface(theta=, phi=)`.

Spheres are domes, ball joints, fuel tanks, sensor pods, finials and the ends of capsules.
A torus is a ring, a gasket, a handle, a pipe bend's outer form, a raised band round a tower.
Most domes are easier as `shapes.dome` (a spherical cap with a flat base) or a revolve.

## Polygon: regular prisms

`polygon(n, h, r=)` (circumradius: vertex `v0` at angle 0) or `polygon(n, h, a=)` (apothem:
the middle of side `s0` at angle 0)

- **Faces**: `+Z`, `-Z`, `s0` ... `s{n-1}`.
- **Anchors**: each side's middle `s{i}` (Z out), bottom vertices `v0`..., top vertices
  `v0+Z`...

Hex nuts and nut traps (`n=6, a=` half the wrench size), octagonal towers, faceted columns,
hex bosses. Use the apothem form when the size across the flats is what matters.

## Coil: helices and threads

`coil(R, turns, pitch, size, section="circle" | "square" | "iso" | "acme" | "trapezoidal" | "buttress")`

A section swept round a helix. Springs, spiral ramps, decorative twists and, with the thread
sections, modelled screw threads on custom diameters. For ordinary metric threads use
`hole(..., size="M8", fit="tapped")` and `thread(face, size=)` instead; they size everything
from ISO tables.

## Gear: involute gears

`gear(module, teeth, thickness, pressure_angle=20, backlash=0, bore=0, helix=0,
herringbone=False, internal=False, rim=None)`

True involute spur, helical, herringbone and internal (ring) gears. Two gears mesh when they
share module and pressure angle and their centres are `module × (teeth1 + teeth2) / 2` apart;
turn one by half a tooth (`spin=180 / teeth`) so a tooth faces a gap. Give printed gears 0.1
to 0.2 mm of backlash. Faces `+Z`, `-Z`, `teeth#k`, `bore` or `rim`; anchors `center`, `+Z`,
`-Z`, `pitch` (on the pitch circle at tooth 0).

## The shape library (`shapes.*`)

Ready-made parametric shapes, each sized by **one main dimension** with the rest worked out
from it unless you give them. They exist because a model maker or engineer reaches for the
same forms constantly, and building each by hand costs steps and invites mistakes. The sizes a
shape chose are recorded on the body; `openfusion inspect` prints them as `sizes:`.

| Shape | Main size | Typical uses |
|---|---|---|
| `shapes.star(d)` | tip diameter | badges, emblems, knobs with points, decorative inlays |
| `shapes.slot(length)` | end to end | slotted holes (as a cutter), stadium plates, belt slots |
| `shapes.rounded_rect(length)` | length | plates, lids, pads, panels with soft corners |
| `shapes.keyhole(d)` | head diameter | hanging slots on the back of things (as a cutter) |
| `shapes.cross(size)` | span | plus-shaped bosses, alignment keys, markings |
| `shapes.angle(leg)` | leg length | L-section stock: brackets, frames, edge trim |
| `shapes.channel(width)` | width | U-section stock: rails, gutters, cable trays |
| `shapes.i_beam(height)` | height | structural members, girders on models and dioramas |
| `shapes.tube(d)` | outer diameter | pipes, sleeves, spacers, barrels |
| `shapes.capsule(d)` | diameter | pills, pods, tanks, rounded standoffs |
| `shapes.dome(d)` | base diameter | domes, caps, blisters, sensor housings |
| `shapes.bottle(h)` | height | bottles, flasks, nose shapes, thruster housings |
| `shapes.pyramid(base)` | width across flats | pyramids, frustums (`top=0.5`), spires, feet |
| `shapes.wedge(length)` | length | ramps, door stops, armour plates, gussets |

All of them take `at=`, `spin=` and `role=`, sit centred on their anchor with the base on its
plane, grow up local Z, and accept a negative `h` to grow into a face. Their faces are named
after their parts (`star`: `tip0_a`, `tip0_b`...; `bottle`: `body`, `shoulder`, `neck`;
`wedge`: `slope`) and each has design anchors for its features (`slot`: `end+X`, `end-X`;
`keyhole`: `head`, `end`). The entry for each shape in `api.md` lists all of them.

```python
from openfusion import *

plate = box(length=80, width=50, height=4, origin="center_xy")
slot_cut = shapes.slot(length=20, w=4.4, h=-6, at=plate.anchor("+Z").offset(z=1))
hanger = shapes.keyhole(d=9, h=-2.5, at=plate.anchor("-Z").offset(y=-12, z=0.01))
cut(plate, [slot_cut, hanger])
```

Note how the cutters use a negative height and start a little outside the face they cut, so
they overshoot it.

## 2D primitives: profiles, sketches and text

Not solids, but the starting point of most solids that are not boxes or cylinders:

- `profile(points=[...] | rect=(l, w) | r=, at=)`: a flat cross-section on an anchor's XY plane.
  The workhorse for extrude, revolve, loft and sweep. Its edges are named (`e0`, `e1`... for
  points; `-Y`, `+X`, `+Y`, `-X` for a rectangle; `rim` for a circle) and those names carry into
  the solid's faces.
- `sketch(at=, points={...}, curves={...}, constraints=[...])`: a constrained 2D drawing with
  lines, arcs, circles, splines, ellipses and gear outlines, solved for you; named curves name
  the faces of whatever is extruded from it.
- `text("label", size=, at=)`: lettering as flat faces; extrude it positive to emboss, negative
  to engrave.

`lofts-and-profiles.md` covers all of these in depth.

## Construction geometry

- `plane(at, offset=, angle=, about=)`, `plane(mid=(a, b))`, `plane(points=(p1, p2, p3))`,
  `plane(tangent=face, at=)`: a construction plane (a ghost). Its `origin` anchor goes anywhere
  an anchor does: sketch on it, split with it, mirror across it.
- `axis(edge | round face | anchor)`, `axis(points=(p1, p2))`: a construction axis for revolve,
  `pattern_circ` and `rotate`.
- Any primitive with `role="reference"` is a construction body: a skeleton box whose anchors
  define where the real parts go (see `modular-builds.md`).

## Imported parts

`import_file("part.step", at=, scale=)` brings in STEP (exact) or STL/3MF (meshes become
solids with flat areas merged). Use it for purchased components you must fit around (a motor,
a circuit board) or for a reference to model against. Imported meshes are faceted: curved
areas stay as many small flat faces.

## Choosing the right starting point

| You are making | Start from |
|---|---|
| Plate, housing, block, panel | `box` (then `shell` for a housing) |
| Plate with a non-rectangular outline | `profile(points=...)` or `sketch`, then `extrude` |
| Anything turned on a lathe | a half outline, `revolve` |
| A body whose cross-section changes along its length | `loft` through stations |
| Constant section along a path | `sweep` |
| Round posts, bores, pins | `cylinder` (bores as cutters with negative `h`) |
| Hex features | `polygon(6, h, a=)` |
| Common stock shapes and features | the shape library |
| Gears, threads, holes for screws | `gear`, `thread`, `hole(size=)` |
