# Naming rules (exact)

Names are derived from what made the geometry, never from the order of things on screen, so a
name keeps meaning the same face when you change sizes or add steps earlier in the timeline.
You can refer to geometry in three ways; use the first that fits:

1. **Design anchors** (`plate.anchor("+Z")`, `hull_c.stern.anchor("-X")`) for positions: they
   come from parameters and never move.
2. **Queries** (`case.faces(facing="+Z").max("Z")`, `case.edges(along="Z")`) when the intent is
   a rule ("every vertical outside edge", "the highest upward face"), when you have not run
   `inspect` yet, or when the set changes with parameters.
3. **Names read from `inspect`** (`case.face("cavity.-Z")`, `+Z[slot.-X]`) when you mean one
   particular face, especially a piece of a split face.

## Faces
- A primitive's faces are named by the primitive: box faces by outward normal (`+X`...`-Z`);
  cylinders and cones `+Z`, `-Z`, `side`; spheres and tori `surface`; polygons `s0`...; library
  shapes after their parts (see `primitives.md` and each shape's entry in `api.md`).
- After a boolean, faces **keep their names**. Faces that came from a tool are prefixed with the
  tool's body: `plate.face("post.side")`, `case.face("cavity.-Z")`.
- Fillet and chamfer faces are named after the step and the edge each one rounds:
  `fillet1(+X+Z)`. A fillet follows smooth chains; the faces along the chain are named after
  their own edges in the same way. Patches where several rounded edges meet are `fillet1(corner)`.
- Faces a step creates are named after the step: `extrude3.end`, `extrude3.side(<edge>)`,
  `lug.side(top)` (a sketch extrusion, by sketch curve), `h1.wall`, `h1.cb_floor` (holes),
  `shell1.inner(+Z)`, `text1...`.
- **Pieces are named by what split them.** When a cut or join splits a face, each piece gets, in
  brackets, the faces of the tool that border it: a slot `a` across the top leaves
  `+Z[a.-X]` (beside the slot's -X wall) and `+Z[a.+X]`; a second slot `b` further along makes
  the middle piece `+Z[a.+X,b.-X]`; cutting a piece again adds another bracket
  (`+Z[a.-X][hole.side]`). You can write these down from the script without building it.
  When the tool's faces can't tell the pieces apart (a ring round a cone touches both halves),
  the pieces are named by the body's own faces each one meets and the other doesn't
  (`side[-Z]`: the part of the side that meets -Z); only if that fails too, by position
  (`#0`, `#1`... along the body's X, then Y, then Z).
- **Shorter names find more.** `+Z` means every piece of +Z; `+Z[a.+X]` every piece that borders
  a's +X wall (one bracket entry is enough); the full label is exactly that face. Older numbers
  (`+Z#1`) still find the piece they always meant, and `#0` also finds a face that isn't split.
- **Profiles name their edges:** a `rect` profile's sides are `-Y`, `+X`, `+Y`, `-X` (in its own
  plane); a `points` profile's edge i, from point i to point i+1, is `e<i>`; a circle is `rim`.
  So `extrude(p, 5)` has sides `side(+X)` or `side(e2)`, and a loft's sides are `side(+X)`
  (two sections) or `side(+X)#k` for the span from section k to k+1. A **ruled** loft between
  straight-sided sections has true flat sides: corners, sketches and holes work on them.
- Mirrored bodies use mirrored names: the mirror of `+Y` is `-Y`.
- A label `a.b` means face `b` of body `a`. A label with no dot belongs to the body itself.

## Edges

Edges are named by the two faces they join:
- Two box faces: signs, X before Y before Z: `+X+Z`, `-X+Y`. Cylinder rims: `rim+Z`, `rim-Z`.
- Anything else: `faceA|faceB` (the two face labels, sorted), e.g. `+Z|post.side`,
  `extrude1.end|fillet9(body3.-Y|extrude7.end)`. The split is at the `|` outside brackets.
- When two faces meet along more than one edge, each is `name~1`, `name~2`... (ordered along X,
  then Y, then Z). The name without `~k` means all of them.
- `body.edges("+Z", kind="outer"|"inner"|"all")` is every edge of a face; `body.edges()` is all
  edges; `edge_between(a.face(..), b.face(..))` also works; `body.edges(along="Z")`,
  `body.edges(convex=False)`, `body.edges(type="circle").max("Z")` pick edges by rule.

## Points on a flat face

Points are named after the faces that make them:

| Point | Name | Example |
|---|---|---|
| `face.corner(name)` | the faces either side, counterclockwise about the face's normal | `plate.face("+Z").corner("+X+Y")`, `corner("+X|fillet1(+X+Y)")` |
| `face.mid(name)` | the face across that edge | `plate.face("+Z").mid("+Y")` |
| `face.arc(name)` | the face the round edge bounds | `arc("fillet1(+X+Y)")`, `arc("cutter.side")` |
| `face.hole(name)`, `face.boss(name)` | the hole's wall, the boss's side (any face) | `plate.face("+Z").hole("pin.side")` |
| `face.inner(name)` | corners of an opening that isn't round | `inner("slot.-X|slot.+Y")` |

Two points that would share a name get `~2`, `~3`.

## What never to write
- **Numbered points** (`corner(0)`, `arc(1)`): the number is the point's place around the face,
  and any fillet or cut added earlier renumbers it, silently. Always use names.
- **`new#k` faces** and **`#k` pieces** you didn't check: their numbers are positions. Prefer the
  bracket names, design anchors, or a neighbouring named face.
- **Guessed names.** If `inspect` doesn't list it, it doesn't exist.

If a name stops existing (a fillet removed the corner you picked), the step **fails and lists the
names the face has now**. Nothing is ever silently moved to another point. Read the list and pick
again.

## Component bodies

Steps inside a component are named `<component>/<variable>`, so their faces carry that prefix
once they are joined into another body: `ship.face("hull_c/keel.end[-Z]")` is the keel's end
face (the keel was made inside component `hull_c`), split by the hull's `-Z` face. Read these
labels from `inspect`; write the full label when a shorter one matches several pieces.

## Queries in one table

| Query | Picks |
|---|---|
| `b.faces(type="plane" \| "cylinder" \| ...)` | faces by surface type |
| `b.faces(facing="+Z")`, `facing="Z"` (either way), `facing=(x, y, z)` | flat faces facing a direction |
| `b.faces(named="fillet1(*")` | faces whose name matches the pattern (`*`, `?`) |
| `b.edges(type="line" \| "circle" \| "curve")` | edges by kind |
| `b.edges(along="Z")` | straight edges along a direction |
| `b.edges(convex=True)` / `convex=False` | outside edges / inside corners |
| `.max("Z")`, `.min("Z")` | the ones furthest / least far along an axis |
| `.largest()`, `.smallest()`, `.longest()`, `.shortest()` | by area / length (ties: all) |
| `.nearest(anchor)` | the ones closest to a point |
| `.one()` | exactly one, or an error listing what matched |
| `a \| b`, `a - b` | union / difference |
| `face_query.edges("outer")`, `face_query.anchor()` | edges of the faces found / an anchor on them |

Directions are in the body's own frame unless `frame="world"`. A query that finds nothing is an
error naming what the body has; an anchor on a query never falls back to the body's origin.
