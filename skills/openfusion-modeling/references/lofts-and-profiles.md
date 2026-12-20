# Cross-sections: profiles, sketches, extrude, revolve, loft and sweep

Most forms that are not boxes and cylinders are best described by their cross-sections: an
outline pushed straight (extrude), spun round an axis (revolve), blended through a series of
stations (loft) or carried along a path (sweep). This page is about drawing those sections in
the right place and choosing and controlling the operation that turns them into solids.

Experienced code-CAD users give the same advice: **think in 2D first**. A clean cross-section
is easy to check and easy to change, and it turns into a robust solid; a form assembled from
many 3D booleans is slower to build and harder to fix.

## Where a section is drawn: planes and anchors

A profile or sketch lies in the **XY plane of the anchor it is drawn on** (default: the world
XY plane, the bed). Its local x and y are that anchor's X and Y, and its "up" (the direction an
extrude goes) is the anchor's Z. So choosing the anchor chooses the plane:

| `at=` | The section's x axis | its y axis | its normal (extrude direction) |
|---|---|---|---|
| default / `world.anchor("XY")` | world X | world Y | world +Z (up) |
| `world.anchor("XZ")` | world X | world Z | world -Y |
| `world.anchor("YZ")` | world Y | world Z | world +X |
| `body.anchor("+Z")` | the body's X | the body's Y | out of its top |
| `body.face("side(e2)#1").anchor().level()` | along the face, levelled | across it | out of the face |

To place a section somewhere along its plane's normal, **offset in z**:
`world.anchor("YZ").offset(z=120)` is the plane x = 120 with y and z as the section's axes,
which is exactly what a ship's station 120 mm from the stern is. `.spin(angle)` turns the
section in its own plane.

```python
from openfusion import *

frame_40 = profile(rect=(30, 18), origin="center", at=world.anchor("YZ").offset(z=40))
```

That rectangle is 30 wide along world Y, 18 tall along world Z, centred on the X axis at x=40.

## Profiles

`profile(points=[...])` draws a closed polygon (or an open polyline with `closed=False`),
`profile(rect=(l, w), origin="corner" | "center")` a rectangle, `profile(r=)` a circle.

- A profile is a **ghost** (a reference body): it is never printed. The solids made from it are.
- Its **edges are named**: edge i of a points profile, from point i to point i+1, is `e<i>`;
  a rectangle's edges are `-Y`, `+X`, `+Y`, `-X`; a circle is `rim`. Those names carry into
  the faces of every solid made from it: `extrude1.side(e3)`, a loft's `side(+X)#2`.
- Anchors: `origin` (the anchor it was drawn on), `center` (its centroid, normal up); an open
  path also has `start` and `end`, whose Z points along the path.
- Write points counterclockwise when you can. Make points with arithmetic from parameters, so
  the section scales with the model.

**Extruding a profile makes a new body** wherever the profile was drawn, even on another
body's face, and even with a negative distance. To add it to a body or cut it from one, say
which: `extrude(p, 6, target=plate)` joins, `extrude(p, 2, op="cut", target=plate)` cuts.

## Sketches

`sketch(at=, points={...}, curves={...}, constraints=[...])` is a constrained 2D drawing:
named points, curves between them, and constraints the solver satisfies. Reach for a sketch
instead of a profile when the outline has arcs, tangencies or relationships ("this edge
parallel to that one, this hole on the centreline"), or when you want curve names on the
faces that come out of it.

```python
from openfusion import *

plate = box(length=60, width=40, height=4, origin="center_xy")
lug = sketch(at=plate.anchor("+Z"),
             points={"a": (-10, 0), "b": (10, 0), "c": (10, 12), "d": (-10, 12), "o": (0, 12)},
             curves={"base": ("line", "a", "b"), "right": ("line", "b", "c"),
                     "top": ("arc", "o", "c", "d"), "left": ("line", "d", "a"),
                     "bore": ("circle", "o", 3)},
             constraints=[("horizontal", "base"), ("vertical", "left")])
extrude(lug, 5)
```

- Curves: `("line", p, q)`, `("circle", centre, r)`, `("arc", centre, start, end)`
  (counterclockwise), `("ellipse", c, rx, ry[, angle])`, `("spline", p1, p2, ...)`,
  `("parametric", "x(t)", "y(t)", t0, t1)`, `("gear", c, module, teeth)`,
  `("rack", p, q, module)`. Add `"construction"` as the last item for a guide line.
- Curve ends and centres are points too: `"base.start"`, `"bore.center"`.
- Constraints: `coincident`, `on`, `midpoint`, `horizontal`, `vertical`, `parallel`,
  `perpendicular`, `collinear`, `tangent`, `equal`, `concentric`, `symmetric`, `fix`;
  dimensions `length`, `distance`, `hdistance`, `vdistance`, `radius`, `diameter`, `angle`,
  `x`, `y`.
- Closed regions become faces: `lug.face("profile")` is everything inside an odd number of
  loops (the outline with its holes); a single region is named by its curves joined with `+`.
- **A sketch drawn on a body's face extrudes into that body**: a positive distance adds, a
  negative one cuts (engraves). The faces it makes are named after its curves:
  `plate.face("extrude1.side(top)")`.
- Constrain what matters and give the rest as coordinates; an over-constrained sketch fails
  with a message naming the conflict.

## Text

`text("A-7", size=5, at=face_anchor)` lays out lettering (size is the capital height) on the
anchor's plane; `extrude(t, 0.6)` embosses it into the body under it, `extrude(t, -0.6)`
engraves. For printing, keep strokes at least two nozzle widths wide on FDM and 0.2 mm or more
deep or tall; on resin, 0.15 mm engraved and 0.1 mm embossed are the practical minimums.

## Extrude

`extrude(face_or_section, distance, op="join" | "cut" | "new", target=None, symmetric=False)`

- On a **solid's face** (`plate.face("+Z")`) it is push/pull: positive grows the body out of the
  face, negative pushes into it (a pocket).
- On a **sketch** or **text**, it goes into the body the sketch was drawn on (or a new body if
  none); on a **profile**, it makes a new body unless `target=` is given (see above).
- `symmetric=True` goes half each way: good for a rib centred on a plane.
- Faces it makes: `<step>.end` (the cap), `<step>.start`, `<step>.side(<edge or curve>)`.

## Revolve: everything turned on a lathe

`revolve(profile, axis="Y", angle=360, op="new", target=None)` spins a section about its own
X or Y axis, an anchor's Z, a straight edge or a round face's axis.

Draw the **half outline**: the right half of the part's silhouette, with the axis along one
edge of it. The standard way to get a part that stands up along world Z: draw on
`world.anchor("XZ")` (section x is world X, section y is world Z) with x as the radius, and
revolve about the section's Y axis (world Z).

```python
from openfusion import *

# radius, height: a nozzle bell with a lip
half = profile(points=[(0, 0), (9, 0), (9, 3), (6, 4), (14, 24), (15, 24), (15, 25), (0, 25)],
               at=world.anchor("XZ"))
bell = revolve(half, axis="Y")
```

- The outline must not cross the axis. Points on the axis (x = 0) close it there; an outline
  that stays off the axis makes a ring.
- `angle=` less than 360 makes a partial revolve with `start` and `end` faces.
- Revolve is right for knobs, bottles, vases, domes with a lip, engine bells, nose cones,
  wheels, pulleys, finials, turned legs and any part you could make on a lathe. Prefer it to
  stacking cylinders and cones: one smooth outline is one clean solid with named faces.

## Loft: connecting different cross-sections

`loft(sections=[s0, s1, s2, ...], ruled=False, op="new", target=None)` makes a solid through
two or more sections, in order. Sections can be profiles, sketch regions or flat faces of
existing bodies (the top of one body and a circle above it).

### Plan the stations

Naval architects describe a hull by **stations**: cross-sections taken at intervals along its
length (the body plan), cross-checked against the side profile (the sheer plan) and the plan
view (half-breadth plan). That is exactly how to think about any loft:

1. Choose the long axis (for a ship or a vehicle, world X, bow at +X).
2. Decide where the shape changes character: the tip, where the nose widens, the widest point,
   where it starts to narrow, the tail. Put a station at each. Four to eight stations describe
   most hulls; more do not make it better, they make it lumpier.
3. Draw each station in the plane at its position along the axis
   (`world.anchor("YZ").offset(z=x)`), sized from parameters or from measurements off the
   reference.
4. Check the result from the side, top and front (`render --view front --view top --view
   right`): every outline should be fair (no bumps, no sudden kinks you did not intend).

```python
from openfusion import *

params({"L": 160 * mm, "B": 36 * mm, "D": 22 * mm})

def station(x, half_w, h, c):
    """An octagonal section: keel at z=0, deck at z=h, corners cut by c."""
    pts = [(-half_w + c, 0), (half_w - c, 0), (half_w, c), (half_w, h - c),
           (half_w - c, h), (-half_w + c, h), (-half_w, h - c), (-half_w, c)]
    return profile(points=pts, at=world.anchor("YZ").offset(z=x))

hull = loft(sections=[station(0, 0.30 * P.B, 0.60 * P.D, 2),
                      station(0.25 * P.L, 0.50 * P.B, P.D, 5),
                      station(0.70 * P.L, 0.50 * P.B, P.D, 5),
                      station(P.L, 0.12 * P.B, 0.45 * P.D, 1.5)],
            ruled=True)
expect(hull, solids=1, size=(P.L, P.B, P.D))
```

### Match the sections

The kernel connects the sections edge to edge. **Give every section the same number of edges,
in the same order, starting at the corresponding point.** Edge i of one section joins edge i
of the next. If the counts differ (a square to a circle) the kernel has to guess how they
correspond, and the side twists. If the starting points differ (one octagon starts at the
keel, the next at the deck), the loft twists by that offset.

- Write all stations with **one function** that takes sizes and returns the same point
  sequence. That guarantees matching counts and order.
- To blend a square into a round, make the round section a polygon with the same number of
  points as the square (or the square an octagon with tiny chamfers), so corner matches
  corner.
- A loft cannot end in a single point. End it in a small section (a 1 mm octagon) or cap the
  end with a separate part (a cone, a dome).
- `spin=` on a section's anchor turns it in its plane: a deliberate twist, or the fix for an
  unintended one.

### Ruled or smooth

- `ruled=True`: straight sides between consecutive stations. Between straight-edged sections
  the sides are **true flat faces**, named `side(e<i>)#k` (edge i of the sections, span k from
  section k to k+1). Flat faces take sketches, holes, face points and mounted parts cleanly.
  Use this for hard-surface forms: armoured hulls, faceted fuselages, chamfered housings,
  anything with crisp facets. It is fast and robust.
- `ruled=False` (default): one smooth surface through all the sections, like a boat hull or a
  car body. Smooth lofts are B-spline surfaces: beautiful, but slower in later steps (a shell of
  a smooth loft takes seconds rather than milliseconds) and their faces are curved, so mount
  things on them with face anchors and `.level()`. Use for organic or aerodynamic forms:
  nacelles, fuselages, vases, noses, bottles.
- A good compromise for models: a ruled loft for the main hull (crisp, fast, well named) and
  smooth lofts or revolves for secondary rounded parts (engine pods, domes, nose cones).

### Fairness and proportion

A loft is only as good as its stations. Lumpy results come from stations whose sizes jump
irregularly. Change sizes smoothly along the length (plot them mentally as curves: beam
against x, depth against x), keep the widest point where the reference has it, and taper ends
over enough length. For a model from references, read each station's width from the top view
and its height from the side view at the same x (see `reference-replicas.md`).

### Building on a lofted body

- Faces are `side(e<i>)#k`, `start`, `end`. Read them with `inspect`.
- Mount on a side face with `hull.face("side(e2)#1").anchor().level()`: Z out of the face, X
  turned toward world +X so a part placed there sits upright.
- Station profiles keep their design anchors after the loft consumes them:
  `stations[2].anchor("center")` is the middle of station 2, a fine reference point inside the
  hull for mounting a tower or an engine.
- A ruled loft's flat faces take `hole`, `sketch` and named face points; a smooth loft's faces
  take cuts and joins through ordinary booleans.

## Sweep: a section along a path

`sweep(profile, path, op="new", twist="follow")` carries a cross-section along a path: an open
or closed profile (`profile(points=..., closed=False)`) or edges of solids that join end to
end.

```python
from openfusion import *

route = profile(points=[(0, 0), (40, 0), (40, 25), (70, 25)], closed=False, at=world.anchor("XY"))
pipe = sweep(profile(r=2.5, at=route.anchor("start")), route)
```

- Draw the section **across the start of the path**: `profile(..., at=path.anchor("start"))`
  puts it there, square to the path.
- Sharp corners in the path are mitred. For a smooth bend, add intermediate points (or sweep
  along a sketch arc).
- `twist="frenet"` for helices; the default `"follow"` keeps the section turning with the path.
- Use sweep for pipes and conduits, cables, handrails, trim strips, handles, frames round a
  window, raised beads along an edge (`path=[body.edge("+X+Z"), body.edge("+Y+Z")]`).

## Choosing the operation

| The form | Operation | Why |
|---|---|---|
| Same outline all the way through | extrude | simplest, crisp, named sides |
| Round about an axis | revolve | one outline, one clean solid |
| Section changes along the length | loft | stations carry the shape |
| Same section, curved path | sweep | the path carries the shape |
| A hull with crisp facets | ruled loft | flat named faces, fast |
| A smooth aerodynamic body | smooth loft or revolve | one fair surface |
| A cavity of any of the above | the same operation as a cutter, then `cut` | a tool shaped like the hole |

## Hollowing these forms

`shell(body, thickness, faces=[...])` hollows any solid, leaving the faces you list open. It is
instant on boxes and simple round bodies and takes seconds on smooth lofts (the engine builds
exact offset walls for them). For a big lofted hull you only need hollow for printing, consider
shelling it once, near the end, or letting the slicer's infill do the job instead.
