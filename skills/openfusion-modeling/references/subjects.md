# Subject guides: how particular kinds of things are built

The general method (big to small, modules with named interfaces, verify every stage) applies
to everything. This page adds what is particular to the subjects people ask for most: their
usual primary masses, the operations that suit them, their characteristic details, and their
typical traps.

## Scale reference

Human-scale details tell the viewer how big a model is. At common scales, a 1.8 m person, a
2 m door and a 1 m window are:

| Scale | Person | Door | Window | Typical subjects |
|---|---|---|---|---|
| 1:35 | 51 mm | 57 mm | 29 mm | military vehicles, dioramas |
| 28 mm tabletop (~1:56) | 32 mm | 36 mm | 18 mm | wargaming terrain and vehicles |
| 1:72 | 25 mm | 28 mm | 14 mm | aircraft, small vehicles |
| 1:100 | 18 mm | 20 mm | 10 mm | mecha, architecture |
| 1:285 / 6 mm tabletop | 6.3 mm | 7 mm | 3.5 mm | massed vehicles, terrain |
| 1:350 | 5.1 mm | 5.7 mm | 2.9 mm | ships |
| 1:700 | 2.6 mm | 2.9 mm | 1.4 mm | ships (waterline models) |
| 1:2500 and smaller | < 1 mm | < 1 mm | | sci-fi capital ships; detail becomes texture |

Put the scale in the parameter table (`"scale": 1 / 350`) and size human-scale details from it
(`door_h = 2000 * mm * P.scale`), so the whole model can be rebuilt at another scale.
Then check them against what the printer can resolve (`model-making.md`, minimum detail).

## Ships: naval and sci-fi capital ships

**Masses.** A long hull (often 70 to 85% of the silhouette), a superstructure (bridge, tower,
island), propulsion at the stern, armament along the centreline and flanks. Sci-fi capital
ships add prows, spines, sponsons, hangar decks and engine blocks; their length-to-beam ratio is
usually between 4 and 10.

**Building.**

- Length along world X, bow at +X. Hull as a **ruled loft through stations**: four to eight
  polygonal sections (octagons or chamfered boxes for armoured hulls), read from the side and top
  views at each station (`lofts-and-profiles.md`, `reference-replicas.md`). Crisp facets give the
  "armoured" look and named flat faces to mount on.
- Decks and tiers as stacked, set-back boxes sunk into each other. Superstructure as a module
  mounted on a hardpoint on the deck.
- Engines as a module (revolved bells on a housing) mounted on the stern; clusters by
  `pattern_circ` or a list of positions.
- Turrets as one parameterised module, called at each hardpoint on the centreline (spin 0 or
  180 for fore and aft), and on one flank's carrier, mirrored.
- Armour belts and sponsons: plates on the flank, built on the -Y side and mirrored.

**Characteristic details.** Rows of windows or portholes (patterned cutters), panel lines
along frames, antennas and masts, sensor domes, vents near engines, hangar openings, railings at
deck edges (sweeps and posts), anchors and hawse holes on naval ships.

**Traps.** Hulls that are too short and fat (measure the length-to-beam ratio); superstructures
too tall; turrets facing the wrong way; forgetting the underside (ships are seen from below in
renders and on stands); one big unmergeable hull because details were joined one by one instead
of on carriers.

## Aircraft and small spacecraft

**Masses.** A fuselage (a smooth body of revolution or a loft), wings, tail surfaces, engines
or intakes, a canopy.

**Building.**

- Fuselage as a **smooth loft** through round or elliptical stations, or a **revolve** of its
  side outline when it is round. Nose and tail as small end sections or revolved caps.
- Wings from **airfoil sections**: the root and tip sections with the same point count, lofted;
  taper by scaling the tip, sweep by offsetting it along the chord, **dihedral** by rotating the
  wing about its root edge: `rotate(wing, 5, about=axis(wing.edge("-Y-Z")))`. See the airfoil
  recipe in `recipes.md`.
- Tail fins as thin lofts or extruded profiles with rounded leading edges; one fin and mirror
  for twin tails.
- Canopy as `shapes.dome`, a scaled sphere segment (`intersect` a sphere with a box) or a small
  smooth loft, sunk into the fuselage.
- Intakes and nozzles as cutters plus inserts; engines as revolved modules.

**Characteristic details.** Panel lines following the structure, control-surface lines on wings
and tails (thin cuts), intakes, exhausts, pitot tubes, antennas, landing gear (struts and wheels
from `recipes.md`), weapons pylons.

**Traps.** Wings that do not meet the fuselage (sink the root into it), flat slab wings with no
airfoil, mismatched loft sections that twist, fragile thin trailing edges (thicken for printing
to the minimum detail size).

## Ground vehicles and walkers

**Masses.** A chassis or hull, running gear (wheels, tracks, legs), a turret or cabin.

**Building.**

- Chassis as boxes with chamfered or sloped faces (a ruled loft through a few sections for a
  faceted armour hull). Engine deck, glacis and side skirts as plates.
- Wheels as one module (rim, hub, spokes or a solid disc with detail), placed at each axle
  position, mirrored for the other side. Tracks as a pattern of link boxes along the run, or a
  swept band with patterned grousers.
- Turret as a module on a hardpoint at the turret ring; the barrel as a cylinder or a revolve
  with a muzzle brake.
- **Walkers and mechs**: each limb segment a module with a named **joint anchor whose Z is the
  hinge axis**. A side face's anchor has a horizontal Z: move it to the pivot
  (`thigh.anchor("+X").offset(y=..., z=-half_width)`). Mount the next segment at the joint,
  then pose it with `rotate(segment, angle, about=joint)`. Keep the pose angles as parameters so
  the model can be re-posed.

```python
from openfusion import *

params({"knee": 25})                       # pose angle, degrees
thigh = box(length=8, width=8, height=34, origin="center_xy")
shin = box(length=7, width=7, height=30, origin="center_xy", at=thigh.anchor("+Z").offset(z=-4))
knee = thigh.anchor("+X").offset(y=13, z=-4)     # on the thigh's axis, 4 below its top; Z along +X
rotate(shin, P.knee, about=knee)
joint = cylinder(r=4.5, h=10, at=knee.offset(z=-5))   # the joint housing, centred on the hinge axis
join(thigh, [shin, joint])
expect(thigh, solids=1)
```

**Characteristic details.** Hatches, vision blocks, tool stowage, tow hooks, exhaust grilles,
bolts on armour plates, hydraulic pistons at joints (cylinders between anchor pairs, see the
strut recipe), cable runs.

**Traps.** Wheels that float (sink axles into the hull); symmetric parts built twice instead of
mirrored; joints posed with world-axis rotations that do not follow the limb.

## Buildings, architecture and terrain

**Masses.** Floors or storeys, roofs, towers, wings of the building, the ground or base.

**Building.**

- A **storey as a module** (walls, windows, a cornice), stacked by placing each storey's base on
  the previous one's top anchor; floors as parameters (`n_floors`).
- Window bays as a cutter module (`recipes.md`: lancet window) patterned along each wall, with
  frames and sills joined after the cut.
- Roofs as `shapes.pyramid`, `shapes.wedge`, ruled lofts (hips, mansards), or extruded gable
  profiles.
- Gothic: buttresses (stepped boxes with a chamfered slope and a pinnacle), lancet windows,
  rose windows (a recess with patterned tracery), spires (tapered octagonal lofts, `cone`
  needles), crenellations. Industrial: tanks, pipe runs (sweeps), ladders (rails and patterned
  rungs), walkways and railings, vents and ducts.
- Terrain bases: a slab with a chamfered edge; rubble and texture as clusters of small boxes and
  polyhedra (seeded randomness).

**Traps.** Doors and windows out of scale for the intended figure scale (use the scale table);
walls too thin to print (1.2 mm or more on FDM at the model's size); interiors forgotten when
the model is meant to be open.

## Props, replicas and cosplay parts

- Real-world sizes matter: measure the person or the object the prop goes with.
- Split large props into printable pieces along natural seams, with alignment keys
  (`engineering.md`), and orient pieces so visible surfaces face up or sideways.
- Walls 2 to 3 mm for parts that will be handled, sanded and painted; add 0.2 to 0.3 mm extra on
  visible faces you will sand.
- Leave cavities for electronics, lights and magnets with clearance and access.

## Product enclosures and consumer devices

- A shelled housing split into two halves along a parting line; bosses, ribs, snap fits and
  screw posts from `engineering.md`.
- Openings for buttons, ports and displays as cutters sized from the components' datasheets
  plus clearance.
- Draft on walls if the design will ever be moulded; fillets on the form (before shelling) and
  chamfers on the edges a hand touches.

## Mechanisms, jigs and fixtures

- **Gears**: `gear` with module, teeth, backlash; mesh by centre distance; check with
  `clearance`.
- **Hinges and pivots**: pins in holes with free-fit clearance; print-in-place joints with 0.3 to
  0.5 mm gaps and `no_interference`.
- **Jigs that fit a part**: import the part (`import_file`) or model it, then cut a copy of it,
  grown by the clearance, out of the jig block. A jig is the negative of what it holds.
- **Linkages**: each link a module with joint anchors at its pivots; pose by rotating about them.

## Miniatures and tabletop pieces

- At 28 mm scale, the smallest printable details (resin) are about 0.1 to 0.2 mm; exaggerate
  important features (weapons, heads, hands) by 10 to 20% so they read at arm's length.
- Bases: round or square slabs with a bevelled edge, 25 to 50 mm across.
- Thin protruding parts (spears, antennas) need thickening or a support strategy; avoid
  unsupported spans and undercuts where possible.
