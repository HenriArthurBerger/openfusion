# Recipes: techniques for common forms

These are techniques, not templates: each shows the shortest robust way to make a form that
comes up again and again, with the reasoning. Every block builds as written. Combine them,
change the numbers, wrap them in module functions. When a recipe uses a pattern you have not
met, the page that explains it is named.

## Blocks and plates

### A plate with soft corners and a printable bottom

Round the corners of the blank (they define the form), chamfer the bottom edge (it prints and
hides elephant's foot), soften the top edge last.

```python
from openfusion import *

plate = box(length=90, width=60, height=5, origin="center_xy")
fillet(plate, edges=plate.edges(along="Z"), r=8)
chamfer(plate, edges=plate.faces(facing="-Z").one().edges(), d=0.5)
fillet(plate, edges=plate.faces(facing="+Z").one().edges(), r=1)
expect(plate, solids=1)
```

### Holes on a bolt circle

Compute the positions with trigonometry, drill them all in one step from the design anchor.

```python
import math
from openfusion import *

flange = cylinder(r=30, h=6)
bolts = [flange.anchor("+Z").offset(x=22 * math.cos(math.radians(a)), y=22 * math.sin(math.radians(a)))
         for a in range(0, 360, 60)]
hole(bolts, size="M4", fit="clearance")
hole(flange.anchor("+Z"), d=16)
expect(flange, solids=1)
```

### A boss blended into a floor

Join with overlap, then fillet the inside corner by rule (`convex=False` finds it however many
bosses there are).

```python
from openfusion import *

base = box(length=60, width=40, height=4, origin="center_xy")
for x in (-18, 18):
    boss = cylinder(r=5, h=10.3, at=base.anchor("+Z").offset(x=x, z=-0.3))
    join(base, [boss])
    hole(boss.anchor("+Z"), d=4.1, depth=8, body=base)     # an M3 heat-set insert
fillet(base, edges=base.edges(type="circle", convex=False), r=1.5)
expect(base, solids=1)
```

### A rib or gusset

A triangle drawn on a vertical plane and extruded symmetric about it: stiffens the corner
between a wall and a floor.

```python
from openfusion import *

floor = box(length=60, width=40, height=4, origin="center_xy")
wall = box(length=60, width=4, height=30, origin="center_xy", at=floor.anchor("+Z").offset(y=-18, z=-0.2))
join(floor, [wall])
tri = profile(points=[(-16, 3.8), (-16 + 18, 3.8), (-16, 3.8 + 18)], at=world.anchor("YZ"))
rib = extrude(tri, 3, symmetric=True)
join(floor, [rib])
expect(floor, solids=1)
```

The profile is drawn on the world YZ plane (section x is world Y, section y is world Z) and
starts 0.2 mm inside both the wall and the floor so the rib fuses with both.

## Towers, spires and tapered forms

### A tapered, chamfered tower

Matching octagonal stations, ruled: crisp facets and named flat faces.

```python
from openfusion import *

def octagon(w, c, at):
    h = w / 2
    pts = [(-h + c, -h), (h - c, -h), (h, -h + c), (h, h - c), (h - c, h), (-h + c, h), (-h, h - c), (-h, -h + c)]
    return profile(points=pts, at=at)

tower = loft(sections=[octagon(20, 4, world.anchor("XY")),
                       octagon(14, 3, world.point(0, 0, 40)),
                       octagon(10, 2, world.point(0, 0, 55))], ruled=True)
spire = cone(r1=4, r2=0.3, h=18, at=world.point(0, 0, 54.8))
ball = sphere(r=0.9, at=spire.anchor("+Z"))
join(tower, [spire, ball])
expect(tower, solids=1)
```

### A frustum, pyramid or obelisk

`shapes.pyramid(base, h=, sides=, top=)`: `top=0` is a point, `top=0.6` a frustum whose top is
60% of the base.

```python
from openfusion import *

plinth = shapes.pyramid(base=30, h=8, top=0.8)
shaft = shapes.pyramid(base=12, h=60, top=0.7, at=plinth.anchor("+Z").offset(z=-0.2))
cap = shapes.pyramid(base=8.4, h=6, at=shaft.anchor("+Z").offset(z=-0.2))
join(plinth, [shaft, cap])
expect(plinth, solids=1)
```

## Round things

### A dome with a lip

```python
from openfusion import *

lip = cylinder(r=21, h=3)
dome = shapes.dome(d=40, at=lip.anchor("+Z").offset(z=-0.2))
join(lip, [dome])
shell(lip, 1.5, faces=[lip.face("-Z")])
expect(lip, solids=1)
```

### A knurled grip

Grooves patterned round the axis, cut in one step.

```python
from openfusion import *

knob = cylinder(r=12, h=14)
groove = box(length=1.2, width=1.2, height=16, origin="center", at=knob.anchor("axis").offset(x=12, z=7))
rotate(groove, 45)
cut(knob, [pattern_circ(groove, 30, axis=knob.anchor("axis"))])
expect(knob, solids=1)
```

### Details round a cylinder

Every angle a frame on the surface (`side(angle=, z=)`, Z pointing out), so radial parts
stand straight out of it.

```python
from openfusion import *

tank = cylinder(r=15, h=40)
for a in range(0, 360, 45):
    stub = cylinder(r=1.5, h=4.3, at=tank.anchor("side", angle=a, z=30).offset(z=-0.3))
    join(tank, [stub])
band = torus(R=15, r=1, at=tank.anchor("axis").offset(z=12))
join(tank, [band])
expect(tank, solids=1)
```

### A spoked wheel

```python
from openfusion import *

rim = shapes.tube(d=60, length=10, wall=4)
hub = cylinder(r=7, h=10)
spoke = box(length=23, width=3, height=6, origin="center_xy", at=hub.anchor("axis").offset(x=18, z=2))  # 6.5 to 29.5: hub to inside the rim wall
join(rim, [hub, pattern_circ(spoke, 6, axis=hub.anchor("axis"))])
hole(hub.anchor("+Z"), d=6, body=rim)          # hub was joined into the rim: say so
expect(rim, solids=1)
```

### An engine cluster

One bell revolved from its half outline, then patterned round the cluster's axis.

```python
from openfusion import *

block = cylinder(r=18, h=10)
outline = profile(points=[(0, 0), (4, 0), (4, 2), (7.5, 14), (6.8, 14), (3.2, 2.6), (0, 2.6)],
                  at=world.anchor("XZ").offset(x=10))
bell = revolve(outline, axis="Y")
move(bell, dz=9.8, frame="world")
bells = pattern_circ(bell, 3, axis=block.anchor("axis"))
join(block, [bells])
expect(block, solids=1)
```

The outline is drawn 10 mm off the cluster's axis (`offset(x=10)` on the XZ plane), so its
own Y axis, the revolve axis, is the bell's axis.

## Architecture

### A pointed (lancet) window cut through a wall

A sketch with two arcs, on the wall's face; a sketch on a face extruded negative cuts into it.

```python
import math
from openfusion import *

wall = box(length=60, width=4, height=50, origin="center_xy")
w, h = 10, 20
apex = h + w * math.sqrt(3) / 2
window = sketch(at=wall.anchor("-Y").offset(y=-15),
                points={"bl": (-w / 2, 0), "br": (w / 2, 0), "sr": (w / 2, h), "sl": (-w / 2, h),
                        "top": (0, apex)},
                curves={"sill": ("line", "bl", "br"), "jamb_r": ("line", "br", "sr"),
                        "arc_r": ("arc", "sl", "sr", "top"), "arc_l": ("arc", "sr", "top", "sl"),
                        "jamb_l": ("line", "sl", "bl")})
extrude(window, -5)
expect(wall, solids=1)
```

Each arc is centred on the opposite springing point: an equilateral gothic arch.

### Battlements

```python
from openfusion import *

wall = box(length=80, width=6, height=30, origin="center_xy")
gap = box(length=5, width=8, height=5, origin="center", at=wall.anchor("+Z").offset(x=-35, z=2))
cut(wall, [pattern_rect(gap, x=(8, 10), frame="world")])
expect(wall, solids=1)
```

### Stairs

```python
from openfusion import *

floor = box(length=40, width=30, height=2, origin="center_xy")
for i in range(8):
    step = box(length=4, width=12, height=2 * (i + 1) + 0.2, origin="corner",
               at=floor.anchor("+Z").offset(x=-16 + 4 * i, y=-6, z=-0.2))
    join(floor, [step])
expect(floor, solids=1)
```

## Panels, vents and surface treatments

### A hexagonal vent grid

Rows offset by half a pitch; every cutter in one cut.

```python
import math
from openfusion import *

panel = box(length=70, width=50, height=3, origin="center_xy")
cells, a, pitch = [], 2.2, 5.4
for row in range(6):
    for col in range(9):
        x = -21.6 + col * pitch + (pitch / 2 if row % 2 else 0)
        y = -13 + row * pitch * math.sqrt(3) / 2
        cells.append(polygon(6, -5, a=a, at=panel.anchor("+Z").offset(x=x, y=y, z=1), spin=30))
cut(panel, cells)
expect(panel, solids=1)
```

### Raised plating and engraved panel lines

Plates joined proud of the surface; grooves batched into one cut.

```python
from openfusion import *

hull = box(length=100, width=40, height=20, origin="center_xy")
plates = [box(length=l, width=w, height=0.8 + 0.2, origin="center_xy",
              at=hull.anchor("+Z").offset(x=x, y=y, z=-0.2))
          for x, y, l, w in [(-30, 8, 30, 14), (-30, -8, 30, 14), (10, 0, 40, 30)]]
join(hull, plates)
lines = [box(length=0.5, width=42, height=0.6, origin="center", at=hull.anchor("+Z").offset(x=x))
         for x in (-46, -12, 32)]
cut(hull, lines)
expect(hull, solids=1)
```

### An inset panel with a raised insert

Cut the recess first, then join what sits in it. On a side face's anchor a box's `length` runs
across the face, its `width` **up** the face and its `height` **out** of it, so a recess is a
negative height starting a little outside the face.

```python
from openfusion import *

door = box(length=40, width=4, height=60, origin="center_xy")
face = door.anchor("-Y")                                          # x across, y up, z out
recess = box(length=30, width=48, height=-2.5, origin="center_xy", at=face.offset(z=0.5))
cut(door, [recess])                                               # 2 mm deep
insert = box(length=26, width=44, height=1.3, origin="center_xy", at=face.offset(z=-2.1))
join(door, [insert])                                              # stands 0.8 mm proud of the floor
expect(door, solids=1)
```

## Wings, struts and frames

### A tapered, swept wing from airfoil sections

The NACA 4-digit thickness formula gives a symmetric airfoil; root and tip sections with the
same point count loft smoothly. Sections are drawn on the XZ plane (chord along X, thickness
along Z) and offset along the span (world +Y is `offset(z=-span)` on that plane).

```python
import math
from openfusion import *

def airfoil(chord, t=0.12, n=16):
    xs = [0.5 * (1 - math.cos(math.pi * i / n)) for i in range(n + 1)]
    yt = lambda x: 5 * t * (0.2969 * math.sqrt(x) - 0.1260 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1015 * x ** 4)
    upper = [(chord * x, chord * yt(x)) for x in reversed(xs)]
    lower = [(chord * x, -chord * yt(x)) for x in xs[1:]]
    return upper + lower

root = profile(points=airfoil(40), at=world.anchor("XZ"))
tip = profile(points=airfoil(18), at=world.anchor("XZ").offset(x=16, z=-70))   # swept back 16, 70 out
wing = loft(sections=[root, tip])
expect(wing, solids=1)
```

### A strut between two points

A construction axis through two points has an anchor at its start whose Z points at the end:
a cylinder built there with the right length spans the gap. Wrap it in a helper for trusses.

```python
import math
from openfusion import *

def strut(p, q, r=1.0):
    a = axis(points=(world.point(*p), world.point(*q)))
    return cylinder(r=r, h=math.dist(p, q), at=a.anchor("start"))

top = [(0, 0, 30), (40, 0, 30)]
bottom = [(0, 0, 0), (20, 0, 0), (40, 0, 0)]
chord = strut(top[0], top[1], 1.5)
members = [strut(bottom[0], bottom[2], 1.5), strut(bottom[0], top[0]), strut(bottom[1], top[0]),
           strut(bottom[1], top[1]), strut(bottom[2], top[1])]
nodes = [sphere(r=2, at=world.point(*p)) for p in top + bottom]
join(chord, members + nodes)
expect(chord, solids=1)
```

Spheres at the nodes make the struts overlap generously, so the truss fuses into one solid.

## Mounting on awkward surfaces

### Upright on a slope

A face anchor on a sloped face, levelled so the part's X stays horizontal.

```python
from openfusion import *

ramp = shapes.wedge(length=60, width=30, h=20)
sign = box(length=12, width=8, height=2.3, origin="center_xy",
           at=ramp.face("slope").anchor().level().offset(z=-0.3))
join(ramp, [sign])
expect(ramp, solids=1)
```

### Along a curved path

A sweep carries a constant section along a path: a rail along a deck edge, a cable, a pipe.

```python
from openfusion import *

deck = box(length=80, width=30, height=6, origin="center_xy")
route = profile(points=[(-38, -13), (30, -13), (38, -5), (38, 13)], closed=False,
                at=deck.anchor("+Z").offset(z=1.2))
rail = sweep(profile(r=1, at=route.anchor("start")), route)
posts = [cylinder(r=0.8, h=1.5, at=deck.anchor("+Z").offset(x=x, y=-13, z=-0.2)) for x in range(-35, 30, 10)]
join(deck, [rail] + posts)
expect(deck, solids=1)
```
