# Operation reference

Generated from the operations table (`python tools/api_reference.py`); every call a script can make, with its parameters and defaults.

## Primitives

### `box(length, width, height, origin='corner', at=None, spin=0.0, role='solid')`

Box in the frame `at` (default world origin). length = local X, width = Y, height = Z.
origin: 'corner' (default), 'center' or 'center_xy'.
A negative height builds the box the other way (its frame turned over), keeping the footprint.

### `cylinder(r, h, at=None, spin=0.0, role='solid')`

Cylinder on the frame `at`; axis = its Z, angle 0 = its X (rotate with spin=).
A negative h builds it the other way (its frame turned over), e.g. into a face to cut a hole.

### `cone(r1, r2, h, at=None, spin=0.0, role='solid')`

Cone: r1 at the base (z=0), r2 at the top (z=h).

### `sphere(r, at=None, spin=0.0, role='solid')`

Sphere centered on `at`. Longitude 0 = its X, poles on its Z.

### `torus(R, r, at=None, spin=0.0, role='solid')`

Torus around the Z of `at`. theta = angle about Z from X; phi = angle around the tube.

### `coil(R, turns, pitch, size, section='circle', hand='right', at=None, spin=0.0, role='solid', side='outside')`

Helical coil rising along Z, starting at angle 0. size = section diameter or side.
Thread profiles: section='iso' (60 degree V), 'acme' (29 degree), 'trapezoidal' (metric Tr,
30 degree) or 'buttress' (7/45 degree, the steep side up); size is then the thread's pitch
(the profile is sized from it; usually the coil's pitch), and the thread stands on the
cylinder of radius R: side='outside' for a thread on a shaft of radius R (join them),
'inside' for a thread inside a hole of radius R (cut it from the hole's wall, or join it to
a nut). Faces: 'start', 'end' and 'outer', 'inner', 'top', 'bottom' (square and threads).

### `polygon(n, h, r=None, a=None, at=None, spin=0.0, role='solid')`

Regular n-sided prism. r = circumradius (v0 at angle 0) or a = apothem (s0 midpoint at angle 0).

### `gear(module, teeth, thickness, pressure_angle=20.0, backlash=0.0, bore=0.0, helix=0.0, herringbone=False, internal=False, rim=None, at=None, spin=0.0, role='solid')`

Involute spur gear on the frame `at`, its axis along Z, `thickness` thick; tooth 0 along X.
module: tooth size (pitch diameter = module * teeth); gears mesh with the same module and
pressure angle, their centres module * (teeth1 + teeth2) / 2 apart. backlash: play at the pitch
circle in mm (0.1-0.2 for printed gears). bore: a hole through the middle (diameter).
helix: helix angle in degrees for a helical gear (mesh a +angle gear with a -angle one);
herringbone=True turns it back halfway (no side thrust). internal=True: a ring gear, teeth
inside, rim = its outside diameter. Faces: '+Z', '-Z', 'teeth#k', 'bore' / 'rim'.

## Shape library (shapes.*)

### `shapes.star(d, h=None, points=5, inner=0.5, at=None, spin=0.0, role='solid')`

A star: `points` tips on a circle of diameter d (tip 0 on +X), the valleys at inner × the
tips' radius. h: thickness (default d / 10). Faces: tip{i}_a and tip{i}_b (the sides before
and after tip i, counterclockwise), +Z, -Z. Anchors: tip{i}, valley{i} (mid-height), center, +Z, -Z.

### `shapes.slot(length, w=None, h=None, at=None, spin=0.0, role='solid')`

A slot (stadium): `length` end to end along X, w wide (default length × 0.3), round ends;
h thick (default w / 2). Faces: +Y, -Y (the flat sides), end+X, end-X, +Z, -Z.
Anchors: end+X, end-X (the ends' centres, on +Z), +Y, -Y (mid-height), center, +Z, -Z.

### `shapes.rounded_rect(length, width=None, h=None, r=None, at=None, spin=0.0, role='solid')`

A plate with rounded corners: length along X, width along Y (default length × 0.6), h thick
(default the smaller side / 5), corner radius r (default the smaller side × 0.15; 0 for sharp).
Faces: +X -X +Y -Y, the corners +X+Y +X-Y -X+Y -X-Y, +Z, -Z.
Anchors: +X -X +Y -Y (mid-height), the corners' centres +X+Y... (on +Z), center, +Z, -Z.

### `shapes.keyhole(d, h=None, slot_w=None, slot_len=None, at=None, spin=0.0, role='solid')`

A keyhole: a round head of diameter d centred on the anchor, and a slot slot_w wide (default
d / 2) running slot_len (default d) down -Y from the head's centre to its round end. h: depth
(default d / 2); a keyhole hanger is cut into a part: h=-3 at a face's anchor. Faces: head,
+X and -X (the slot's sides), end, +Z, -Z. Anchors: head (its centre, on +Z), end (the slot
end's centre, on +Z), center, +Z, -Z.

### `shapes.cross(size, arm=None, h=None, at=None, spin=0.0, role='solid')`

A plus sign: `size` across, arms arm wide (default size / 3), h thick (default size / 10).
Faces: +X -X +Y -Y (the arms' ends); the arms' sides +X_side+Y, +X_side-Y, -X_side+Y,
-X_side-Y, +Y_side+X, +Y_side-X, -Y_side+X, -Y_side-X; +Z, -Z. Anchors: +X -X +Y -Y (the ends, mid-height), center, +Z, -Z.

### `shapes.angle(leg, length=None, t=None, leg2=None, at=None, spin=0.0, role='solid')`

An L-shaped angle section, extruded `length` up Z (default leg × 4): one leg along +X, the
other (leg2, default leg) along +Y, both t thick (default leg / 8), the outside corner on the
anchor. Faces: -Y and -X (the outsides), inner_x and inner_y (the insides of the X and Y legs),
+X and +Y (the legs' ends), +Z, -Z. Anchors: corner (the outside corner, mid-length; Z along
the length), center, +Z, -Z.

### `shapes.channel(width, height=None, length=None, t=None, at=None, spin=0.0, role='solid')`

A U-channel, extruded `length` up Z (default width × 4): width across X, flanges height
tall along +Y (default width / 2), walls t thick (default width / 10), opening toward +Y,
centred on X with the web's outside on the anchor. Faces: -Y (the web's outside), inner (its
inside), -X and +X (the flanges' outsides), inner-X and inner+X (their insides), tip-X and
tip+X (the flanges' ends), +Z, -Z. Anchors: center, +Z, -Z, web (the web's outside, mid-length).

### `shapes.i_beam(height, width=None, length=None, t=None, web=None, at=None, spin=0.0, role='solid')`

An I-beam section, extruded `length` up Z (default height × 4), centred on the anchor:
height along Y, flanges width across X (default height × 0.6) and t thick (default height /
10), the web `web` thick (default t × 0.7). Faces: +Y and -Y (the flanges' outsides), +Y+X,
+Y-X, -Y+X, -Y-X (the flanges' edges), under+Y+X, under+Y-X, over-Y+X, over-Y-X (the
flanges' insides), +X and -X (the web's sides), +Z, -Z. Anchors: +Y, -Y (mid-length), center, +Z, -Z.

### `shapes.tube(d, length=None, wall=None, at=None, spin=0.0, role='solid')`

A round tube up Z: outside diameter d, `length` long (default d × 3), wall thick (default
d / 10). Faces: outer, inner, +Z, -Z. Anchors: center, +Z, -Z, outer (on the outside,
mid-length, on +X).

### `shapes.capsule(d, length=None, at=None, spin=0.0, role='solid')`

A capsule (pill) up Z: diameter d, `length` from end to end (default d × 2, at least d),
round ends. Faces: side, cap+Z, cap-Z. Anchors: center, +Z and -Z (the tips), side (on +X,
mid-length).

### `shapes.dome(d, h=None, at=None, spin=0.0, role='solid')`

A dome: a round base of diameter d, rising h (default d / 2, a half sphere; less for a
flatter cap). Faces: surface, -Z. Anchors: center (on the base), +Z (the top), -Z.

### `shapes.bottle(h, d=None, neck_d=None, neck_h=None, shoulder=None, at=None, spin=0.0, role='solid')`

A solid bottle up Z (shell it to hollow it): h tall, body diameter d (default h × 0.35),
a neck neck_d across (default d × 0.35) and neck_h tall (default h × 0.15), joined by a
conical shoulder `shoulder` tall (default d × 0.4). Faces: -Z (the bottom), body, shoulder,
neck, +Z (the mouth). Anchors: center, +Z (the mouth's centre), -Z, neck (where the neck
starts, on the axis), shoulder (where the shoulder starts, on the axis).

### `shapes.pyramid(base, h=None, sides=4, top=0.0, at=None, spin=0.0, role='solid')`

A pyramid on a regular base: `sides` sides, base across the flats (for 4 sides, the base's
side), h tall (default base × 0.65). top: the top's size as a fraction of the base (0 for a
point; 0.5 for a frustum half the size). Side s0 faces +X, numbered counterclockwise.
Faces: s{i}, -Z (and +Z when top > 0). Anchors: center, +Z (the top), -Z, s{i} (each side's
middle, normal out).

### `shapes.wedge(length, width=None, h=None, at=None, spin=0.0, role='solid')`

A wedge (a ramp or door stop): `length` along X, rising from nothing at -X to h (default
length × 0.3) at +X, width across Y (default length / 2), centred on the anchor. Faces: -Z,
+X (the tall end), slope, -Y, +Y. Anchors: center, -Z, +X (the tall end's middle), slope (the
slope's middle, normal out).

## Profiles and sketches

### `profile(points=None, rect=None, r=None, at=None, origin='corner', closed=True, spin=0.0, length=None, width=None)`

A flat cross-section on the XY plane of `at` (default: the world XY plane), in mm:
  points=[(x, y), ...]   a polygon through these points (closed=False: an open polyline, a path for sweep)
  rect=(length, width)   a rectangle (or length=, width=); origin 'corner' (default) or 'center'
  r=radius               a circle centred on the anchor
The profile is a reference body: a ghost that revolve, loft and sweep use and exports skip.
Anchors: 'origin' (the anchor it was drawn on), 'center' (centroid, normal up); open paths
also have 'start' and 'end', whose Z follows the path, ready to draw a cross-section on.

### `sketch(at=None, points=None, curves=None, constraints=None, spin=0.0)`

A constrained sketch on the XY plane of `at` (default: the world XY plane). See the
sketch module's documentation for points, curves, constraints and dimensions.
The sketch is a reference body: its closed regions are faces for extrude, revolve, loft
and sweep ('profile': the outline with its holes; or a region by the curves around it);
every point is an anchor.

### `text(text, size=5.0, at=None, font='sans', bold=False, halign='center', valign='center', spacing=1.0, spin=0.0)`

Lettering on the XY plane of `at` (a face: its centre; an anchor; default the world XY):
a profile to extrude, positive to emboss, negative to engrave (into the body it sits on).
size: the height of capital letters in mm. halign 'left' / 'center' / 'right' and valign
'baseline' / 'top' / 'center' / 'bottom' place the block on the anchor. '\n' starts a new
line (spacing scales the gap). font: 'sans' (Liberation Sans, built in), a .ttf/.otf path,
or an installed font's name. Anchors: 'center' (of the block), 'baseline' (the first
line's start), 'origin'.

## Features

### `extrude(face, distance, op='join', target=None, symmetric=False)`

Extrude a face along its outward normal. Negative distance goes inward.
op 'join' (default) adds to the body, 'cut' removes, 'new' makes a separate body named after this feature.
A sketch or text (or one region, sketch1.face("...")) extrudes along its Z into `target`
(default: the body it was drawn on; with none, a new body); a negative distance pushes it
into that body and cuts (engraves); the sketch itself means its 'profile' (the outline with
its holes). symmetric=True goes distance/2 each way.
op='cut' goes into the body whichever way the face or sketch faces (the distance is how deep);
a sketch on no body (an origin plane) cuts every solid it reaches, unless target= says which.
New faces: '<feature>.end' (cap), '<feature>.start', '<feature>.side(<edge or sketch curve>)'.

### `revolve(profile, axis='Y', angle=360.0, op='new', target=None)`

Spin a cross-section about an axis. profile: a profile or a flat face.
axis: 'X' or 'Y' of the profile's own plane (through its origin), an anchor (its Z),
a straight edge, or a circular edge / round face (its axis).
angle in degrees, right-hand rule about the axis; negative turns the other way.
Faces: 'side' pieces; a partial turn adds 'start' and 'end'.

### `loft(sections, ruled=False, op='new', target=None)`

A solid through two or more cross-sections, in order: profiles or flat faces
(e.g. the top of one body and the bottom of another). ruled=True gives straight
sides between sections instead of a smooth blend.
Faces: 'start' (first section), 'end' (last), 'side' pieces.

### `sweep(profile, path, op='new', target=None, twist='follow')`

Move a cross-section along a path. profile: a profile or a flat face.
path: an open or closed profile (a polyline drawn with profile(points=..., closed=False)),
or edges of solids that join end to end, e.g. [plate.edge("+X+Z"), plate.edge("+Y+Z")].
The cross-section is swept from where it is: draw it across one end of an open path
(profile(..., at=path.anchor("start")) puts it there, square to the path), or anywhere
across a closed one (a circle, a rectangle): the loop starts where the section cuts it.
twist: 'follow' (default, the section turns with the path) or 'frenet' (for helices).
Faces: 'start', 'end' (open paths), 'side' pieces.

### `fillet(body, edges, r)`

Round edges with radius r. edges: edge refs or names such as '+X+Z', 'rim+Z',
or body.edges() for every edge. Smoothly continuing edges are rounded with them.
Fillets can be added in any order: if OCCT cannot add this one on top of earlier
fillets on the same body, they are rebuilt together as one combined fillet.

### `chamfer(body, edges, d, d2=None)`

Bevel edges by distance d (or d along the first face and d2 along the second).

### `shell(body, thickness, faces=None, direction='inside')`

Hollow a body into walls `thickness` thick. faces: the faces to remove (openings),
e.g. [box1.face("+Z")] for an open box; none gives a closed hollow part.
direction 'inside' (default) keeps the outer size and grows walls inward; 'outside'
keeps the inner size (the original shape becomes the cavity) and grows walls outward.
New faces: 'inner(<face>)' for each wall's inner side.

### `draft(body, faces, angle, plane)`

Tilt faces by `angle` degrees, as for mould release or overhang-free printing.
plane: a flat face (or an anchor) whose normal is the pull direction; faces stay where
they cross that plane and lean away from it going along the normal. A negative angle
leans them the other way.

### `hole(at, d=None, depth=None, size=None, fit='clearance', head=None, head_d=None, head_depth=None, cs_angle=90.0, tip=0.0, thread_length=None, allowance=0.0, hand='right', body=None)`

Drill holes into a body at one or more positions (anchors, face points, sketch points),
down each position's -Z (into the face it sits on).

d: diameter, or size='M3' with fit: 'clearance' (ISO 273 normal), 'close', 'loose', 'tap_drill'
(the tap's drill, for self-tapping screws) or 'tapped' (a modelled ISO thread).
depth: None drills through the whole body; otherwise the depth of the full-diameter part.
head: None, 'counterbore' or 'countersink'; with size= the head fits a socket cap screw
(ISO 4762) or a countersunk screw (ISO 10642); head_d / head_depth / cs_angle override.
tip: 0 for a flat bottom, or the drill point angle (118) for blind holes.
allowance: added to every diameter (printed holes come out small); for a tapped hole it
opens the thread.
New faces: '<feature>.wall', '.bottom' or '.tip', '.cb_wall', '.cb_floor', '.countersink',
'.thread'; with several positions, each hole's faces are numbered by its place in the list:
'wall#0' is the first position's wall.

### `thread(face, size=None, length=None, offset=0.0, allowance=0.0, hand='right')`

A modelled ISO metric thread on a cylindrical face: on a shaft (external) the groove is
cut into it, in a hole (internal) the hole's wall gets the thread. size: 'M8' or 'M8x1';
by default the coarse size that fits the diameter (a shaft's diameter, a hole's tap drill).
length: from the free end (default: the whole face); offset: start this far in.
allowance: clearance for printing, added to an internal thread's diameter and taken off an
external one. New faces: '<feature>.thread'.

## Booleans

### `join(target, tools, keep_tools=False)`

Add tools to target (see combine).

### `cut(target, tools, keep_tools=False)`

Subtract tools from target (see combine).

### `intersect(target, tools, keep_tools=False)`

Keep only the volume shared with the tools (see combine).

### `combine(target, tools, op='join', keep_tools=False)`

Join, cut or intersect `tools` into `target`. The target keeps its identity and names.
keep_tools: False (default) = tools are Removed (their design anchors stay usable),
True = tools stay as solids, 'reference' = tools become reference bodies.

## New bodies from old

### `copy(body)`

Independent copy with the same names and anchors.

### `mirror(body, plane='YZ')`

Mirrored copy. plane: an anchor (its XY plane) or 'XY'/'XZ'/'YZ' world planes.
The copy is named as if built from scratch: right-handed, X and Z names match the original.

### `split(body, plane='XY')`

Split a body with a plane (an anchor's XY plane, or 'XY'/'XZ'/'YZ').
The body keeps the material behind the plane (opposite its normal); the material in
front becomes a new body named after this feature. Cut faces are named '<feature>.cut'.

### `import_file(path, at=None, spin=0.0, scale=1.0, role='solid')`

Bring in a part from a STEP, STL or 3MF file. A relative path is next to the script.
at: where its origin goes (default the world origin); scale: 25.4 for a part drawn in inches.
Meshes become solids with their flat areas merged into faces.

## Placement

### `place(source, onto=None, mode='mate', gap=0.0, angle=0.0, offset=(0.0, 0.0))`

Move the body owning `source` so that anchor lands on `onto`.

mode 'mate'  : normals opposed (stack a part on a face)  [default]
mode 'flush' : normals the same (tops level, tool sunk into a part)
mode 'axis'  : same as flush; reads better for shafts in holes
gap moves along the target normal, angle spins about it, offset shifts in its X/Y.
Bodies passed instead of anchors use source '-Z' onto target '+Z'.

### `move(body, dx=0.0, dy=0.0, dz=0.0, rx=0.0, ry=0.0, rz=0.0, frame='local', along=None, pivot=None, to=None, point=None, copy=False)`

Move bodies: rotate, then translate (like Fusion's Move).
body: one body, or a list of them (they move together; the first one's axes and origin
are the default axes, pivot and point). copy=True leaves the originals where they are and
moves copies of them instead (the step's own bodies: move1, or move1, move1_1, ... for several).
Axes: frame='local' (default) uses the (first) body's own axes, or the anchor `along`;
frame='world' uses world X/Y/Z.
rx, ry, rz: degrees about those axes through `pivot` (an anchor; default the body origin),
applied X, then Y, then Z. dx, dy, dz: distance along those axes.
Point to point: to= an anchor, snap point or (x, y, z); the body moves so `point`
(an anchor; default the body origin) lands there. dx/dy/dz then add an offset.

### `rotate(body, angle, about=None, axis='Z', frame='local')`

Rotate a body by `angle` degrees (right-hand rule).
about: an anchor; the rotation axis is its Z through its origin.
Otherwise axis 'X'/'Y'/'Z' of the body frame (local, default) or world.

### `scale(body, factor, about=None)`

Scale a body. factor: number, or (sx, sy, sz) along the body's own axes.
about: anchor to scale around (default the body origin). Non-uniform scaling turns faces into B-splines.

### `place_on_bed(body, face='-Z')`

Print orientation: put the named face's design anchor down on the bed at the origin.

## Patterns

### `pattern_rect(body, x=None, y=None, z=None, frame='local', along=None, y_along=None, z_along=None)`

Rectangular pattern of a body. x/y/z = (count, spacing); negative spacing goes the other way.
Directions follow the body's axes (default), the world (frame='world'), an anchor
(along=anchor: its X/Y/Z), or edges of another body:
  along=edge     x runs along the edge; y is the right-hand perpendicular on the face the
                 edge borders that the seed sits on (y = face normal x edge), z = x cross y
  y_along=edge   y runs along this edge instead (need not be perpendicular)
  z_along=edge   z runs along this edge
A straight edge points the positive way of the axis of its body it most nearly
follows; a circular edge or round face gives its axis.
Returns a group: pattern[0] is the seed, pattern[1..] the copies.

### `pattern_circ(body, count, axis=None, angle=360.0)`

Circular pattern. axis: an anchor (about its Z through its origin; default world Z),
a straight edge (about that line), or a circular edge / round face (about its axis).
Turns follow the right-hand rule about the axis; a negative angle turns the other way.
angle=360 spreads count copies evenly; otherwise first to last span `angle`.

## Construction

### `plane(at=None, offset=0.0, angle=0.0, about='X', mid=None, points=None, size=None, tangent=None)`

A construction plane. Its 'origin' anchor is the plane, Z its normal: use it as at= for
a sketch or primitive, plane= for split and mirror, and so on.
  plane(at, offset=5)                    parallel to a face / anchor's XY plane, 5 mm along its normal
  plane(at, angle=30, about="X")         tilted about the anchor's own X (or "Y") axis
  plane(at, angle=30, about=edge)        through a straight edge, tilted from the face
  plane(mid=(face_a, face_b))            halfway between two faces or anchors
  plane(points=(p1, p2, p3))             through three points (normal: right-hand rule)
  plane(tangent=shaft.face("side"))      touching a round face (cylinder, cone, sphere...) where it
                                         is nearest `at` (default: the face's middle), turned
                                         `angle` degrees round the face's axis; X along the axis
size: the square drawn in the view (default: about the size of the part).

### `axis(ref=None, points=None, length=None)`

A construction axis. Its 'origin' anchor's Z runs along it: use it as axis= for revolve
and circular patterns, about= for rotate, or anywhere an anchor goes.
  axis(body.edge(...))                   along a straight edge
  axis(body.face("side"))                the axis of a round face or circular edge
  axis(anchor)                           an anchor's Z
  axis(points=(p1, p2))                  through two points, from p1 to p2
length: the line drawn in the view (default: the edge, the points' distance, or the part).

## Bookkeeping

### `set_anchor(body, name, at)`

Define or redefine a named anchor on `body` from this step on.
`at` is any anchor or point; use .offset(), .spin(), .flipped() on it to adjust.

### `set_role(body, role)`

'solid', 'reference' (ghost: snappable, never in booleans or exports unless named) or 'removed'.

### `remove(body)`

The body ends here. Earlier features are unaffected; its design anchors stay usable.

## Checks (fail the build when the model is wrong)

### `expect(body, solids=1, size=None, volume=None, area=None, fits_in=None, tol=0.05, warn=False)`

Say what a body must be; the step fails if it isn't. Everything in world mm:
  solids=1          how many separate solids it is (None: don't check). It must also be a
                    sound solid (the kernel's validity check).
  size=(x, y, z)    its bounding box, each within tol mm; None skips an axis: size=(80, None, 3)
  fits_in=(x, y, z) its bounding box is no bigger than this (a printer's bed and height)
  volume=, area=    mm³ / mm²: a number (within 1%) or (low, high), an end may be None
  warn=True         a warning instead of an error
When it passes, its result lists what it measured.

### `clearance(a, b, min=0.0, max=None, warn=False)`

The gap between bodies a and b (each a body, a group or a list) is at least min mm (and,
with max=, at most max mm): clearance(lid, case, min=0.2) for a lid that must drop in,
clearance(pin, hole, min=0.1, max=0.3) for a fit. min=0 only rules out overlapping.
Bodies that overlap fail, with the volume they share, unless min=None: then
clearance(a, b, min=None, max=0) says they must touch or overlap.

### `no_interference(bodies, tol=0.001, warn=False)`

No two of these bodies (a list or a group) share material: parts of an assembly, or
a print-in-place mechanism. tol: shared volume (mm³) small enough to ignore.

### `min_wall(body, thickness, allow=0.5, samples=3000, warn=False)`

Every wall of the body is at least `thickness` mm thick, measured straight through the
material from points spread over its surface (up to `samples` of them). allow: thin area
(mm²) small enough to ignore, such as where two chamfers meet in a sharp edge. A failure
names the thinnest spot and the faces that are too thin.

### `max_overhang(body, angle=45.0, max_area=1.0, warn=False)`

No surface of the body, as it sits now (world Z up, printed from its lowest point), leans
out more than `angle` degrees from vertical: those need support. max_area: overhanging area
(mm²) small enough to ignore, such as the top of a small hole. Faces resting on the bed
don't count. Turn the part with place_on_bed() before checking it.

## Picking faces and edges by rule (references, not steps)

    case.faces(type="plane", facing="+Z").max("Z")        # the highest upward flat faces
    case.edges(convex=True) - case.faces().min("Z").edges()   # every outside edge but the bottom's
    plate.faces(type="cylinder").largest().anchor()       # the biggest round face's anchor
    fillet(case, edges=case.edges(along="Z"), r=2)        # every vertical edge

A query is a reference like plate.face("+Z"): nothing is looked up until the step that uses
it runs, against the model as it is then, so it follows parameter changes. It goes wherever a
face or edge reference goes (fillet's edges, extrude's face, hole's position via .anchor()).
Each narrowing step must leave something: when one leaves nothing, the step that used the
query fails and says what the body has, so the script can be put right. .one() insists on
exactly one.

Directions ("+Z", "X", (0, 1, 1)) are in the body's own frame unless frame="world": the
faces that face its +Z, wherever it has been moved or turned. "Z" without a sign means
either way. Angles are within `angle` degrees (default 1).

### `body.faces(type=None, facing=None, named=None, frame='local', angle=1.0)`

Faces picked by what they are: type ('plane', 'cylinder'...), facing (flat faces facing
'+Z', 'X' either way, (x, y, z)) or named (a pattern, * and ? as wildcards); narrow further with
.max("Z"), .largest(), .one()... It goes wherever a face reference does.

### `body.edges(face=None, kind='all', *, type=None, along=None, convex=None, named=None, frame='local', angle=1.0)`

Every edge of the body, or of one face (edges("+Z"); kind 'outer' or 'inner' for its
outline or its holes'), narrowed by filters: type ('line', 'circle', 'curve'), along
('Z', (x, y, z): straight edges that way), convex (True: outside edges, False: inside
corners) or named (a pattern, * and ? as wildcards). Narrow further like faces: .max("Z"), .longest(), .one().

### `faces.filter(type=None, facing=None, named=None, frame='local', angle=1.0)`

Keep the faces that are of a surface type ('plane', 'cylinder', 'cone', 'sphere',
'torus', 'bspline' or a list), are flat and face a direction ('+Z', 'X' either way,
(x, y, z)) or have a name matching a pattern (* and ? as wildcards).

### `faces.max(axis='Z', frame='local')`

Those furthest along an axis ('Z', '-X', (x, y, z)): the top faces, the top edges.

### `faces.min(axis='Z', frame='local')`

Those least far along an axis: min("Z") is the bottom.

### `faces.largest()`

The face with the most area (all of them if several tie).

### `faces.smallest()`

The face with the least area (all of them if several tie).

### `faces.nearest(to)`

Those closest to a point (an anchor, a face point, world.point(...)).

### `faces.one()`

Exactly one, or the step fails and lists what there is.

### `edges.filter(type=None, along=None, convex=None, named=None, frame='local', angle=1.0)`

Keep the edges that are of a type ('line', 'circle', 'curve'), straight and along a
direction ('Z', (x, y, z)), convex (True: outside edges, a box's; False: inside corners,
where a boss meets a plate; edges between faces that meet smoothly are neither) or have
a name matching a pattern (* and ? as wildcards).

### `edges.longest()`

The longest edge (all of them if several tie).

### `edges.shortest()`

The shortest edge (all of them if several tie).

`a | b` keeps both, `a - b` takes b's away (faces with faces, edges with edges, of one body).
