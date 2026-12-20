# Robust geometry: how the kernel thinks, and how to keep it happy

OpenFusion builds on OpenCASCADE, a boundary-representation (B-rep) kernel: a solid is a set of
exact surfaces (planes, cylinders, cones, spheres, tori, B-splines) bounded by exact edges,
stitched into a closed shell. That is what lets it fillet, shell, measure and export STEP, and
it is also why some recipes fail where a mesh tool would shrug. Knowing a little about how it
works turns mysterious failures into predictable ones.

## Booleans

A boolean (join, cut, intersect) intersects every face of one body with every face of the
other, splits them along the intersection curves, and keeps the pieces that belong to the
result. It is exact, within a tolerance of about a ten-thousandth of a millimetre. Things that
make it struggle:

- **Coincident faces.** Two faces lying exactly in the same plane (a cutter flush with the top
  it cuts, a part sitting exactly on another) make the intersection ambiguous: the kernel may
  leave a paper-thin sliver, a face that belongs to both, or refuse. OpenFusion detects the
  common cases and warns ("came out of this step as a broken solid ... faces that exactly
  coincide are the usual cause"). The cure is to stop them coinciding: **cutters overshoot by
  0.5 mm or more; joined parts overlap by 0.1 to 0.5 mm.**
- **Coincident edges and tangent contact.** Two cylinders of the same radius side by side, a
  sphere resting exactly on a plane, a cutter whose edge lies exactly on an existing edge: the
  same ambiguity in one dimension less. Shift by a hair (0.01 to 0.1 mm) or make one bigger.
- **Near-coincidence below the tolerance.** Features smaller than about 0.001 mm, or offsets of
  that order, are noise to the kernel. Keep real features well above it, and do not try to make
  "almost touching" by a micron.
- **Huge numbers of faces.** A boolean is roughly proportional to the faces it must intersect.
  Many small cutters against a complex body cost seconds each; batch them into one cut, and cut
  into small bodies before they are joined into a big one.

OpenFusion checks every boolean result: a result that looks wrong (material where there should
be none, or the reverse) is reported, sometimes retried with a fuzzy tolerance, and a solid
that fails the validity check is flagged at the step that broke it.

## Fillets and chamfers

A fillet rolls a ball of the radius along the edge between two faces and replaces the edge
with the surface the ball sweeps. It fails when:

- **The radius does not fit**: it is larger than one of the faces it must blend (a 3 mm fillet on
  a 2 mm wall), or larger than the distance to the next edge. Reduce it, or fillet a bigger
  feature.
- **Corners get complicated**: where three or more filleted edges meet, the kernel must build a
  corner patch; where fillets of different radii meet, or a fillet runs into an earlier one, the
  patch can fail. Round edges that meet at a corner **in one fillet step**, with one radius if
  you can. OpenFusion retries failed fillets by rebuilding earlier fillets on the same body
  together, which fixes many of these.
- **Faces are B-splines** (smooth lofts, scaled bodies): fillets work but are slower and more
  fragile. Prefer small radii there, or build the rounding into the sections.

Fillets add faces and rename the ones they touch, so later references to rounded edges change.
That is the main reason finishing fillets go last.

## Shells

A shell offsets every face inward (or outward) by the thickness and stitches the offsets into
inner walls. It fails or misbehaves when:

- **The thickness is larger than a feature**: a 3 mm shell of a part with a 2 mm rib or a 2.5 mm
  fillet radius (the offset of a concave fillet of radius r by more than r inverts). Shell
  before adding small features, and keep inside fillet radii larger than the wall.
- **Faces are B-splines**: OpenFusion builds exact offset walls for smooth lofts by lofting
  offset sections, and falls back to sweeping a ball over the skin for anything else. It works,
  and it takes seconds. Shell once, on the main body, before detailing.
- **Openings would cut the walls apart**: the step says so at once.

## Lofts

A loft builds surfaces between corresponding edges of consecutive sections.

- **Different edge counts or starting points** make the kernel guess the correspondence, and the
  side twists. Build all sections with one function.
- **Self-intersecting or reversed sections** (a figure-eight outline, a section whose points run
  clockwise while the others run counterclockwise) give invalid solids. Keep every section a
  simple loop in the same direction.
- **Sections that cross each other** (a station behind its neighbour, a twist of more than half a
  turn) fold the surface through itself.
- **A section reduced to a point** is not allowed; end in a small section or cap the end.
- **Ruled lofts** between straight-edged sections make true flat faces when corresponding edges
  are parallel; when they are not (a twisted station), the face between them becomes a B-spline,
  which is fine but no longer flat.

## Validity, B-splines and speed

- Every step that changes a solid is checked; a broken result is warned about at that step, not
  discovered ten steps later. `expect(body, solids=1)` also fails on an invalid solid.
- Flat and simple round faces are fast everywhere; B-spline faces (smooth lofts, non-uniform
  scales, imported curved surfaces) make every later operation on that body slower. Keep
  B-splines to the bodies that need them and join those late.
- Booleans between bodies whose bounding boxes do not overlap are cheap; booleans between two
  complex bodies are the most expensive operation there is.
- The engine caches every step. Editing near the end of a long script rebuilds only the end, so
  put fast-changing details late and stable masses early.

## Designing for robustness

- **Overlap, overshoot, offset.** Never rely on exact contact.
- **Simple faces where you can.** A chamfer is a plane; a fillet is a cylinder or torus; a
  smooth loft is a B-spline. Choose the simplest surface that gives the look.
- **Few, big operations.** One cut with forty tools beats forty cuts; one fillet over twenty
  edges beats twenty fillets.
- **Small bodies first.** Detail parts while they are small and simple, then join them.
- **Even walls.** Round the blank before shelling; keep ribs and bosses thinner than or equal to
  the walls they join.
- **Check soundness after risky steps** (a complex cut, a big fillet, a shell): the build warns,
  and `expect(..., solids=1)` makes it an error.
