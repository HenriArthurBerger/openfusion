# Placing things: anchors, frames, place, move, patterns and mirror

Positioning is where agents lose most of their time and most of their accuracy. This page is
the complete toolkit: how anchors and their frames work, how to put a part on another part,
how to repeat and mirror, and how to check where a reference really lands.

## Frames

An anchor is a **frame**: an origin plus X, Y and Z axes (right-handed; Y = Z × X). On a face,
**Z points out of the face**. On a primitive's own anchors (`"+Z"`, `"center"`), Z follows the
part's build direction or the face's outward normal.

Anything you create with `at=anchor` is built in that anchor's frame: its local Z along the
anchor's Z, its angle 0 along the anchor's X. So "on top of", "sticking out of the side of",
"hanging under" are all the same instruction with a different anchor.

### Box anchor frames (verified against the engine)

| Anchor | origin | X | Y | Z (out) |
|---|---|---|---|---|
| `"+Z"` | top centre | +X | +Y | +Z |
| `"-Z"` | bottom centre | +X | **-Y** | **-Z** |
| `"+X"` | +X face centre | +Y | +Z | +X |
| `"-X"` | -X face centre | -Y | +Z | -X |
| `"+Y"` | +Y face centre | -X | +Z | +Y |
| `"-Y"` | -Y face centre | +X | +Z | -Y |
| `"center"` | middle | +X | +Y | +Z |
| `"+X+Z"` (an edge) | edge middle | along the edge | | diagonal out |
| `"+-+"` (a corner) | that corner | | | diagonal out |

On every side face, local **Y is up** (world +Z for an upright box) and X runs to the right
as you look at the face from outside. That makes side faces behave like a wall you stand in
front of: `.offset(x=10, y=5)` is 10 to the right and 5 up.

Cylinders and cones: `"+Z"`/`"-Z"` like a box, `"axis"` (the base centre, Z along the axis),
`side(angle=, z=)` and `rim+Z(angle=)` (on the surface at that angle, Z out radially).

World references: `world.anchor("XY")` (the bed; also `world.bed`), `world.anchor("XZ")`
(X along X, Y along world Z, Z toward -Y), `world.anchor("YZ")` (X along world Y, Y along world
Z, Z toward +X), `world.point(x, y, z)` (a frame at that point, axes as the world's).

### Modifiers

Every anchor reference takes modifiers, applied **in the order written**, each in the frame
the previous one left:

- `.offset(x, y, z)`: move in the anchor's own frame.
- `.spin(angle)`: turn about its Z.
- `.flipped()`: turn Z round (X kept).
- `.level(toward="X")`: keep Z, turn X as nearly as possible toward world +X (or `"Y"`, `"-X"`
  ...). Use it on every face anchor of a sloped or curved face you mount on, so the part comes
  out upright and predictable.

`a.flipped().offset(z=1)` moves 1 mm *into* the face; `a.offset(z=1).flipped()` moves 1 mm out
of it and then turns round. When in doubt, check (below).

**The sizes trap.** A part built on an anchor takes its sizes in that anchor's frame too. A box
on a side face's anchor has its `length` across the face, its `width` **up** the face and its
`height` **out** of the face: a panel on a wall is `box(length=30, width=48, height=1, at=wall.anchor("-Y"))`,
and a recess in it is a negative `height` starting a little outside the face.

**The frame trap.** Offsets are in the anchor's frame, not the world's. On a `-Z` anchor,
`.offset(z=2)` goes 2 mm **down** (out of the bottom face) and `.offset(y=5)` goes toward world
**-Y**. To go up from a floor, use the floor's top anchor or flip first:
`floor.anchor("-Z").flipped().offset(z=2)`.

## Checking where a reference lands

Never trust an anchor expression you have not checked when the position matters:

```bash
openfusion inspect part.ofs --no-faces --no-edges --at 'deck.anchor("+Y").offset(x=10, y=3)'
```

prints the frame's origin and axes, or exactly why it can't be resolved. It also takes a
script variable (`--at mount_point`). `openfusion render part.ofs -o v.png --at 'REF'` draws it
as a red dot on the model.

## Putting a part on another: `at=` and `place`

There are two ways to position a part, and they compose:

1. **Build it where it goes**: `cylinder(r=3, h=10, at=plate.anchor("+Z").offset(x=12))`. Best
   for simple features made directly on a body.
2. **Build it anywhere, then place it**: `place(src_anchor, onto=target_anchor, mode=...)` moves
   the whole body that owns `src_anchor` so that anchor lands on the target anchor. Best for
   modules and anything with its own interface points.

```python
from openfusion import *

base = box(length=60, width=40, height=8, origin="center_xy")
pillar = box(length=10, width=10, height=30, origin="center_xy")
cap = cylinder(r=8, h=4)
place(pillar.anchor("-Z"), onto=base.anchor("+Z").offset(x=15, z=-0.3))   # stand it on the base
place(cap.anchor("-Z"), onto=pillar.anchor("+Z"))                         # cap on the pillar
join(base, [pillar, cap])
```

`place` modes:

- `"mate"` (default): the two Z axes point at each other: faces touch, the way you stack a
  part on a surface or put a wing root against a fuselage side.
- `"flush"` / `"axis"`: the Z axes point the same way: tops level with each other, or a pin
  aligned along a bore.
- `gap=` moves along the target's normal (negative sinks it in), `angle=` spins about it,
  `offset=(x, y)` slides in the target's plane.

Passing bodies instead of anchors (`place(pillar, onto=base)`) means the source's `-Z` onto the
target's `+Z`.

## Moving and turning: `move`, `rotate`

`move(body, dx=, dy=, dz=, rx=, ry=, rz=, frame="local", pivot=, to=, point=, copy=False)`
turns (degrees, about X then Y then Z through `pivot`) and slides a body.

- **`frame="local"` is the default** and means the body's own axes. For a box built at the
  origin those are the world's; for a loft, a profile-made body or anything rotated they are
  not, and `dy=80` may well move it up. When you mean world directions, say `frame="world"`.
- `move(body, point=anchor, to=anchor_or_xyz)` slides so one point lands on another: a
  translation-only cousin of `place`.
- `copy=True` moves a copy and leaves the original.
- `rotate(body, angle, about=anchor)` turns about the anchor's Z (or `axis="X"|"Y"|"Z"`,
  `frame="world"`).

Prefer `place` and `at=` to `move` for anything that relates to another part: they carry
intent; a move by numbers does not.

## Repeating: patterns and loops

`pattern_rect(seed, x=(count, spacing), y=..., z=..., frame="local" | "world", along=anchor)`
and `pattern_circ(seed, count, axis=anchor_or_edge_or_round_face, angle=360)` make copies of a
body and return a **group**: `g[0]` is the seed, `g[1]`... the copies (bodies `g_1`...). Pass
the whole group as tools: `cut(plate, [vent_group])`.

- The default axes are **the seed's own**, which for a placed, rotated or extruded seed may not
  be what you expect. Use `frame="world"` for world directions, or `along=face.anchor().level()`
  to run copies along a surface (they follow its slope).
- Negative spacing runs the other way.
- Derive counts from sizes so a row stays evenly filled when the model changes:
  `n = max(3, int(P.length / 14))`, spacing `P.length / n`.
- For copies that differ (sizes, kinds, alternating details), use a Python loop instead.

```python
from openfusion import *

panel = box(length=120, width=50, height=4, origin="center_xy")
slot = box(length=3, width=30, height=10, origin="center", at=panel.anchor("+Z").offset(x=-45))
vents = pattern_rect(slot, x=(10, 10), frame="world")
cut(panel, [vents])
bolt = cylinder(r=1.6, h=10, at=panel.anchor("+Z").offset(x=50, y=17, z=2), spin=0)
ring = pattern_circ(cylinder(r=1, h=8, at=panel.anchor("+Z").offset(x=40, z=2)), 6,
                    axis=panel.anchor("+Z").offset(x=50))
cut(panel, [bolt, ring])
```

## Symmetry: mirror

`mirror(body, plane="YZ" | "XZ" | "XY" | anchor)` makes a mirrored **copy** of one body, named
as if built from scratch (the mirror of `+Y` is `-Y`).

Symmetric models (vehicles, ships, figures, most products) should be built as **one side,
then mirrored**:

1. Build every detail of one side and join it onto one **carrier body** for that side (a wing,
   a sponson, a side panel). `mirror` copies a single body, not a group or a list.
2. `other = mirror(carrier, plane="XZ")` (the XZ plane: left/right symmetry for a model whose
   length runs along X).
3. Join both sides to the centre body.

Build the centre body symmetric by construction (centred boxes, sections symmetric about y = 0)
so the halves meet exactly.

## Common placement recipes

- **Sink every join.** A part mounted on a face should start 0.1 to 0.5 mm inside it:
  `face_anchor.offset(z=-0.3)` or `place(..., gap=-0.3)`. Touching faces make separate solids.
- **Cutters start outside.** A pocket cutter on a top face: start 0.5 mm above the face and grow
  down with a negative height, so it overshoots: `box(..., height=-(depth + 0.5),
  at=top.offset(z=0.5))`.
- **Upright on a slope.** `hull.face("side(e2)#1").anchor().level()` then build with `at=`.
- **Radial on a cylinder.** `tank.anchor("side", angle=45, z=20)`: Z points out of the surface.
- **Between two parts.** `plane(mid=(a.face("+X"), b.face("-X")))` is a construction plane half
  way between two parallel faces; its `origin` anchor is the midpoint.
- **On a line of anchors.** A loop over `t` from 0 to 1 with
  `a.offset(x=t * span)` places evenly along a known span; derive the span from parameters.
- **Name what you will reuse.** `set_anchor(body, "mount", at=ref)` gives a point a design-anchor
  name from that step on: `body.anchor("mount")`. Modules should expose their interfaces this
  way (see `modular-builds.md`).
