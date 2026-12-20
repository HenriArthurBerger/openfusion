# Replicating a design from reference images

The task: the person shows you images of a ship, a vehicle, a prop or a building and wants a
model of it. This is the hardest common request, and agents usually fail it the same way: they
glance at the picture, write a long script of plausible parts, and produce something that
contains the right vocabulary (a hull, towers, engines, greebles) with the wrong proportions,
missing major forms, and detail sprinkled evenly everywhere. The fix is a disciplined
process: **measure first, block out and match silhouettes, then detail**, comparing against the
references at every stage.

Read `model-making.md` (the craft) and `modular-builds.md` (the method) alongside this page.

## Step 1: Understand the references

For every image, write down:

- **What view it is**: an orthographic side, top, front or rear view (a blueprint, a
  three-view drawing, a side profile), or a **perspective** view (a render or photo from an
  angle). Orthographic views carry true proportions; perspective views foreshorten (near parts
  look bigger) and are for understanding shapes and details, not for measuring lengths.
- **Which way the subject faces** in it, and which parts are visible.
- **What it shows that the others do not**: the underside, the stern, the cross-section shape.

Drawings are best for scale and proportion; photos and renders are best for detail and for
how surfaces actually curve. When views disagree (concept art often does), prefer the
orthographic views for proportions and say which you chose.

## Step 2: Fix the conventions

Decide once, and write it in the script's docstring:

- **Length along world X, the front (bow) at +X, up along +Z, the subject's left at +Y.**
- Then `openfusion render --view front` shows the subject's **right side** as a side elevation
  (looking along +Y), `--view back` the left side, `--view top` the plan, `--view right` the
  bow-on view (looking along -X), `--view left` the stern. These are orthographic, so they can
  be compared directly with orthographic references.
- The model sits on its keel or belly at z = 0, centred on y = 0 (the symmetry plane), with
  x = 0 at the stern or the centre, whichever is easier to measure from.

## Step 3: Measure into a table

Choose one **master dimension**, usually the overall length `L`, and make it a parameter.
Express every other dimension as a fraction of it, measured from the references. If you can
see the images, measure in pixels: the length of the subject in the side view is N pixels;
a feature starting at pixel x0 and ending at x1 is at `(x0 - stern) / N` of L. Do this for
every major form and write the results into the script as a table:

```python
from openfusion import *

params({"L": 240 * mm})      # overall length; everything below is a fraction of it

# measured from the side view (s) and top view (t): fraction of L
DIM = {
    "beam":        0.165,    # t: widest point
    "beam_at":     0.42,     # t: where the widest point is, from the stern
    "depth":       0.095,    # s: keel to main deck
    "prow_len":    0.22,     # s/t: length of the tapering prow
    "tower_x":     0.36,     # s: front face of the bridge tower, from the stern
    "tower_h":     0.11,     # s: tower height above the deck
    "engine_r":    0.045,    # rear view: main engine bell radius
}
d = {k: v * P.L for k, v in DIM.items()}
```

Write down **counts and positions** of every repeated major feature too: "4 turrets on the
dorsal centreline at 0.18, 0.30, 0.55, 0.67 L; 2 per side on the flanks at 0.25 and 0.5 L";
"3 main engines in a triangle; 4 small ones". Miscounted turrets and missing engines are the
most visible errors in a finished replica.

Cross-check each dimension in two views where you can (the beam in the top view and the front
view should agree). For perspective images, use known proportions within the image (a
feature's width relative to another at the same depth), and treat the numbers as estimates.

## Step 4: Inventory the forms

From the references and the table, write the parts tree (`modular-builds.md`, step 1):

- the **primary masses** (the three to six volumes that make the silhouette);
- the **secondary forms** (each a module with its mount point and direction);
- the **detail zones**: where detail concentrates (around the engines, along the trench, on the
  superstructure) and where the surface is calm.

Describe the **shape language**: faceted or smooth, the typical angles of the chamfers, whether
edges are crisp or rounded, vertical gothic or long and horizontal. This decides the
operations: ruled lofts and chamfers for armoured faceted forms, smooth lofts and revolves for
organic ones.

## Step 5: Block out and match silhouettes

Build only the primary masses, from the table. For a hull, take **stations**: at five to eight
positions along the length, read the half-width from the top view and the height (keel and
deck lines) from the side view at that x, and the cross-section shape from the bow-on view and
the perspective images. Build every station with one function so they match (see
`lofts-and-profiles.md`), and loft them.

Then **render the same views as the references** and compare:

```bash
openfusion render ship.ofs -o block.png --view front --view top --view right --size 600
```

Compare outline against outline: overall length to height ratio, where the widest point is,
the angle and length of the prow, the height and position of the superstructure, where the
engines end. Write the differences as concrete statements ("the prow is about 20% too short",
"the tower starts too far forward, at 0.42 L instead of 0.36 L"), change the table, rebuild,
re-render. **Do not start detail until the silhouettes match** within a few percent from every
reference view. This is the stage that decides whether the model will look like the subject.

If you cannot view images, compare numbers: the bounding box, `inspect --at` on the key anchors,
and `expect(..., size=...)` against the measured table.

## Step 6: Secondary forms, module by module

Build each secondary form as a module at the origin, in its own scratch file, checking it
against the references in isolation (render it from the matching views), then mount it on its
hardpoint. Keep the measured table as the source of every size and position, so a correction
in one place moves everything that depends on it. Re-render the whole model after each module
and compare again.

## Step 7: Detail with the reference's rhythm

You will not reproduce every greeble, and you should not try. Reproduce the **character**:

- **Where** detail is dense and where it is calm (map the zones from the references).
- **What kind** of detail it is (panel lines, vents, pipes, plating, windows, turrets).
- **The rhythm**: the spacing of ribs, the number of window rows, the size steps from big
  detail to small.
- **The distinctive details first**: anything a person would point at (a particular antenna, an
  emblem, the shape of the bridge windows), then the generic texture.

Use detail modules (`model-making.md`) so a vent or a hatch type looks the same everywhere it
appears.

## Step 8: Final comparison and hand-over

Render all the reference views and an iso view, compare against the references one last time,
and tell the person:

- which references you used for what, and what you assumed where they were ambiguous or
  disagreed;
- the main parameters (`L`, any scale or detail-density parameters) and what they change;
- what you simplified (fine greebles approximated by a few modules) and what you could add
  next.

## Working without seeing the images

Some agents receive images they cannot inspect directly. Then:

- Ask the person for the key numbers (overall length, height, beam, the position of the main
  features as fractions of the length) or for an orthographic three-view.
- Use any text the person gives about the design as the inventory.
- Verify with numbers (`inspect`, `expect`), and state clearly that the proportions are from
  the description, not measured from the pictures.

## Common errors in replicas

- **Measuring from perspective images.** Use them for shape, not length.
- **Starting with detail.** Every hour spent on greebles before the silhouette matches is
  wasted when the hull's proportions change.
- **Missing forms.** Count everything in the inventory, then check each one exists in
  `inspect --no-faces --no-edges` and in the renders.
- **Even detail everywhere.** Map the reference's detail zones and follow them.
- **Inventing instead of looking.** When unsure what a part looks like, look again at the
  references (or ask), rather than filling in with generic sci-fi parts.
- **No comparison loop.** Every stage ends with renders of the reference views placed against
  the references and a written list of differences.
