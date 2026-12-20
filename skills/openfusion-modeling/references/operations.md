# Operations: what each one is for, when to use it, how it goes wrong

`api.md` lists every call with every parameter. This page is the judgement layer: what each
operation is for, when it is the right tool, and the traps. Operations are grouped by what you
are trying to do.

## Combining bodies: join, cut, intersect

`join(target, [tools])`, `cut(target, [tools])`, `intersect(target, [tools])`
(`combine(target, tools, op=)` is the general form).

- The **target keeps its identity and its face names**; faces that came from a tool are
  prefixed with the tool's name (`case.face("cavity.-Z")`, `hull.face("bridge/base.+Z")`).
- **Tools are consumed** (removed from the model) unless `keep_tools=True`;
  `keep_tools="reference"` turns them into ghosts you can still see and snap to. Consumed tools'
  design anchors stay usable.
- Tools can be bodies, pattern groups, component parts, or a list mixing them.
- **Pass many tools in one step.** One cut with forty tools is far faster and more reliable
  than forty cuts.
- Cutters should **overshoot** every face they cut through by 0.5 mm or more. Parts that should
  fuse should **overlap** by 0.1 to 0.5 mm. Exactly coincident faces are the most common cause of
  failed or broken booleans; the step's warning says so when it happens.
- After a join, check you have one solid (`expect(target, solids=1)`): a tool that did not reach
  the target stays a separate piece of the same body.

When to use each: `join` to add mass (bosses, ribs, mounted modules); `cut` to remove it
(pockets, holes that are not round, windows, recesses, slots, panel lines); `intersect` to
trim to an envelope (keep only what lies inside a shape: rounding a block with a sphere,
cutting a pattern to a circular badge).

## Rounding and bevelling: fillet, chamfer

`fillet(body, edges, r)`, `chamfer(body, edges, d, d2=None)`

- Edges as names (`"+X+Z"`, `"+Z|post.side"`), references (`body.edge(...)`,
  `edge_between(a.face(..), b.face(..))`) or **queries** (`body.edges(along="Z")`,
  `body.edges(convex=False)`, `body.faces(facing="+Z").max("Z").edges()`). Queries are usually
  the clearest: they say which edges by rule.
- A fillet follows smooth chains: rounding one edge rounds the edges that continue it.
- The radius must be smaller than the faces it touches. Too large fails with a message naming
  the edges.
- **Finishing fillets and chamfers go last**, after the cuts and holes, and batched (one step
  rounding many edges), because they multiply faces and change names. Draft before fillets, too.
- **Fillets that define the form go early.** The corner radius of an enclosure or a tray belongs
  to the blank: round the box's vertical edges, *then* shell it, and the inside corners come out
  rounded with an even wall. Rounding the outside after shelling leaves a sharp inside corner
  and a wall that thins at every corner (and often fails).
- **Printing**: on FDM, use **chamfers on bottom edges** (a 45° chamfer prints; a fillet on a
  bottom edge is an overhang, and a 0.4 to 0.6 mm chamfer hides elephant's foot) and fillets on
  vertical and top edges. Fillet inside corners of load-bearing parts: they spread stress.
- **Models**: a small chamfer or fillet on every exposed edge catches light like a real part
  and reads as "machined"; perfectly sharp edges look like CG. Scale it to the part (0.2 to 0.5
  mm on a model-sized part).

## Holes and threads

`hole(at, d=, depth=None, size=, fit="clearance" | "close" | "loose" | "tap_drill" | "tapped",
head=None | "counterbore" | "countersink", tip=0, allowance=0, body=None)`

- Drills along the position's **-Z**, into the face it is on: give a point **on the face**
  (a design anchor of that face, a face point, `face.anchor().offset(...)`), not inside the part.
- `at=` may be a list: many holes in one step.
- `depth=None` goes right through; a depth gives a blind hole (`tip=118` for a drill point).
- `size="M3"` with `fit=` sizes it from ISO tables (clearance, close, loose, tap drill), and
  `head=` adds counterbores or countersinks sized for socket-cap or countersunk screws.
  `fit="tapped"` models the thread.
- `body=` says which body to drill when the position does not belong to it (a point from
  `world.point`, or an anchor of a consumed body).
- `allowance=` widens everything for printing; printed holes come out undersized, by about 0.1 to
  0.3 mm on FDM.

`thread(face, size=None, length=None, allowance=0, hand="right")` models an ISO thread on a
shaft's side or inside a hole's wall. Shell before threading. On FDM, threads finer than M6 are
unreliable; use heat-set inserts or nut traps instead (see `engineering.md`).

## Hollowing: shell

`shell(body, thickness, faces=None, direction="inside")`

- Leaves the listed faces open (`faces=[case.face("+Z")]` for an open box); none gives a closed
  hollow part.
- `"inside"` keeps the outside size; `"outside"` keeps the inside (the original becomes the
  cavity).
- Inner walls are named `<step>.inner(<face>)`.
- Instant on bodies of flat and simple round faces; seconds on smooth lofts. Shell the main body
  before adding detail to it, so the shell works on simple geometry.

## Draft

`draft(body, faces, angle, plane)` tilts faces from a pull plane: for moulded parts, for
tapering walls that should release from a print bed or a mould, and for visual taper on
architectural and vehicle forms. Draft before fillets.

## Splitting: split

`split(body, plane)` cuts a body with a plane. The body **keeps the part behind the plane**
(opposite the plane's normal); the part in front becomes a **new body returned by the step**:

```python
from openfusion import *

block = box(length=60, width=40, height=40, origin="center_xy")
upper = split(block, plane=block.anchor("center"))    # block keeps the lower half
move(upper, dz=10, frame="world")
```

Use it to cut a model into printable pieces, to make two halves of a shell, or to keep one
side of a symmetric part. Cut faces are named `<step>.cut`.

## Copies and transforms

- `copy(body)`: an independent copy with the same names and anchors. Use it for a probe, a
  variant, or the second of two identical parts placed differently.
- `mirror(body, plane)`: a mirrored copy (see `placement.md`, "Symmetry").
- `scale(body, factor, about=)`: uniform or per-axis; per-axis scaling turns flat and round faces
  into B-splines, so scale a section before lofting it rather than scaling the solid after.
- `move`, `rotate`, `place`: see `placement.md`.

## Making solids from sections

`extrude`, `revolve`, `loft`, `sweep`, `profile`, `sketch`, `text`: see
`lofts-and-profiles.md`, which explains how to draw sections in the right plane, how to match
loft sections, and which operation suits which form.

## Repeating

`pattern_rect`, `pattern_circ`: see `placement.md`. Patterns return groups; pass a group as the
tools of a boolean.

## Bookkeeping

- `set_anchor(body, "name", at=ref)`: name a point from this step on. The way modules expose
  their interfaces.
- `set_role(body, "solid" | "reference" | "removed")`: a reference body is a snappable ghost,
  never exported or used in booleans unless named.
- `remove(body)`: the body ends here (its design anchors remain usable).
- `place_on_bed(body, face="-Z")`: print orientation, that face down at the origin. **Do it last**,
  after every check that depends on the modelling orientation.

## Construction geometry

- `plane(at, offset=, angle=, about=)` / `plane(mid=(a, b))` / `plane(points=(p1, p2, p3))` /
  `plane(tangent=face, at=)`: construction planes. Sketch on them, split with them, mirror across
  them, place on their `origin` anchor.
- `axis(edge | round face | anchor)` / `axis(points=(p1, p2))`: axes for `revolve`,
  `pattern_circ`, `rotate`.

## Importing

`import_file("motor.step", at=, scale=)`: bring in a part to fit around. STEP comes in exact;
STL and 3MF become solids with flat areas merged (curved areas stay faceted). A relative path
is next to the script.

## Checks: say what the part must be

Check steps read the model, change nothing, and fail the build when it is not what it must be.
A passing check reports what it measured. All take `warn=True` to warn instead.

| Call | Fails when |
|---|---|
| `expect(body, solids=1, size=(x, y, z), fits_in=(x, y, z), volume=, area=, tol=0.05)` | wrong solid count, size off by more than tol (None skips an axis), too big for the box, volume or area out of range |
| `clearance(a, b, min=0.0, max=None)` | the gap between a and b is out of range, or they overlap; `min=None, max=0` means "must touch" |
| `no_interference([a, b, ...])` | two of them share material |
| `min_wall(body, thickness, allow=0.5)` | any wall is thinner (names the thinnest spot and the faces) |
| `max_overhang(body, angle=45, max_area=1.0)` | surfaces lean out further than angle from vertical, as the body sits |

Write checks as soon as the spec gives you a number. They make the build itself tell you when
an edit broke the part. `verification.md` has the full workflow.

## Queries: pick geometry by rule

`body.faces(type=, facing=, named=)` and `body.edges(type=, along=, convex=, named=)` pick
faces and edges by what they are, narrowed with `.max("Z")`, `.min("Z")`, `.largest()`,
`.smallest()`, `.longest()`, `.shortest()`, `.nearest(anchor)`, `.one()`, and combined with
`|` and `-`. They go wherever a named face or edge goes, and are resolved when the step runs.

```python
from openfusion import *

case = box(length=80, width=50, height=30, origin="center_xy")
shell(case, 2, faces=[case.faces(facing="+Z").one()])
fillet(case, edges=case.edges(along="Z").filter(convex=True), r=4)
chamfer(case, edges=case.faces(facing="-Z").min("Z").edges("outer"), d=0.6)
```

When to prefer a query over a name: when you have not run `inspect` yet, when the rule is the
intent ("every vertical outside edge"), and when the set changes with parameters (the number
of edges on a patterned face). When to prefer a name: when you mean one specific face whose
name you have read, especially a split piece. A query that finds nothing is an error listing
what the body has; `.one()` insists on exactly one.

## A sensible order of operations

Professional CAD practice and experience with this engine agree on an order that keeps models
robust:

1. Reference geometry and parameters (skeleton, hardpoints).
2. The main masses (boxes, lofts, revolves).
3. Major additions and subtractions (joins of big parts, cavities, shells).
4. Secondary features (bosses, ribs, pockets, windows).
5. Holes and threads.
6. Draft, then fillets and chamfers, batched.
7. Lettering and fine surface detail.
8. Checks, then print orientation and splitting for printing.
