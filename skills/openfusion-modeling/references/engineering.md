# Engineering: functional parts and design for 3D printing

Engineering work is defined by requirements: a part must fit, hold, move, survive and print.
Every dimension is a promise. This page collects the design rules that matter for printed
functional parts and how to express them in OpenFusion. The numbers are well-established
starting points from printer makers, print services and the maker community; they vary with
printer, material and settings, so for critical fits **print a test coupon** and adjust the
parameter, which is exactly why fits belong in the parameter table.

## The engineering mindset in a script

1. **Requirements first.** Before modelling, write down the envelope, the mating parts and
   their sizes, fasteners, loads, the material and process, and the print orientation. Ask the
   person about anything where a wrong guess is expensive (a screw size, which face must be
   flat, a part it must clear).
2. **Datums.** Decide which faces and axes everything is measured from (the mounting face,
   the bore axis, the centre plane) and build the first body around them. Positions then come
   from anchors on those datums.
3. **Parameters for every requirement**, with comments saying where each number comes from
   ("PCB is 85 × 56, holes 58 × 49 apart, M2.5").
4. **Checks for every requirement**: envelope (`expect(fits_in=)`), fits (`clearance`), walls
   (`min_wall`), printability (`max_overhang`), one solid.
5. **Flex it**: build at the extremes of each parameter.

```python
from openfusion import *

params({
    "pcb_l":   85 * mm,    # board size from the datasheet
    "pcb_w":   56 * mm,
    "hole_dx": 58 * mm,    # mounting hole spacing
    "hole_dy": 49 * mm,
    "wall":   2.0 * mm,    # five perimeters at 0.4 mm
    "gap":    1.0 * mm,    # air round the board
    "post_h":  5 * mm,     # standoff height under the board
})

inner_l, inner_w = P.pcb_l + 2 * P.gap, P.pcb_w + 2 * P.gap
case = box(length=inner_l + 2 * P.wall, width=inner_w + 2 * P.wall, height=25, origin="center_xy")
shell(case, P.wall, faces=[case.face("+Z")])
floor = case.anchor("-Z").flipped().offset(z=P.wall - 0.3)       # on the inner floor, sunk 0.3
for sx in (-1, 1):
    for sy in (-1, 1):
        post = cylinder(r=3.2, h=P.post_h + 0.3, at=floor.offset(x=sx * P.hole_dx / 2, y=sy * P.hole_dy / 2))
        join(case, [post])
        hole(post.anchor("+Z"), d=2.2, depth=P.post_h, body=case)  # self-tapping M2.5
expect(case, solids=1, fits_in=(250, 210, 220))
min_wall(case, 1.2)
```

## Walls and minimum features (FDM, 0.4 mm nozzle)

| Feature | Minimum | Comfortable |
|---|---|---|
| Wall | 0.8 mm (two perimeters) | 1.2 to 2.0 mm for functional parts |
| Wall thickness steps | multiples of the line width (0.4 to 0.45 mm) | |
| Vertical pin / post | 2 mm diameter | 3 mm or more; fillet the root |
| Hole that must stay open | 1 mm | 2 mm or more |
| Embossed / engraved text | 0.4 to 0.5 mm stroke, 0.3 mm depth | 0.6 mm depth on vertical faces |
| Gap that must stay open between parts | 0.3 mm | 0.4 to 0.5 mm |

Prefer ribs to thick walls: a 1.6 mm wall with ribs is stiffer, lighter, faster to print and
warps less than a solid 5 mm wall.

## Holes

- **Printed holes come out small**, by 0.1 to 0.3 mm on FDM (the polygonal path and squeezed
  plastic). Add an allowance (`hole(..., allowance=0.2)`) or size holes up, and for precision
  print 0.1 to 0.2 mm under and drill or ream.
- `hole(size="M3", fit="clearance")` uses ISO 273 clearance sizes (3.4 mm for M3); `"close"`
  and `"loose"` are tighter and looser.
- **Vertical holes** (axis along Z as printed) are round and accurate. **Horizontal holes** sag
  at the top because the top is an unsupported overhang. Fix: a **teardrop** profile (a 45°
  point at the top, which prints without support), or a flat top (a "bridged" hole), or orient
  the part so the hole is vertical.

```python
import math
from openfusion import *

block = box(length=40, width=20, height=30, origin="center_xy")
r = 2.6                     # for a 5 mm rod with clearance
arc = [(r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for a in range(135, 406, 15)]   # round from 135° down to 45°
tear = profile(points=arc + [(0, r * math.sqrt(2))],
               at=world.anchor("XZ").offset(y=15, z=-11))          # behind the block, point up
extrude(tear, 22, op="cut", target=block)                          # straight through along Y
expect(block, solids=1)
```

## Fits and clearances

Clearances are per side (the gap between one surface and its mate). Start here and tune with
a test print:

| Fit | Gap per side | Use |
|---|---|---|
| Press / interference | 0 to 0.1 mm | pins pressed into holes, bearings |
| Snug / location | 0.1 to 0.2 mm | lids that stay put, aligned parts |
| Sliding | 0.2 to 0.3 mm | lids, drawers, telescoping parts |
| Free / loose | 0.4 to 0.5 mm | rotating joints, parts assembled by hand |
| Print-in-place moving parts | 0.3 to 0.5 mm or more | hinges and joints printed assembled |

Put the fit in a parameter (`"fit": 0.25 * mm`) and derive both mating sizes from one nominal
size plus or minus the fit, so they can never drift apart. Check it with
`clearance(a, b, min=..., max=...)`.

## Overhangs, bridges and orientation

- **Overhangs**: surfaces leaning more than about **45° from vertical** need support. Design so
  they don't: chamfer rather than fillet the undersides of features, put a 45° taper under
  ledges, and `max_overhang(part, 45)` after `place_on_bed`.
- **Bridges**: flat spans between two supports print cleanly up to about 10 to 20 mm (longer with
  tuned cooling). Keep unsupported spans short or add a central support rib.
- **Bottom edges**: a 0.4 to 0.6 mm × 45° chamfer on edges touching the bed hides elephant's foot
  (the first layers spreading) and makes parts fit their mates. A fillet there is an overhang.
- **Strength is anisotropic**: parts are weakest between layers. Orient so loads run along the
  layers (in X and Y), not across them: a hook printed lying down is far stronger than one
  printed standing up; snap-fit arms should lie in the XY plane.
- **First layer**: a large flat face on the bed prints best and holds best. Choose the print face
  early, design so it is flat, and `place_on_bed(part, face=...)` at the very end.

## Fasteners

**Heat-set inserts** (the best way to put durable threads in a printed part):

| Insert | Hole | Boss outer diameter | Depth |
|---|---|---|---|
| M2.5 | 3.6 to 3.8 mm | 5.5 mm or more | insert length + 0.5 mm |
| M3 | 4.0 to 4.2 mm | 6.5 to 7 mm or more | insert length + 0.5 mm |

Check the insert maker's table; holes slightly over the nominal help on FDM. Give bosses at
least 1.6 mm of wall round the insert and fillet them to the floor.

**Nut traps**: a hexagonal pocket sized across the flats plus 0.15 to 0.2 mm per side
(`polygon(6, h, a=s / 2 + 0.2)` as a cutter, M3 nut s = 5.5 mm), with a clearance hole through.
Orient so the pocket's open side is up or vertical; slot-style traps let a nut slide in from the
side.

**Self-tapping screws into plastic**: a pilot of roughly 0.8 × the screw's major diameter
(2.0 to 2.2 mm for M2.5, 2.5 mm for M3), in a boss with at least 2 mm of wall.

**Modelled threads**: reliable on FDM from about M6 up, with 0.2 to 0.4 mm `allowance`; finer
threads are better as inserts or tapped by hand into a tap-drill hole (`fit="tap_drill"`).

## Snap fits, hinges and flexures

- **Cantilever snap fits**: the arm's strain sets whether it breaks. Make it long (five or more
  times its thickness), thin at the root, with a generous root fillet (sharp root corners are
  where they snap), and print it lying flat so it bends along the layers. PETG and nylon forgive
  far more than PLA.
- **Living hinges** need polypropylene or similar; in PLA and PETG use a pin hinge instead.
- **Print-in-place hinges** need 0.3 to 0.5 mm or more clearance all round and a check:
  `no_interference([leaf_a, leaf_b, pin])` and `clearance(leaf_a, pin, min=0.3)`.

## Enclosures

- Shell a box; leave the lid face open; put the lid's lip inside the opening with a sliding fit.
- Screw posts or insert bosses in the corners, joined to the walls by ribs so they do not snap.
- Vents as patterned slots cut through a wall; cable entries as slots open to an edge so the
  cable can be pressed in.
- Standoffs for boards: height from the parameter table, holes from the board's datasheet.
- Check fits between lid and case, and board and posts, with `clearance`.

## Gears and mechanisms

`gear(module, teeth, thickness, backlash=, bore=)`: module 1 or more for FDM (0.5 to 0.8 works
on resin), 20° pressure angle, 0.1 to 0.2 mm backlash, centres `module × (z1 + z2) / 2` apart,
turned half a tooth to mesh. Check with `clearance(g1, g2, min=0.02, max=0.4)`. Wider gears
carry more load; helical or herringbone gears run quieter and stay engaged.

## Large parts: splitting for the print bed

- Split along flat planes where a seam will hide or matter least (`split(body, plane=...)`),
  and lay each piece on its cut face.
- Add alignment: holes in both halves for printed or bought pins (dowels) with 0.2 to 0.5 mm
  clearance, or a key and slot; square or D-shaped pins stop rotation.
- Dovetails or keyed seams add glue area and lock the joint for load-bearing seams.
- Check each piece fits the bed: `expect(piece, fits_in=(bed_x, bed_y, bed_z))`.

## Resin (SLA/MSLA) differences

- Walls can be much thinner (0.4 mm for small detail, 1 mm or more for parts that take load).
- Engraved detail down to about 0.15 mm, embossed to about 0.1 mm.
- Parts closer than about 0.4 mm may fuse.
- Hollow parts need **drain holes** (2.5 mm or more) and a vent, or resin is trapped inside.
- Supports leave marks: orient so they land on faces nobody sees.

## Engineering checklist

- [ ] Every requirement in the parameter table, with its source.
- [ ] Mating sizes derived from one nominal plus or minus a fit parameter.
- [ ] Holes sized for the process; horizontal holes teardropped or reoriented.
- [ ] Walls at least 1.2 mm (FDM) and `min_wall` passing.
- [ ] Bottom edges chamfered, undersides at 45° or steeper, `max_overhang` passing in print
      orientation.
- [ ] Loads along the layers.
- [ ] Fasteners: inserts, nut traps or pilots sized from the tables above.
- [ ] `expect`, `clearance`, `no_interference` for every fit.
- [ ] Builds at the extremes of its parameters.
- [ ] `place_on_bed` last; exported as 3MF (and STEP for anyone who will modify it).
