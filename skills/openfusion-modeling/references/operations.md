# Primitives and operations

## Primitive frames and names

Every primitive is built in its own right-handed frame: local Z is the build direction,
angle 0 is local +X, and angles grow counterclockwise about +Z.

| Primitive | Faces | Design anchors (besides `origin`) |
|---|---|---|
| `box(length, width, height, origin="corner"/"center"/"center_xy")` | `+X -X +Y -Y +Z -Z` | `center`, each face, each edge (`+X+Z`), each vertex (`+-+`) |
| `cylinder(r, h)`, `cone(r1, r2, h)` | `+Z`, `-Z`, `side` | `axis`, `center`, `+Z`, `-Z`, `side(angle=, z=)`, `rim+Z(angle=)`, `rim-Z(angle=)` |
| `sphere(r)` | `surface` | `center`, `+Z`, `-Z`, `surface(lon=, lat=)` |
| `torus(R, r)` | `surface` | `center`, `tube(theta=)`, `surface(theta=, phi=)` |
| `polygon(n, h, r=)` (circumradius) or `(n, h, a=)` (apothem) | `+Z`, `-Z`, `s0`...`s{n-1}` | `v0`... (bottom ring), `v0+Z`... (top), each side `s{i}` |
| `coil(R, turns, pitch, size, section="circle"/"square", hand="right")` | `start`, `end`, `surface` (or `outer inner top bottom`) | `axis`, `start`, `end`, `path(t=)` |
| `gear(module, teeth, thickness, bore=, helix=, internal=, rim=, backlash=)` | `+Z`, `-Z`, `teeth#k`, `bore`, `rim` | `+Z`, `-Z`, `center`, `pitch` |

A negative height (`height`, `h`, `pitch`) builds the other way. All primitives take `at=`,
`spin=` and `role="reference"` (a ghost for placement only, never printed).

## Operations

| Call | Notes |
|---|---|
| `join / cut / intersect(target, tools=[...], keep_tools=False)` | The target keeps its identity and names. Tools can be bodies or pattern groups. `keep_tools="reference"` turns them into ghosts |
| `fillet(body, edges=[...], r=)`, `chamfer(body, edges=[...], d=, d2=None)` | Edges as names (`"+X+Z"`) or refs. Radius must be smaller than the faces it rounds |
| `extrude(face_or_sketch, distance, op="join"/"cut"/"new", target=None, symmetric=False)` | Push or pull a flat face along its normal; negative goes into the part. A sketch on a body's face joins into that body (or cuts with `op="cut"`) |
| `hole(at, d=, depth=None, size="M3", fit="clearance"/"close"/"loose"/"tap_drill"/"tapped", head=None/"counterbore"/"countersink", tip=0, allowance=0, body=None)` | Drills down the position's -Z, so pass a point **on the face** (a face point or `face.anchor().offset(..)`). `at` can be a list. `depth=None` goes through. Faces `<hole>.wall`, `.bottom`, `.cb_wall`, `.cb_floor`, `.countersink`, `.thread` |
| `thread(face, size=None, length=None, allowance=0, hand="right")` | Modelled ISO thread on a shaft or hole wall; 0.2 to 0.4 mm allowance for FDM. Shell before threading |
| `shell(body, thickness, faces=None, direction="inside")` | Hollow; `faces` are left open. Inner walls are `<step>.inner(<face>)` |
| `pattern_rect(body, x=(n, spacing), y=(n, spacing), frame="local"/"world", along=anchor or edge)` | Returns a group: `g[0]` is the seed, `g[1]`... the copies (bodies `g_1`...). Pass the group as tools. The default axes are **the seed body's own**, which for a placed or extruded part are rarely what you think: use `along=face.anchor().level()` to run copies along a surface (they follow its slope), or `frame="world"` |
| `pattern_circ(body, count, axis=anchor/edge/round face, angle=360)` | Copies about an axis |
| `mirror(body, plane="YZ"/"XZ"/"XY" or anchor)` | A mirrored copy |
| `rotate(body, angle, about=anchor, axis="Z", frame="local")`, `scale(body, factor, about=)` | |
| `split(body, plane=)` | The body keeps the part behind the plane; the part in front becomes a new body |
| `draft(body, faces=[...], angle, plane)` | Tilt faces from a pull plane |
| `revolve(profile, axis="Y", angle=360, op="new")`, `loft(sections=[...], ruled=False)`, `sweep(profile, path)` | Profiles come from `profile(...)` or `sketch(...)` |
| `profile(points=[(x, y), ...] / rect=(l, w) / r=, at=, closed=True)` | A flat cross-section on an anchor's XY plane |
| `sketch(at=, points={...}, curves={...}, constraints=[...])` | A constrained 2D sketch; see below |
| `text("label", size=5, at=, bold=False, halign=, valign=)` | Then `extrude(t, 0.6)` embosses it, `extrude(t, -0.6)` engraves it |
| `plane(at, offset=, angle=, about=)`, `plane(mid=(a, b))`, `plane(points=(p1, p2, p3))`, `plane(tangent=face, at=)`, `axis(edge/face/anchor)` | Construction ghosts; their `origin` anchor goes anywhere an anchor does |
| `set_anchor(body, "name", at=ref)` | Give a point a design-anchor name from this step on (good for reuse) |
| `place_on_bed(body, face="-Z")` | Print orientation: that face down at the origin. Do it last |
| `import_file("part.step", at=, scale=)` | STEP comes in exact; STL/3MF become solids with flat faces merged |

## Shape library

`shapes.<name>(main size, ...)`: ready-made shapes, the other sizes worked out from the main
one unless given. All take `at=`, `spin=`, `role=`; a negative `h` grows into the face under
them. Faces, anchors and every parameter are in `api.md` under "Shape library".

| Group | Shapes |
|---|---|
| Outlines (extruded) | `star(d)`, `slot(length)`, `rounded_rect(length)`, `keyhole(d)`, `cross(size)` |
| Sections (extruded along Z) | `angle(leg)`, `channel(width)`, `i_beam(height)`, `tube(d)` |
| Revolved | `capsule(d)`, `dome(d)`, `bottle(h)` |
| Tapered | `pyramid(base, sides=4, top=0)`, `wedge(length)` |

## Picking faces and edges by rule

| Call | Picks |
|---|---|
| `b.faces(type=, facing=, named=)` | faces by surface type (`"plane"`, `"cylinder"`...), flat faces facing a direction (`"+Z"`, `"Z"` either way, `(x, y, z)`), or a name pattern (`"fillet1(*"`) |
| `b.edges(type=, along=, convex=, named=)` | edges by type (`"line"`, `"circle"`, `"curve"`), straight ones along a direction, outside (`convex=True`) or inside corners (`False`), or a name pattern; `b.edges("+Z", along="X")` on one face |
| `.max("Z")`, `.min("Z")` | those furthest along / least far along an axis |
| `.largest()`, `.smallest()` / `.longest()`, `.shortest()` | by area / by length (ties: all of them) |
| `.nearest(anchor)` | those closest to a point |
| `.one()` | exactly one, or the step fails listing what there is |
| `a \| b`, `a - b` | together / without |

Directions are the body's own unless `frame="world"`; `angle=` is the tolerance (degrees,
default 1). Queries are resolved when the step runs, so they follow parameter changes, and a
query that finds nothing is an error naming what the body has.

## Checks

| Call | Fails when |
|---|---|
| `expect(body, solids=1, size=(x, y, z), fits_in=(x, y, z), volume=, area=, tol=0.05)` | the body isn't that (None skips a value; volume and area are a number ±1% or (low, high)) |
| `clearance(a, b, min=0.0, max=None)` | the gap between a and b is out of range, or they overlap |
| `no_interference([a, b, ...], tol=0.001)` | two of them share material |
| `min_wall(body, thickness, allow=0.5)` | a wall is thinner (names the faces and the thinnest spot) |
| `max_overhang(body, angle=45, max_area=1.0)` | surfaces lean out more than `angle` from vertical (as the body sits) |

All take `warn=True` to warn instead. A passing check reports what it measured.

## Sketches

```python
s = sketch(at=plate.anchor("+Z"),
    points={"a": (0, 0), "b": (40, 0), "c": (40, 20), "d": (0, 20), "o": (20, 10)},
    curves={"bottom": ("line", "a", "b"), "right": ("line", "b", "c"),
            "top": ("line", "c", "d"), "left": ("line", "d", "a"),
            "hole": ("circle", "o", 4)},
    constraints=[("horizontal", "bottom"), ("vertical", "left"), ("length", "bottom", P.l),
                 ("diameter", "hole", 8)])
lug = extrude(s, 5)          # the outline with its hole; side faces are lug.side(<curve>)
```

- Curves: `("line", p, q)`, `("circle", centre, r)`, `("arc", centre, start, end)` (counterclockwise),
  `("ellipse", c, rx, ry[, angle])`, `("spline", p1, p2, ...)`, `("parametric", "x(t)", "y(t)", t0, t1)`,
  `("gear", c, module, teeth)`, `("rack", p, q, module)`. Add `"construction"` last for a guide.
- Curve ends and centres are points too: `"bottom.start"`, `"hole.center"`.
- Constraints: `coincident`, `on`, `midpoint`, `horizontal`, `vertical`, `parallel`, `perpendicular`,
  `collinear`, `tangent`, `equal`, `concentric`, `symmetric`, `fix`; dimensions `length`, `distance`,
  `hdistance`, `vdistance`, `radius`, `diameter`, `angle`, `x`, `y`.
- Regions are named by their bounding curves joined with `+` (`s.face("hole")`); `s.face("profile")`
  is everything inside an odd number of loops.
