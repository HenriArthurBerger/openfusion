# OpenFusion

Parametric solid modeling for 3D printing where every face, edge and anchor has a
stable name, so changing a parameter and rebuilding never quietly breaks your part.

Model by clicking in the app, by writing a `.ofs` script (plain Python), or both at once:
every click becomes one line in the script, and every script edit shows up in the app.
This covers Phases 1 and 2 of the OpenFusion design doc: the engine, the command line,
and the modeling app.

**Everything is scriptable.** The app has no private features: each tool writes one line of the
same Python API documented below, and a script you write by hand opens in the app with every step
editable. The only things that live outside the script are view settings (camera, what is shown),
Measure, and export choices, which on the command line are `openfusion build` options.

## Install (macOS, Apple Silicon)

Needs Python 3.11 to 3.14. The OpenCASCADE geometry kernel comes as a native arm64 wheel.
macOS's own `python3` (in `/usr/bin`) is 3.9 and too old, so build the venv from a newer one:
Anaconda's (`/opt/anaconda3/bin/python3`) or Homebrew's (`brew install python@3.13`).

```bash
cd openfusion
/opt/anaconda3/bin/python3 -m venv .venv     # or: python3.13 -m venv .venv
source .venv/bin/activate
python --version                             # must say 3.11 or newer
python -m pip install --upgrade pip
python -m pip install -e ".[test]"
python -m pytest                             # about 240 tests, 5 to 10 minutes (shell tests measure every wall)
```

If pip says "editable mode currently requires a setuptools-based build", the venv was made
from a Python that is too old: delete `.venv` and recreate it as above.

No Node.js is needed: the app's frontend ships prebuilt in `openfusion/gui/static/`.

## Quick start

```bash
openfusion new bracket.ofs           # starter script
openfusion gui bracket.ofs           # the modeling app opens in your browser, with this part
openfusion gui ~/models              # ...or with a folder: pick parts from it (each opens in a tab)
openfusion gui                       # ...or the start screen: new part, open, recent, examples
```

`openfusion gui` is one local engine plus a web page on `127.0.0.1` (this computer only). It runs
until you press Ctrl+C in its terminal, picks up edits other programs (an editor, an LLM over
MCP) make to any open part, and moves to the next free port if 8770 is taken. `openfusion app`
shows the same page in its own window instead of the browser (see [The Mac app](#the-mac-app-for-sharing)).
A part's tab appears once its model is built; a part with hundreds of steps can take minutes.

### The modeling app

- **Highlighted edges** (under the cursor or selected) are drawn thick, at a fixed width on screen at
  any zoom, like the anchor dots.
- **Selecting, like Fusion.** A click picks the face or edge under the cursor (the edge wins when
  you're within a few pixels of it); double-click picks the whole body; Shift-click adds. Tools
  take what they need from the selection: **body tools** (Move, Rotate, patterns, Mirror, Copy,
  Scale, Combine, Split, Place on bed) use the body of whatever face or edge you picked, Push/Pull
  uses the face, Fillet and Chamfer use the edges (a selected face means all its edges), and a
  primitive builds on a selected face. The filter at the top left can switch clicks to Bodies,
  Faces or Edges only.
- **Mouse and trackpad, like Fusion.** Left-drag draws a selection box: left to right (solid blue)
  takes what is entirely inside, right to left (dashed green) anything it touches; inside a tool the
  box adds to the list being picked (edges, faces, bodies). Right-drag orbits and a right-click
  without dragging opens the body menu. Two-finger scroll pans, Shift + two fingers orbits, pinch
  or the mouse wheel zooms at the pointer, middle-drag pans. Only one grid shows at a time: a face
  grid replaces the bed grid while you work on a face.
- **Your own mouse.** On first start (and any time with **⚙** in the top bar) pick how you orbit, pan
  and zoom: OpenFusion, **Fusion 360** (middle-drag pans, Shift + middle orbits), SolidWorks, Onshape,
  Blender, or **My own**: any keys (Ctrl, Shift, Alt/Option, Cmd) with any button for each, e.g.
  Ctrl + Shift + left-drag to orbit. Also: invert zoom, and whether two fingers on a trackpad pan or
  orbit. The **✋** and **⟳** buttons under the view cube make a plain left drag pan or orbit (Esc or
  the button again to go back to selecting).
- **Sketch** (⌃⇧K, first button under CREATE). Click a flat face (or empty space for the bed); the
  view turns to face it. Draw with single keys: **L** line (clicks chain; nearly horizontal or
  vertical lines get that constraint), **R** rectangle, **C** circle, **A** arc (centre, start, end,
  counterclockwise), **⇧E** ellipse (centre, then a corner of the box around it), **O** point, **J** project (click edges of the model: fixed copies that follow it, their ends usable as points), **X** construction (dashed guides that bound no region). Clicking
  near an existing point reuses it. **S** selects (Shift adds); drag a point and the sketch follows,
  keeping its constraints. While drawing, the cursor also snaps to the **middle of a line** (a small
  triangle; the new point stays at the midpoint) and **onto lines, arcs and circles** (a ring; the
  point stays on the curve). Constrain the selection with the panel's buttons or keys (**H**
  horizontal, **V** vertical, **I** coincident / on a curve, **P** parallel, **⇧P** perpendicular,
  **T** tangent, **E** equal, **M** midpoint, **⇧C** concentric, **⇧Y** symmetric, **F** fix). **D**
  dimensions it: a line's length, a circle's diameter, an arc's radius, the distance between two
  points (aligned, horizontal or vertical) or from a point to a line, the angle or gap between two
  lines; type a number or a parameter (`P.width`). Double-click a dimension to change it. Every change
  is solved by the engine itself, so what you see is what builds; closed regions are shaded, the
  panel counts the degrees of freedom left ("Fully constrained" at 0), and constraints that can't
  all be met are refused with the reason. A constraint button with nothing (or not enough)
  selected **waits for you to click** what it needs, like Fusion: Tangent, then the line, then the
  circle; it stays on for the next pair until Esc. ⌘Z undoes inside the sketch; **Finish sketch** writes one
  `sketch(...)` statement; double-click it in the timeline to edit it again. **Leaving a sketch**
  any other way (Esc, another tool, the timeline) keeps it too, as if you had pressed Finish; only
  Cancel throws the changes away, and it asks first. A sketch that can't be written (its constraints
  can't be met) is kept aside: *Reopen* it from the note over the timeline. Push/Pull, Revolve,
  Loft and Sweep take the sketch (its outline with holes) or one region of it; Sweep also takes its
  curves one by one as a path.
  - **Editing tools.** **⇧T Trim**: click the piece of a line, arc or circle to take out; it is cut
    where other curves cross it and the new ends stay on them. **⇧F Fillet**: click a corner where
    two lines meet and type the radius; the corner becomes a tangent arc (a length measured to the
    corner keeps measuring to it). Then, on the selected curves: **⇧O Offset** (type the distance;
    outward, or negative for inside; a chain stays joined and the copy is held at that distance),
    **⇧M Mirror** (click the mirror line, or select it last; every new point is held symmetric),
    **⇧R Pattern** (rows and columns, held at the spacings) and **⇧Q Circular** (click the centre,
    type how many). Each is one undo step.
  - **G Gear**: click the centre, then out to about the size you want; type the module and the
    teeth (Tab between them), Enter places it. A gear's outline is a real involute profile (see
    Gears below); the inspector edits its module and teeth.
  - **Type sizes while you draw.** After the first click, boxes by the cursor show the shape's size
    live (a line's length and angle, a rectangle's width and height, a circle's diameter, an ellipse's
    half-widths, an arc's radius and sweep). Just type a number (or `P.width`): it goes into the first
    box; **Tab** moves to the next, **Enter** places the shape. A typed length, width, height,
    diameter or radius stays as a dimension.
  - **The panel shows what's selected, with its values to edit**: a point's X and Y, a line's length,
    a circle's diameter, an arc's radius, an ellipse's half-widths and angle, a parametric curve's
    formulas, a dimension's value. Tab between them, Enter sets one; 🔒 means a dimension holds it
    (click to remove the dimension). A construction tick box is there too.
  - **Contents**, under it, in tabs: every **Curve**, **Point** and **Constraint** in the sketch.
    Hover a row to light it up, click to select it, × to delete; dimension values can be edited right
    in the list. The **Text** tab is the whole sketch as `points=… curves=… constraints=…`: edit any
    line (add an ellipse or a parametric curve by hand, say) and Apply (⌘Enter).
- **Gear** (⌃⇧G, under CREATE ▾): an involute spur gear on a face or anchor: module, teeth, thickness,
  bore, pressure angle, backlash; a helix angle makes it helical (herringbone turns it back halfway);
  Kind: Ring gear puts the teeth inside a rim. See Gears below for meshing them.
- **Coil** (⌃⇧H): a wire helix (round or square), or a **thread**: pick ISO 60° V, Acme 29°,
  trapezoidal (Tr) 30° or buttress 7°/45°; Size is the thread's pitch (usually the same as Pitch), and
  it stands on the cylinder of the coil's radius, outside (join it to a shaft) or inside (to a nut's
  hole). For ordinary metric screws and nuts, Hole's *tapped* fit and Thread are simpler.
- **Hole** (⌃H) and **Thread** (⌃⇧T, in MODIFY ▾). Click a point on a face for a hole; type a screw size (M3)
  and pick the fit: clearance (close, normal, loose), tap drill, or **tapped** for a real, printable ISO thread.
  Counterbore and countersink sizes come from the screw size too. Thread: click a shaft or a hole's wall.
  (Coil moved to ⌃⇧H.)
- **Text** (⌃⇧X, under CREATE ▾): click a face, type the letters and size; then Push/Pull the text: a
  positive distance embosses, a negative one engraves.
- **Section** (⌃⇧I, under INSPECT): cut the view open to see inside (a shell's walls, a thread's profile, a
  hole's depth). Click a flat face to cut parallel to it, or pick a world plane; drag the slider to move the
  cut, ⇄ (or F) to show the other half. The cut faces are filled in orange. **Keep** leaves it on (the
  *Section ✕* chip at the top turns it off); it only changes the view, nothing is written to the script.
- **Construct** group: Offset plane (also tilted), Plane through edge (at an angle), Midplane (click two
  parallel faces), **Tangent plane** (touching a shaft, hole, cone or ball where it's nearest a point,
  or turned round its axis by an angle: `plane(tangent=shaft.face("side"), angle=30)`) and Axis (an
  edge, or a hole's centre line). They are ghosts you can sketch on, split
  or mirror with, and revolve or pattern about.
- **Push/Pull** (⌃E): Result *Cut* goes into the part whichever way the face or sketch faces, the
  distance being the depth; a sketch on an origin plane cuts every body it reaches (or only the one
  in *Into body*). *Both ways* extrudes half the distance each side.
- **Profiles and forms.** Draw a cross-section on any face (Polyline ⌃⇧L: click points, click the
  first to close; Rectangle ⌃⇧B; Circle ⌃⇧C), then Revolve (⌃V), Loft (⌃L, through profiles or flat
  faces in order) or Sweep (⌃W, along an open profile or a chain of edges). Shell (⌃O) hollows a
  body (pick faces to leave open; walls inside or outside) and Draft (⌃G) tilts faces from a pull
  plane. Profiles are ghosts: snappable, never exported.
- **Toolbar.** Each group shows its most-used tools as big buttons; click the group name
  (CREATE ▾, MODIFY ▾...) for all of them, with their shortcuts.
- **Shortcuts.** Operations are **Control+letter** and the view is **Option+letter/number**
  (on Windows and Linux: Alt+letter and Alt+Shift+letter). Control has almost no system
  conflicts on a Mac, and nothing fires while you type in the script pane. Press **?** for the
  full sheet. The main ones: ⌃B box, ⌃C cylinder, ⌃S sphere, ⌃E (or ⌃Q) Push/Pull, ⌃F fillet,
  ⌃⇧F chamfer, ⌃U combine, ⌃M move, ⌃⇧M move point to point, ⌃J place, ⌃P pattern, ⌃Y mirror,
  ⌃I measure. View: ⌥0 home, ⌥F fit, ⌥1 to ⌥6 front, back, left, right, top, bottom.
- **Every tool dialog shows its shortcut** under the help text (e.g. *Shortcut: ⌃B Control+B*).
- **Selection readout.** Whatever is selected is measured in a small panel at the bottom of the view:
  a straight edge's length, an arc's radius, diameter, length and angle, a face's area (plus its radius,
  cone angle or normal), a body's volume, surface area and size. With two things selected it shows the
  minimum distance between them (edge to edge, edge to face, face to face, body to body), the ΔX/ΔY/ΔZ
  and the angle between them; with more, the total length or area.
- **Nothing runs until OK.** A tool shows the exact line it will write; OK (Enter) runs it. If
  the step fails, nothing is written and the error stays in the dialog so you can fix the value.
  Tick **Live result** in a dialog to see the real result on every change instead.
- **Tab** moves through every field of a tool, including Angle 0 and Role, and wraps around.
  Over the view, Tab cycles snap points.
- **Points anywhere.** When a tool wants a point, click anywhere on a face: the point is kept as an
  offset from the face's feature nearest the cursor (a corner, the centre, a hole...), e.g.
  `plate.face("+Z").corner("+X+Y").offset(x=5, y=-3)`, and the face's grid moves to start at that
  feature, so the grid lines near a corner run exactly through it whatever the face's shape. It
  snaps to the visible grid. Orange dots are snap points (every corner, edge middle, arc centre,
  hole and boss centre, and the centre); within 16 px of one, it wins.
  Pointing into a hole offers the hole's center. Empty space picks a point on the bed. Turn on
  **Anchors** to click any body's anchor triads.
- **Building primitives, Fusion style.** Click the face (or anchor) to build on: the grid turns
  to it. Click the start point anywhere on that plane, then the second point: the opposite corner
  for a box, a point on the rim for the round ones (that point becomes angle 0). A see-through
  ghost follows the cursor, then gets **arrows**: drag them to resize. Drag a height arrow through
  the face for a **negative height**, which builds the shape the other way (into the part, ready
  to cut a hole). The dialog's size fields follow the cursor and the arrows while you drag, and typing
in a field updates the ghost. The arrows only change the dialog's numbers; one statement with the final sizes
  is written on OK.
- **Move** (⌃M) is one dialog with two tabs. **Arrows & turns**: drag the arrows to slide and the
  rings to turn (0.5 mm and 5° steps; Shift for 0.1 mm and 1°), or type values. The body moves on
  screen as you go. **Pivot**: click Set, then any point; turns happen about it (default: the
  body's origin). **Point to point** (⌃⇧M opens Move on this tab): click a point on the moving
  body, then where it should go. Switching tab keeps the bodies, the copy tick and X/Y/Z; editing a
  step, switching tab rewrites that step the other way. **Several bodies**: Shift-select them before
  opening Move, or click bodies while it's open (click one again to take it out); they move
  together, about the first one's origin and along its axes. **Keep the original (move a copy)**
  leaves the originals where they are and moves copies (`copy1 = move(body=[plate, post], dx=60,
  copy=True)` makes `copy1` and `copy1_1`; `copy1[1]` in a script), on either tab.
- **View.** The **ViewCube** (top right) turns with the camera: click any of its faces, edges or
  corners to look from there, drag it to orbit, or use the home and fit buttons under it. The world
  origin and the X (red), Y (green) and Z (blue) axes are always drawn. The **grid follows the
  zoom**: zoom in and it gets finer (down to 0.1 mm), zoom out and it gets coarser.
- **Fillets** can be added in any order: if the kernel cannot add one on top of earlier fillets,
  OpenFusion rebuilds them together as one rounding with proper corner blends. Two roundings that
  meet exactly (a 1 mm wall with r=0.5 on both edges) work too. In the Fillet tool, click one edge
  and then **All** to round every edge of the body.
- **Feeding fields from lists.** With a tool open, clicking a body in the Bodies list fills a body
  field, and clicking a pattern in the timeline adds the whole pattern as tools.
- **Patterns** show their copies see-through, with numbered arrows for each direction (or the axis and turning
  sense), before you press OK. Click an edge of any body for a direction (a hole, round face or circular edge
  for a circular pattern's axis); ⇄ next to a spacing or angle flips it. Errors show in the dialog right away.
- **Origin planes.** Turn on **Origin** (top left) for the XY, XZ and YZ planes through the origin, like
  Fusion's. Click one to sketch on it, or use it wherever a tool wants a plane or a point (Mirror, Split,
  a primitive's base). While a tool asks for a point or a plane they show by themselves.
- **Timeline** (bottom): click a step to pick it (Delete removes it); double-click to edit it. The
  **marker** after the last step can be dragged back to roll the model back to any step (new steps
  go in there) and forward again; right-click a step for Go to the end too. Right-click a step to rename (every use in the
  script follows), roll back to it, show it in the script, view its attributes, or delete it.
  **Editing a step** (double-click it) shows the model as it was at that step, with the later steps
  greyed, like Fusion; OK rebuilds everything after it. **Deleting a step** other steps use offers:
  *take it out of* the steps that only list it (a cut's tools: `tools=[a, b]` becomes `tools=[b]`;
  steps that can't do without it, like a move of it, go too), **Remove instead** (keeps everything
  built from it), or delete it with everything that depends on it. Undo and redo put the marker back
  where it was with each change.
- **Opacity.** Right-click a body (in the list or the view) and drag the Opacity slider to see
  through it, handy for checking a shell's inner walls. It is remembered per part on this computer
  and never changes the script.
- **Bodies** (left): the selected body is highlighted (and the body of a selected face or edge, more
  lightly); right-click for View attributes, Make reference (ghost), Remove from here on, Delete.
  Removed bodies are grouped at the bottom.
- **View attributes** (right-click a body or sketch, in the list, the view or the timeline): every
  point (its anchors, then the centres, corners, hole centres and midpoints its faces offer), edge
  (with its length) and face (kind and area) it defines, by name, in three tabs with a filter. Hover a
  row and it lights up in the view; click to select it and copy its reference (`plate.face("+Z")`,
  `s.edge("l1")`), ready to paste into a field or the script.
- **File menu** (**File ▾** under OpenFusion): New part…, Open… (⌘O), Save a copy as… (⌘⇧S),
  Documents…, recent parts, the examples, Export… and Close tab. In the browser, Open, New and Save a
  copy as show OpenFusion's own **file browser**: places on the left (home, Documents, the OpenFusion
  parts folder, the folders of the open tabs) and recent parts, the folder's sub-folders and `.ofs`
  parts on the right (click a folder to go in, ↑ or Backspace to go up, or type a path and press
  Enter). Open takes several parts at once (Ctrl/⌘-click); New and Save a copy as take a name in the
  folder you're in, and ask before replacing a part. The browser only ever lists folders and `.ofs`
  files, by name: the server reads no other file, a link named `x.ofs` that points at some other file
  is left out and refused, and the listing answers only the app's own page on this computer (the same
  checks as every other request: addressed to 127.0.0.1, sent by a page served from this computer,
  carrying the token of this launch; see `openfusion/localserver.py`). The desktop app uses the system's
  Open and Save dialogs instead, and this browser where the window system has none.
- **Tabs.** Every part you open or create gets its own tab above the view, with its own model, undo
  history, timeline marker and script, and saves to its own file. Click a tab (or Alt+PgDn / Alt+PgUp)
  to switch: the view, timeline, parameters and script pane swap over, and each tab keeps where its
  camera was. **+** at the end makes or opens a part; × (or a middle click) closes a tab, and closing
  the last one shows the start screen. Parts are saved on every change, so there is no Save; ⌘S says so
  (or saves the script pane). A tab shows **●** when it has changes that are not in its file: edits in
  the script pane you haven't saved, or a change the disk refused (the red banner explains); closing
  such a tab asks first, and so does leaving the page. Tabs live in the running `openfusion gui`, so a
  reload keeps them; a request answered after you switched tabs still goes to the part it was for.
  While a tool is open, finish or cancel it before switching.
- **Documents** (File › Documents, or ⌘⇧O): rename the part in this tab, save a copy under another name
  next to it (and carry on in it, or stay), make a new part, and open any part next to it, in
  Documents/OpenFusion, from the recent list or the examples (each opens in its own tab). Saving a copy
  and carrying on moves the tab to the copy, undo history and all; the original stays as it was.
- **Scale** is uniform by default; click **🔗 Uniform** beside the factors to give X, Y and Z each their
  own value (`scale(body, (1, 2, 0.5))`).
- **A name used twice.** If a script assigns the same variable to two steps (`extrude1 = ...` twice),
  only the second keeps the name; a banner says so and **Name it …** gives the first its own name,
  fixing every reference to it.
- **Parameters** (ƒx Parameters in the top bar, ⌃⇧V, or Edit… beside the list on the left): a table of
  every parameter with its expression, current value, comment and the steps that use it. Edit any cell and
  press Enter; rename one and every `P.old` in the script follows; click a step under *Used by* to edit it;
  delete is offered only for unused ones. Everything is written into the script's `params({...})` block,
  one undoable edit at a time. A bare number means millimetres. Typing a parameter's name in any tool field
  (`plate_w`) writes `P.plate_w`.
- **Script** (`Cmd+E`): the file itself. Save with `Cmd+S`. Edits you make in any other editor are
  picked up too. If the script has a syntax error, the app keeps showing the last version that
  worked until you fix it.
- **Undo / Redo** (`Cmd+Z`, `Shift+Cmd+Z`) step through every change to the file, including saves
  from other editors.
- **Measure** (⌃I): click two points; the distance can become a parameter.
- **Export…** (⌃⇧E) opens a panel listing every body with its size, volume and triangle count. Tick bodies there or
  click them in the view; pick 3MF, STL or STEP, one file or one per body (zipped), and Draft / Standard / Fine
  mesh quality. Solid bodies are ticked by default; reference bodies only export if you tick them; a body left out
  of date by a failed step can't be exported until that step is fixed. A single STL merges the bodies into one
  mesh (the panel warns); 3MF keeps them as separate objects.
- **Right-click a body** (in the list or the view) for Export as STL / 3MF / STEP, or Export… for the panel.
  With several bodies selected, these export all of them.

The app only ever edits the characters it has to. Comments, blank lines and formatting in the
rest of your script survive byte for byte. If a script uses loops or functions at the top level,
the app opens it in **code-only mode**: it builds and displays normally and new steps can still
be added, but existing steps are edited in the script.

### Without the app

```bash
openfusion watch part.ofs                              # read-only live viewer, rebuilds on save
openfusion build part.ofs -o part.3mf -o part.step     # report + exports
openfusion build part.ofs --set wall=2.4 --set "len=3*cm" --quiet
openfusion build part.ofs -o part.stl --body lid --body base --each   # part-lid.stl, part-base.stl
openfusion view  part.ofs -o part.html                 # single offline HTML file
```

`build` exits with status 1 and exports nothing if any feature fails, unless you name the bodies with `--body`
(then only those must be up to date). `--each` writes one file per body.

**Checking a script without the app** (for writing parts by hand or with a language model):

```bash
openfusion inspect part.ofs                       # every body: size, volume, sound or not (and each
                                                  #   loose piece), anchors, every face and edge by name
openfusion inspect part.ofs --body lid --points   # + every named point on each flat face, as the
                                                  #   exact reference text to paste
openfusion inspect part.ofs --at 'lid.anchor("-Z").flipped()'   # where a reference lands (origin, x, y, z)
openfusion render  part.ofs -o view.png           # a PNG: iso, front, top and right views
openfusion render  part.ofs -o v.png --view iso_below --face lid:+Z --edge lid:+X+Z --at 'REF'
```

`render` needs no browser or GPU (a small software renderer): flat shading, the model's edges,
an axis triad, and the face, edge or point you name painted orange or red, so you can see that a
name means what you think. `inspect --json` gives the same as data.

**Writing parts with a language model.** `skills/openfusion-modeling/` is a skill for Claude
(or any LLM agent with a shell or the MCP server): about 50K tokens of guidance in focused pages,
from the scripting philosophy and every primitive and operation, through lofting cross-sections,
placement and modular assembly of big models, to design for printing, model-making craft,
subject guides (ships, aircraft, vehicles, buildings...), replicating from reference images, and
a cookbook of techniques. Every complete script in it builds and every call in every snippet is
checked against the engine (`tests/test_skill.py`).
`examples/project_box.ofs` was built that way. `skills/openfusion-modeling/references/api.md`
lists every call with all its parameters; it is generated from the engine's operations table
(`python tools/api_reference.py`), so it is never out of date.

**Over MCP.** `openfusion mcp` serves build, inspect, render and the skill's guide to any MCP
client (stdio, or `--http PORT`). Tool calls run in a separate worker process that stays
loaded between calls, so a repeat build of an unchanged script answers at once and an edit near
the end rebuilds only the end; a runaway script is stopped after `--timeout` seconds and a
crash only costs a fresh worker. `--cold` runs each call in a new process instead.

**Measuring a model.** `evals/` is a set of tasks with exact numbers, each graded by building
the script a model writes and checking the part (`python evals/run.py solve --agent "CMD"`).
See `evals/README.md`.

## A script

```python
from openfusion import *

params({
    "plate_l": 80 * mm,   # plate length
    "plate_w": 40 * mm,
    "plate_t": 6 * mm,    # thickness
    "post_r":  8 * mm,
    "post_h":  30 * mm,
})

plate = box(length=P.plate_l, width=P.plate_w, height=P.plate_t, origin="center_xy")
post  = cylinder(r=P.post_r, h=P.post_h)
place(post.anchor("-Z"), onto=plate.anchor("+Z"))      # stand the post on the top face
join(plate, tools=[post])                               # plate absorbs the post
fillet(plate, edges=[edge_between(post.face("side"), plate.face("+Z"))], r=2)
```

`params({...})` is the parameter table the app reads and edits: one entry per line, with an
optional `# comment` that the app shows and edits too. (The keyword form `params(plate_l=80 * mm, ...)`
also works; the app rewrites it as a dict the first time it renames or comments a parameter.)
`openfusion build part.ofs --set plate_l=100` overrides any entry for one build.

Variable names become feature names in the timeline. In the app, a step that makes a new body is
named `body1`, `body2`... (a box rarely stays a box for long); other steps are named after their
operation (`fillet1`, `pattern1`, `profile1`). Rename any of them from the timeline. Running a script records features;
the engine then evaluates them in order and caches each one, so a change near the end of
the timeline only recomputes the end. More in `examples/`:

| File | Shows |
| --- | --- |
| `plate_post.ofs` | Placement by anchor, hole pattern as tools, fillets on generated edges |
| `enclosure.ofs` | A printable project box and lid; bosses placed from a consumed body's anchors |
| `showcase.ofs` | Every primitive, mirror naming, a reference body |
| `project_box.ofs` | A 36-step enclosure written by script (insert bosses, USB-C opening, notched lid lip, countersunk screws, vents, engraved label) |

## Naming rules

Every primitive is built in its own right-handed frame. Local Z is the build direction;
angle 0 is local +X; angles grow counterclockwise about +Z.

- **Faces** aligned with the axes are named by outward normal: `+X -X +Y -Y +Z -Z`.
- **Edges** are named by the two faces they join, X before Y before Z: `+X+Z`, `-X+Y`.
  Cylinder rims are `rim+Z`, `rim-Z`. Any edge can be named `faceA|faceB` (split at the `|`
  outside brackets, since face names can contain one). Where two faces meet along more than one
  edge, each is `faceA|faceB~1`, `~2`... in order along X, then Y, then Z; the name without `~k`
  means all of them.
- **Vertices** of a box: three signs, `+-+`.
- **Pieces are named by what split them.** When a step splits a face, each piece is named, in
  brackets, after the tool faces that border it: a slot `a` across the top leaves `+Z[a.-X]` and
  `+Z[a.+X]`; a second slot `b` makes the middle piece `+Z[a.+X,b.-X]`; cutting a piece again adds
  a bracket (`+Z[a.-X][hole.side]`). So a piece's name can be written down from the script, and it
  stays with its piece when sizes change the order of the pieces. When the tool's faces don't
  tell the pieces apart, they are named by the body's own faces each one meets and the others
  don't (`side[-Z]`), and only failing that by position (`#0`, `#1`... along X, then Y, then Z).
  `+Z` still means every piece, `+Z[a.+X]` every piece next to a's +X wall, and the full label
  exactly one face. Every piece also keeps its number by position, so `+Z#1` in an older script
  still finds the piece it always meant; `+Z#0` also finds the face when it isn't split. Faces made
  by a step are named after it (`lug.side(top)`, `h1.wall`, `f1(+X+Z)`), so adding or changing an
  earlier step doesn't rename them; a hole with several positions numbers each hole's faces by its
  place in the list.
- **Profiles name their edges** (a `rect`'s sides `-Y`, `+X`, `+Y`, `-X` in its own plane; a
  `points` profile's edge i, from point i to i+1, `e<i>`; a circle `rim`), so what is built from
  them is named too: an extrude's sides `side(+X)`, a loft's `side(+X)` or, through several
  sections, `side(+X)#k` for the span from section k to k+1. A ruled loft between straight-sided
  sections has true flat sides (corners, sketches and holes work on them).
- **Anchor frames on faces**: Z points out of the face. On top and bottom faces X = +X;
  on side faces X points right as seen from outside and Y points up.

| Primitive | Faces | Anchors (besides `origin`) |
| --- | --- | --- |
| `box(length, width, height, origin="corner"/"center"/"center_xy")` | `+X` ... `-Z` | `center`, each face, each edge (`+X+Z`), each vertex (`+-+`) |
| `cylinder(r, h)`, `cone(r1, r2, h)` (negative h builds the other way) | `+Z`, `-Z`, `side` | `axis`, `center`, `+Z`, `-Z`, `side(angle=, z=)`, `rim+Z(angle=)`, `rim-Z(angle=)` |
| `sphere(r)` | `surface` | `center`, `+Z`, `-Z`, `surface(lon=, lat=)` |
| `torus(R, r)` | `surface` | `center`, `tube(theta=)`, `surface(theta=, phi=)` |
| `polygon(n, h, r=)` or `(n, h, a=)` | `+Z`, `-Z`, `s0`...`s{n-1}` | `v0`... (bottom ring), `v0+Z`... (top), each side `s{i}` |
| `coil(R, turns, pitch, size, section="circle"/"square", hand="right")` | `start`, `end`, `surface` (or `outer inner top bottom`) | `axis`, `start`, `end`, `path(t=)` |

`r=` on a polygon is the circumradius and puts `v0` at angle 0; `a=` is the apothem and puts
the middle of side `s0` at angle 0. All primitives take `at=` (an anchor to build on),
`spin=` (rotate angle 0) and `role="reference"`. A negative height (`height` for a box, `h` for
cylinder, cone and polygon, `pitch` for a coil) turns the primitive's frame over, so it grows the
other way; a corner-based box keeps its footprint.

**After operations**, faces keep their names. Faces that came from a tool body keep the
tool's name (`plate.face("post.side")`); fillet and chamfer faces are named after the edge
(`fillet1(+X+Z)`), including the faces along the smooth chain a fillet follows (each after its
own edge), and the patches where several rounded edges meet are `fillet1(corner)`; a face split
into pieces becomes `+Z#0`, `+Z#1`, ordered along X, then Y. `plate.face("+Z")` still returns
every piece. Every face and edge of a body has a name of its own: a copy or mirror joined back
onto its source gets pieces (`body23.chamfer1#0`, `#1`), not two faces with one name.

**Points on a face** are named after the faces that make them, so a name stays with its point
whatever later steps add to the face:

| point | name | example |
|---|---|---|
| `face.corner(name)` | the faces either side of the corner, counterclockwise | `plate.face("+Z").corner("+X+Y")`, `corner("+X\|fillet1(+X+Y)")` |
| `face.mid(name)` | the face across the edge | `plate.face("+Z").mid("+Y")` |
| `face.arc(name)` | the face the round edge bounds | `plate.face("+Z").arc("fillet1(+X+Y)")`, `arc("cutter.side")` |
| `face.hole(name)`, `face.boss(name)` | the hole's wall, the boss's side | `plate.face("+Z").hole("body1.side")` |
| `face.inner(name)` | corners of openings that aren't round (a square hole, a slot) | `inner("slot.-X\|slot.+Y")` |

Holes and bosses exist on any face; the rest on every flat face, however odd its shape (notches
and cut-outs included). Two points that would share a name (one face meeting another twice) get
`~2`, `~3`... in order along the face. Clicking a point in the app writes its name; the
**Attributes** panel lists every point of a body by name.

If an earlier step changes the face so that a named point no longer exists (a fillet on the
corner you picked), the step using it **fails and says which names the face has now**: it is
never quietly moved to another point.

Numbers still work (`corner(0)`, `arc(1)`: the point's place counterclockwise from angle 0),
but they are a trap: a fillet or cut added earlier in the timeline renumbers the face, and
`arc(0)` becomes a different arc. When a file picks points by number the app says so and offers
**Name them**, which rewrites each one to its name (one undo step; the part doesn't move).

**Design anchors vs topology anchors.** `plate.anchor("+Z")` is computed from the box's
parameters, so cuts and fillets never move it. `plate.face("+Z").anchor()` follows the real
face. Use design anchors for placement.

**Fallbacks.** If a face point or face anchor no longer exists after a parameter change, the
reference falls back to the design anchor of the same name, then the body origin. The feature
turns yellow and the report says exactly what fell back. Add `.strict()` to a reference to make
that an error instead.

**Booleans are checked.** The geometry kernel sometimes gets a cut or join wrong without saying
so, usually where a tool's curved face lies exactly on one of the part's (a pin whose shaft is
the hole's own cylinder): the cut removes nothing. Whenever a tool and the part share a
cylinder, cone or sphere, the result is checked against sample points (inside the cutter and
the part must be gone; inside a joined tool must be there). If it's wrong, the boolean is redone
with a looser touching tolerance (up to 0.03 mm); if it's still wrong, the step turns yellow and
says so instead of passing it off as done.

**Every step is checked for a sound solid.** After a join or cut, neighbouring faces on the
same surface are merged (as Fusion does), and a merge is kept only if the solid is still sound.
If a step still leaves a broken solid, it turns yellow and says so: a broken solid looks fine
until the next boolean on it produces floating faces. The usual cause is faces that exactly
coincide (a cutter exactly the size of a hole, or flush with a face); make it a little bigger
or move it slightly. To push a face in or out by a small amount (print clearance), extrude the
face itself: `extrude(face=part.face("+Z"), distance=-0.2)` pushes it 0.2 mm into the part.

**Mirror** makes a physically mirrored copy named as if it had been built from scratch:
`+X`/`-X` and `+Z`/`-Z` match the original's reflected faces, the mirror's `+Y` is the
reflection of the original's `-Y`, and angles still run counterclockwise in its own frame.

## Operations

| Call | What it does |
| --- | --- |
| `place(src_anchor, onto=anchor, mode="mate"/"flush"/"axis", gap=, angle=, offset=(x, y))` | Moves the source's body so the anchors meet. `mate`: faces touch. `flush`: same direction. |
| `place_on_bed(body, face="-Z")` | Print orientation: that face down at the origin |
| `move(body, dx=, dy=, dz=, rx=, ry=, rz=, pivot=anchor)` | Turns (degrees, about X then Y then Z through the pivot), then slides, along the body's own axes or `frame="world"` |
| `move(body, point=anchor, to=anchor or (x, y, z))` | Point to point: slides the body so `point` lands on `to` |
| `rotate(body, angle, about=anchor)` | About the anchor's Z. Or `axis="X"/"Y"/"Z"`, `frame="world"` |
| `copy(body)` | Independent copy with the same names |
| `pattern_rect(body, x=(n, spacing), y=..., z=..., along=, y_along=, z_along=, frame="local")` | Copies along the body's axes (default), the world's (`frame="world"`), an anchor's (`along=anchor`), or edges of another body: `along=block.edge("-Y+Z")` runs direction 1 along that edge and direction 2 at right angles on the face it borders (right-hand rule); `y_along=edge` sets direction 2 from a second edge. An edge points the positive way of its body's axis it follows; negative spacing flips any direction. Returns a group: `g[0]` is the seed |
| `pattern_circ(body, count, axis=..., angle=360)` | Copies about an axis: an anchor's Z, a straight edge, or a circular edge / round face (its axis). Right-hand rule; a negative angle turns the other way |
| `mirror(body, plane="YZ")` | Mirrored copy across a world plane or an anchor's XY plane |
| `scale(body, factor or (sx, sy, sz), about=anchor)` | Non-uniform scale turns faces into B-splines |
| `join / cut / intersect(target, tools=[...], keep_tools=False)` | Target keeps its identity. Tools are removed (their design anchors stay usable); `keep_tools=True` keeps them, `"reference"` turns them into ghosts |
| `fillet(body, edges=[...], r=)`, `chamfer(body, edges=[...], d=, d2=None)` | Edges as names (`"+X+Z"`) or refs (`body.edge(...)`, `edge_between(a, b)`, `body.edges("+Z", kind="outer")`, `body.edges()` for all). Smooth chains are rounded together; fillets work in any order; an edge an earlier chain already rounded is skipped with a note; a radius too big for the part is an error |
| `extrude(body.face(name), distance, op="join"/"cut"/"new")` | Push or pull a flat face along its normal |
| `split(body, plane="XY")` | Cuts with a world plane or an anchor's XY plane. The body keeps the part behind the plane; the part in front becomes a new body |
| `sketch(at=, points={...}, curves={...}, constraints=[...])` | A constrained sketch on the anchor's (or flat face's) XY plane; see **Sketches** below |
| `profile(points=[(x, y), ...] / rect=(l, w) / r=, at=, closed=True)` | A flat cross-section on the anchor's XY plane: a reference body for revolve, loft and sweep. `closed=False` makes an open path; its `start` / `end` anchors point along the path |
| `revolve(profile, axis="Y", angle=360, op="new", target=None)` | Spin a profile (or a flat face) about its own X/Y axis, an edge, a round face or an anchor's Z. Right-hand rule; negative angle turns the other way |
| `loft(sections=[...], ruled=False, op="new")` | Solid through profiles or flat faces in order (e.g. the top of one body and a circle above it). Smooth sections (circles, slots, rounded rectangles) give one smooth side face, like Fusion, a light cubic surface (a few hundred control points) that later steps handle quickly; corners in a section stay as seams in the side |
| `sweep(profile, path, op="new", twist="follow")` | Move a cross-section along an open profile or edges that join end to end; sharp corners are mitred. Draw the section across the path's start |
| `shell(body, thickness, faces=None, direction="inside")` | Hollow a body; `faces` (flat or curved) are left open. Inner walls are named `<feature>.inner(<face>)`. Works the same at any wall thickness and on any computer: bodies of flat and simple round faces use OpenCASCADE's offset (sharp inner corners, instant); a body with smooth lofts is cut at the flat planes where each loft meets the rest, each loft's inner wall is built as a loft through exact offset curves, the other pieces use the offset, and the pieces' insides are joined across each junction by a tube along it; anything else is hollowed by sweeping a ball over the skin (inside corners come out rounded at the wall thickness). A lofted part takes 5 to 25 s; the dialog counts the seconds. Openings that would cut the walls apart are refused at once with a message; if the kernel itself fails, the message says so instead of blaming the part |
| `draft(body, faces=[...], angle, plane)` | Tilt faces from a pull plane (a flat face or anchor); positive narrows the part going along the plane's normal |
| revolve / loft / sweep `op=` | `"new"` body named after the step, `"join"` or `"cut"` into `target` (default: the body the profile face belongs to) |
| `hole(at, d=, depth=None, size="M3", fit="clearance", head=None, tip=0, allowance=0, body=None)` | Drills down the position's -Z (into the face it is on): one position or a list, anchors, face points or sketch points (the hole goes into the body the sketch is on). `depth=None` goes through. `size` with `fit`: `"clearance"` / `"close"` / `"loose"` (ISO 273), `"tap_drill"`, or `"tapped"` for a modelled ISO thread (`thread_length=`, `hand=`). `head="counterbore"` / `"countersink"` sized for socket cap / countersunk screws (ISO 4762 / 10642) or by `head_d`, `head_depth`, `cs_angle`. `tip=118` gives a drill point. `allowance` widens everything for printing. Faces: `<hole>.wall`, `.bottom` / `.tip`, `.cb_wall`, `.cb_floor`, `.countersink`, `.thread` (pieces `#0`, `#1`... for several positions) |
| `thread(face, size=None, length=None, offset=0, allowance=0, hand="right")` | A modelled ISO metric thread on a shaft's side (external) or a hole's wall (internal), from the free end. Without `size`, the coarse size that fits (a shaft's diameter, a hole's tap drill). Both use the ISO basic profile; `allowance` (0.2 to 0.4 mm for FDM) opens an internal thread and slims an external one so printed parts screw together. Shell a part before threading it: a shell can't follow a thread's turns, and says so |
| `text("label", size=5, at=, bold=False, halign="center", valign="center", font="sans", spacing=1, spin=)` | Lettering as flat faces on the anchor's (or face's) plane: `size` is the height of capital letters; `\n` starts a new line. Then `extrude(t, 0.6)` embosses it into the body under it and `extrude(t, -0.6)` engraves it. The built-in font is Liberation Sans (bundled, SIL Open Font License) so text builds the same everywhere; `font=` also takes a `.ttf`/`.otf` path or an installed font's name. Anchors `center`, `baseline` |
| `plane(at, offset=, angle=, about="X"/"Y"/edge)`, `plane(mid=(a, b))`, `plane(points=(p1, p2, p3))` | A construction plane (a ghost): offset from a face or anchor, tilted about its X/Y or turned about a straight edge, halfway between two parallel faces, or through three points. Its `origin` anchor is the plane, so it goes anywhere an anchor does: `sketch(at=p)`, `split(b, plane=p)`, `mirror(b, plane=p)`, `cylinder(at=p)` |
| `axis(edge or round face or anchor)`, `axis(points=(p1, p2))` | A construction axis (a ghost) whose `origin` anchor's Z runs along it: `revolve(s, axis=a)`, `pattern_circ(b, 6, axis=a)`, `rotate(b, 30, about=a)`. Anchors `start`, `end` |
| `set_anchor(body, "name", at=ref)` | Define or redefine a named anchor from that step on |
| `set_role(body, "solid"/"reference"/"removed")`, `remove(body)` | Reference bodies are snappable ghosts, never in booleans or exports unless named as tools |

Any anchor reference accepts `.offset(x, y, z)` (in its own frame), `.spin(angle)`, `.flipped()`
and `.level()` (keep Z, turn X as nearly as possible toward world +X, or `.level("Y")`... : a
predictable way round on slanted faces), applied in the order written: `a.flipped().offset(z=1)` moves 1 along the flipped
Z, `a.offset(z=1).flipped()` moves 1 out of the face and then turns round. Face anchors point out of the face, so use `.flipped()` to grow a cutter into
it. `world.bed`, `world.anchor("XY"/"XZ"/"YZ")` and `world.point(x, y, z)` reference the world.

### Checks

Steps that change nothing and fail the build when the part isn't what the script says it must
be; a passing check reports what it measured. `warn=True` makes a failure a warning.

| Call | Fails when |
| --- | --- |
| `expect(body, solids=1, size=(x, y, z), fits_in=(x, y, z), volume=, area=, tol=0.05)` | the body isn't that many solids, that size (within tol; None skips an axis), small enough, or that volume or area (a number ±1% or a range) |
| `clearance(a, b, min=0.0, max=None)` | the gap between bodies (or groups) is out of range, or they overlap; `min=None, max=0` means they must touch or overlap |
| `no_interference([a, b, ...])` | two of them share material |
| `min_wall(body, thickness, allow=0.5)` | a wall is thinner, measured straight through from points over the surface; names the thinnest spot and the faces |
| `max_overhang(body, angle=45, max_area=1.0)` | surfaces lean out more than `angle` from vertical, as the body sits |

### Picking faces and edges by rule

`body.faces(type=, facing=, named=)` and `body.edges(type=, along=, convex=, named=)` pick
geometry by what it is, narrowed with `.max("Z")`, `.min("Z")`, `.largest()`, `.smallest()`,
`.longest()`, `.shortest()`, `.nearest(anchor)`, `.one()`, and combined with `|` and `-`:
`fillet(case, edges=case.edges(along="Z"), r=2)`, `hole(plate.faces(facing="+Z").max("Z").anchor(), d=4)`.
They are references like `plate.face("+Z")`: resolved when the step runs, so they follow
parameter changes, and one that finds nothing is an error listing what the body has.
Directions are the body's own unless `frame="world"`.

### Shape library

`shapes.<name>(main size, ...)` makes a ready-made shape from one size, working out the rest
unless given: `star(d)`, `slot(length)`, `rounded_rect(length)`, `keyhole(d)`, `cross(size)`,
`angle(leg)`, `channel(width)`, `i_beam(height)`, `tube(d)`, `capsule(d)`, `dome(d)`,
`bottle(h)`, `pyramid(base)`, `wedge(length)`. Each sits centred on `at=`, grows up its Z (a
negative `h` grows into a face), names its faces and anchors after its parts (`tip0_a`,
`neck`, `slope`), and records the sizes it used (`inspect` shows them). A shape is one short
function in `openfusion/shapelib.py`.

## Components

Big models are built from components: functions that build one part around the origin, called
with `component()`, which names the steps inside after the call and places the result.

```python
def engine(r=5, length=14):
    collar = cylinder(r=1.15 * r, h=3)
    bell = cone(r1=0.75 * r, r2=r, h=length, at=collar.anchor("+Z").offset(z=-0.2))
    join(collar, tools=[bell])
    return collar

stern = hull.face("start").anchor().level("Y")
main = component(engine, r=6.5, at=stern.offset(z=-0.5))
port = component(engine, r=4, at=stern.offset(x=-11, y=-3, z=-0.5))
join(hull, tools=[main.collar, port.collar])
```

- Steps inside are named `<component>/<variable>` (`main/collar`, `main/bell`, `main/join1`;
  `main/at` is the placement). The component's name is its variable, or `name="..."`, or the
  function's name and a number (`engine1`) in call order. Components can call components
  (`ship/port/collar`).
- `main.collar`, `main["bell"]`, `main.parts`: the part's bodies by their names in the function.
- `at=` puts the component's origin on an anchor; `spin=` turns it about that anchor's Z. Everything
  it made moves together, consumed tools included (their design anchors stay usable).
- A component may only create and change its own bodies; joining it to the rest happens after.

A step that changes a body but also makes one of its own (an extrude of a profile, a split's
front part) gives its variable the body it made: `blade = extrude(profile(...), 2)` is the solid.

## Sketches

```python
s = sketch(at=plate.face("+Z"),
    points={"a": (0, 0), "b": (40, 0), "c": (40, 20), "d": (0, 20), "o": (20, 10)},
    curves={"bottom": ("line", "a", "b"), "right": ("line", "b", "c"),
            "top": ("line", "c", "d"), "left": ("line", "d", "a"),
            "hole": ("circle", "o", 4),
            "guide": ("line", "a", "c", "construction")},
    constraints=[("horizontal", "bottom"), ("horizontal", "top"), ("vertical", "left"),
                 ("vertical", "right"), ("length", "bottom", P.l), ("midpoint", "o", "guide"),
                 ("diameter", "hole", 8)])
lug = extrude(s, 5)                    # the outline with its hole; or s.face("hole") etc.
```

- **Points** are `(x, y)` on the plane (a starting guess the solver moves) or an anchor (fixed there).
- **Curves**: `("line", p, q)`, `("circle", centre, r)`, `("arc", centre, start, end)` (counterclockwise),
  `("ellipse", centre, rx, ry[, angle])` (half-widths along the plane's X and Y, turned by angle),
  `("parametric", "x(t)", "y(t)", t0, t1)` (any curve from formulas in `t`: `sin`, `cos`, `tan`,
  `sqrt`, `exp`, `log`, `pi`, `abs`, `atan2`, `**`; closed if it ends where it starts; parameters go
  in with an f-string, `f"{P.a} * cos(t)"`),
  `("spline", p1, p2, ..., ["closed"])`, `("project", body.edge(...))` (a fixed copy of an edge, its
  ends usable as `name.start` / `name.end`), `("gear", centre, module, teeth)`, `("ring_gear", ...)`
  and `("rack", p, q, module)` (see Gears). Add `"construction"` at the end for a guide. Any curve's
  ends and centre are points too: `"bottom.start"`, `"hole.center"`.
- **Constraints**: `coincident`, `on` (point on curve), `midpoint`, `horizontal`, `vertical`
  (a line or two points), `parallel`, `perpendicular`, `collinear`, `tangent`, `equal`, `concentric`,
  `symmetric` (two points about a line), `fix`. **Dimensions**: `length`, `distance` (point-point,
  point-line, line-line), `hdistance`, `vdistance`, `radius`, `diameter`, `angle`, `x`, `y`; values
  may be expressions (`P.width / 2`).
- The solver (Gauss-Newton, least change from the drawn positions) reports the degrees of freedom
  left; constraints that contradict each other are an error naming them.
- **Regions**: the curves split the plane into regions. The sketch's `profile` face is every region
  inside an odd number of loops (an outline with its holes). Each region is also named by the curves
  around it, sorted and joined with `+` (`s.face("hole")`, `s.face("bottom+hole+left+right+top")`);
  regions with the same curves get `#1`, `#2`... largest first.
- **Curves are edges.** `s.edge("bottom")` is that curve; a list of open curves is a path for
  `sweep(profile, path=[s.edge("a1"), s.edge("l2")])` (or the whole sketch, if it is one open chain). Extruding a sketch drawn on a body's face
  joins into (or with `op="cut"` cuts) that body, and the side faces are named `side(<curve>)`.

## Gears

```python
a = gear(module=2, teeth=20, thickness=8, bore=5)
b = gear(module=2, teeth=11, thickness=8, at=world.point(31, 0, 0))          # 2 * (20 + 11) / 2 = 31 apart
h = gear(module=1.5, teeth=24, thickness=10, helix=20)                       # helical; mesh with helix=-20
ring = gear(module=2, teeth=40, thickness=6, internal=True, rim=100)         # teeth inside
s = sketch(points={"o": (0, 0), "p": (-20, -30), "q": (20, -30)},
           curves={"g": ("gear", "o", 2, 20), "r": ("rack", "p", "q", 2),     # in a sketch, to extrude
                   "rg": ("ring_gear", "o", 2, 40, {"backlash": 0.1})})
```

- Involute teeth, 20° pressure angle unless you say otherwise (14.5 and 25 are the other common
  ones), addendum one module, dedendum 1.25 modules. **Two gears mesh** with the same module and
  pressure angle, their centres `module * (teeth1 + teeth2) / 2` apart (`module * (ring - gear) / 2`
  inside a ring gear). Tooth 0 points along X: a gear placed on another's X axis meshes as it is
  when its teeth are odd; with even teeth turn it by `180 / teeth` degrees (`spin=` for gear(),
  `"angle"` in a sketch). Inside a ring gear (whose tooth space 0 is on X), no turn is needed.
- **backlash** (mm at the pitch circle) thins the teeth (widens a ring gear's spaces) for play; 0.1
  to 0.2 mm on each gear suits most printers.
- Faces: `+Z`, `-Z`, `teeth#k` (round from X), `bore`, `rim`. Anchors: `+Z`, `-Z`, `center`, and
  `pitch` (on the pitch circle at tooth 0).
- In a sketch: `("gear", centre, module, teeth)`, `("ring_gear", ...)`, and `("rack", p, q, module)`
  (teeth on the left of p → q, one every π·module); options go in a dict last.

## Importing parts

```python
bracket = import_file("bracket.step")                       # next to the script, or a full path
knob = import_file("knob.stl", at=plate.anchor("+Z"), scale=1)
```

- **STEP** (`.step`, `.stp`) comes in exact: planes, cylinders, fillets, all as they were drawn.
- **STL and 3MF** meshes become solids: the triangles are joined into a closed surface and every
  group of coplanar triangles is merged back into one flat face, so a printed part's sides, top and
  pockets are single faces you can fillet, shell, sketch on and push/pull. Curved areas stay as
  facets. Tiny gaps between triangles are sewn shut (meshes up to 30,000 triangles); a mesh with
  real holes is refused with a note to repair it first. Up to 200,000 triangles in all.
- **Names**: flat faces square to the axes are named like a box's, `+Z`, `-X`...; when several face
  the same way they are numbered from the outermost in (`+Z#0` the top, `+Z#1` the next one down).
  Other faces are `plane#k`, `cylinder#k`, `cone#k`, `sphere#k`, `torus#k`, `surface#k`, largest first.
  The anchors are the bounding box's (`center`, `+X`... like a box), plus the file's own `origin`.
- `at=` places the file's origin; `scale=25.4` for a part drawn in inches. The part rebuilds when the
  file changes. In the app, **Import** (under CREATE ▾, ⌃⇧O) copies the file next to the part first.

## Tolerances

Booleans treat surfaces closer than 0.0002 mm as touching, like Fusion's tolerant modelling. Two
roundings that meet exactly (a 1 mm wall rounded r=0.5 on both edges) are built a hair smaller and
the resulting 0.00001 mm sliver face is removed, so later fillets, shells and lofts on that body
see a clean full round.

Volumes are exact for flat and analytic faces, computed adaptively for B-spline faces (lofts,
scaled bodies), and taken from a fine mesh for the inner walls of shells, so the export panel's
numbers match what a slicer reports. Exported meshes close any gap a face's triangulation leaves.

## Errors

- A feature that fails is marked with an error and a message (for example a fillet radius too
  large for its edge). Features that depend on it are skipped, not built from wrong inputs;
  everything else still builds.
- A cut whose tools miss the body is flagged, with a hint about `.flipped()`.
- A Python error in the script reports its line number.

## The Mac app (for sharing)

OpenFusion also runs as a normal Mac app in its own window: a start screen (new part, open,
recent files, examples), parts in tabs (as in the browser), native Open and Save dialogs (Open
takes several parts at once, each in its own tab), a File menu (Close Tab ⌘W, and Next/Previous
Tab ⌃Tab / ⌃⇧Tab under View), exports saved where you choose, and double-click to open `.ofs`
files from Finder (each in a tab).

**Try the window from your venv first** (quick check, nothing is bundled):

```bash
pip install -e ".[app]"      # adds pywebview, the native window
openfusion app               # start screen; or: openfusion app part.ofs, or a folder
```

On Linux the window needs GTK or Qt bindings as well (for example `pip install "pywebview[qt]"`,
or your distribution's `python3-gi` and WebKitGTK packages in a venv made with
`--system-site-packages`). Where the window system offers no native file dialog, Open, New and
Save a copy as use the app's own file browser instead.

**Build the app to share** (Apple Silicon, macOS 12+; about 10 minutes the first time):

```bash
./packaging/mac/build_app.sh          # add --open to launch it when done
```

It downloads a standalone Python 3.12 (through `uv`), installs OpenFusion and its libraries into
`build-mac/OpenFusion.app`, trims it, precompiles it, tests it by building the showcase, signs
it ad hoc, and writes `dist/OpenFusion-<version>-arm64.dmg` (and a `.zip`). Your venv and system
Python are not touched. Send the `.dmg`: it contains the app, an Applications shortcut and
"Read me first", which explains the one-time "Open Anyway" step. The build has no Apple
Developer signature, so macOS asks once. The app writes its log to
`~/Library/Logs/OpenFusion.log`, recent files to `~/Library/Application Support/OpenFusion`,
and example copies to `~/Documents/OpenFusion`.

**Saving.** Every change is written through a temporary file beside the part, so a crash can't
leave half a file. Where macOS lets the app write the part but not create a file next to it (a
part opened by double-click in a folder the app hasn't been allowed into), it writes into the
part itself. If the part can't be written at all (Documents access denied, a full or read-only
disk) the change is kept in the app, a copy goes to `~/Library/Application Support/OpenFusion/Unsaved`,
and a red banner says why with a **Save a Copy As…** button; the next change tries again. The app
asks for Documents access with its own message (allow it in System Settings › Privacy & Security
› Files and Folders).

**Local network.** The app's window talks to its own engine over `127.0.0.1` (this computer only;
nothing is reachable from the network). Older versions looked up the computer's network name on
start, which made macOS ask for Local Network access; since 0.8.2 they don't, so you can say no.

## What is not built yet

Sketch extend and break, inch (UNC/UNF) threads, rib, web,
components. Imported meshes keep their curved areas as facets (cylinders and holes are not yet
recognised and rebuilt as true round faces). In the app, a new
step is always inserted as a whole statement; reordering steps by drag and drop is not there yet
(right-click > Roll back to here, then add, does the same job).

## Layout

```
openfusion/
  geom.py        right-handed frames and transforms
  topo.py        OpenCASCADE helpers
  body.py        bodies, face names, name propagation, mirror/scale naming
  primitives.py  primitives and their naming rules
  refs.py        lazy references, face points, the fallback chain
  document.py    features, evaluator, cache, report
  ops.py         operations
  features.py    profiles, revolve, loft, sweep, shell, draft
  sketch.py      constrained sketches: model, solver, regions, projected edges
  holes.py       holes (clearance, counterbore, countersink, tapped) and modelled ISO threads
  text.py        lettering profiles (fonts/: Liberation Sans, SIL Open Font License)
  construct.py   construction planes and axes
  importer.py    STEP, STL and 3MF import (meshes to solids, flat faces merged), face naming
  localserver.py the local web server (127.0.0.1 only, no network name lookups)
  loftshell.py   shell for bodies with smooth lofts: inner walls as lofts, chunks joined by tubes
  sweepshell.py  shell by sweeping a ball over the skin, for everything else the offset can't do
  export.py      STEP, STL, 3MF, viewer scene
  registry.py    the operations table: public names, app editing, tests and api.md all read it
  checks.py      check steps: expect, clearance, no_interference, min_wall, max_overhang
  selectors.py   faces and edges picked by rule: body.faces(...), body.edges(...)
  shapelib.py    the shape library (shapes.*): one function per shape, one builder
  modelinfo.py   openfusion inspect: bodies, faces, edges and points by name
  component.py   components: named, placed sub-assemblies
  render.py      openfusion render: a software renderer, PNG views without a browser
  scriptedit.py  surgical script edits: the GUI <-> script round trip
  viewer/        read-only live and static viewer (three.js r128 vendored, MIT)
  gui/server.py  the modeling app's server: sessions, undo, preview, file watching
  gui/sketchsrc.py  reads a sketch statement back apart for the app's sketch mode
  gui/workspace.py  documents: tabs, start screen, open/new/recent, examples, rename, save a copy, folder browsing
  app.py         the desktop app: native window (pywebview), dialogs, File menu, Finder opens
  gui/static/    the app's built frontend (three.js, CodeMirror; licenses in app.js.LEGAL.txt)
  cli.py         openfusion command
  mcp_server.py  openfusion mcp: build, inspect, render and the guide over MCP
  worker.py      the MCP server's warm worker: one loaded process, one engine cache
gui-src/         frontend source; `npm install && npm run build` rebuilds gui/static/app.js
examples/        sample parts
skills/          openfusion-modeling: a skill for building parts by script with an LLM
evals/           tasks with exact numbers and graded checks, for measuring how well a model models
packaging/mac/   build_app.sh (the shareable .app/.dmg), icons, friends' read-me
tests/           every operation, reference, route and command; randomized sweeps; the GUI in a browser
tools/           function_coverage.py: lists any function no test runs; api_reference.py: writes api.md
```

## Tests

```bash
python -m pytest                                   # everyday run: about a minute, 20 s limit per test
python -m pytest --slow                            # also the long shell checks (lofted parts): ~6 min
python -m pytest --slow --cov=openfusion --cov-report= && python tools/function_coverage.py
cd gui-src && npm test                             # front-end helpers (Node 18+, no install needed)
python evals/run.py check                          # the evaluation set's reference solutions
```

Every test has a time limit (20 s; `--max-seconds 60` for another, 180 s for the slow ones), and a
test past it fails saying so. Tests marked `slow` (shells of lofted parts, the browser test of every
tool) only run with `--slow`. `tools/function_coverage.py` lists every function in the package that
no test runs; measure it with `--slow`. `tests/test_completeness.py` fails when a new public function, operation, reference
method, server route or command has no test, and checks that every field of every toolbar tool is a
real parameter of its operation. `tests/test_gui_browser.py` drives every toolbar tool and the
Parameters table in Chromium; it is skipped unless Playwright is installed
(`pip install playwright pytest-cov && python -m playwright install chromium`).
