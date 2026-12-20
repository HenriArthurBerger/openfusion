"""openfusion command line.

  openfusion build part.ofs [--set name=value ...] [-o part.3mf -o part.step] [--body NAME ...] [--each] [--quiet]
  openfusion watch part.ofs [--port 8765] [--set name=value ...]
  openfusion view  part.ofs -o part.html
  openfusion gui   part.ofs [--port 8770]
  openfusion new   part.ofs
  openfusion inspect part.ofs [--body NAME ...] [--points] [--json] [--no-edges]
  openfusion render  part.ofs -o view.png [--view iso --view top ...] [--size 480] [--face body:name] [--edge body:name]
  openfusion mcp [--root DIR] [--http PORT]          # tools for MCP clients and local LLM agents
"""
from __future__ import annotations

import argparse
import os
import pathlib
import signal
import sys

TEMPLATE = '''# OpenFusion part. Edit, save, and `openfusion watch` rebuilds it.
from openfusion import *

# the part's parameters: edit them here or in the app (Parameters, Ctrl+Shift+V)
params({
    "width":  40 * mm,   # plate size along X
    "depth":  30 * mm,   # plate size along Y
    "height": 6 * mm,    # plate thickness
    "peg_r":  4 * mm,    # peg radius
    "peg_h":  12 * mm,   # peg height
})

base = box(length=P.width, width=P.depth, height=P.height, origin="center_xy")
peg  = cylinder(r=P.peg_r, h=P.peg_h)
place(peg.anchor("-Z"), onto=base.anchor("+Z"))   # peg stands on the center of the top face
join(base, tools=[peg])
fillet(base, edges=base.edges("+Z", kind="outer"), r=1 * mm)
'''


def _overrides(pairs):
    from . import cm, deg, inch, mm
    out = {}
    for p in pairs or []:
        if "=" not in p:
            raise SystemExit(f"--set expects name=value, got '{p}'")
        k, v = p.split("=", 1)
        try:
            out[k.strip()] = float(eval(v, {"__builtins__": {}}, {"mm": mm, "cm": cm, "inch": inch, "deg": deg}))
        except Exception:
            raise SystemExit(f"--set {k}: cannot read '{v}' as a number (units mm, cm, inch allowed)")
    return out


# The engine builds use. A long-lived process (the MCP server's worker) sets one here so its
# cache carries over from one command to the next; otherwise each command starts afresh.
SHARED_ENGINE = None


def _engine():
    from .document import Engine
    return SHARED_ENGINE if SHARED_ENGINE is not None else Engine()


def _quiet_occt():
    """Silence OCCT's console chatter (STEP writer statistics)."""
    try:
        from OCP.Message import Message
        msgr = Message.DefaultMessenger_s()
        printers = msgr.Printers()
        for p in list(printers):
            msgr.RemovePrinter(p)
    except Exception:
        pass


def _pairs(items, what):
    out = []
    for it in items or []:
        if ":" not in it:
            raise SystemExit(f"--{what} expects BODY:NAME, got '{it}'")
        b, n = it.split(":", 1)
        out.append((b.strip(), n.strip()))
    return out


PROBE = "probe_at_"


def _probes(a, ov):
    """Build the script with one tiny marker per --at reference; return (result, [(ref, frame or error)])."""
    src = pathlib.Path(a.script).read_text(encoding="utf-8")
    refs = list(getattr(a, "at", None) or [])
    if refs:
        src += "\n" + "".join(f"{PROBE}{k} = sphere(r=0.001, at={r})\n" for k, r in enumerate(refs))
    res = _engine().run_source(src, ov, path=os.path.abspath(a.script)) if refs else _engine().run_file(a.script, ov)
    found = []
    for k, r in enumerate(refs):
        b = res.bodies.get(f"{PROBE}{k}")
        if b is not None and b.shape is not None:
            found.append((r, b.frame))
        else:
            msg = next((x.message for x in res.results if x.name == f"{PROBE}{k}"), "") or "did not resolve"
            found.append((r, msg))
        res.bodies.pop(f"{PROBE}{k}", None)
    res.results[:] = [x for x in res.results if not x.name.startswith(PROBE)]
    return res, found


def _inspect_or_render(a, ov):
    res, probes = _probes(a, ov)
    if res.script_error:
        print(res.report())
        return 1
    for ref, fr in probes:
        if isinstance(fr, str):
            print(f"at {ref}: {fr}")
        else:
            v = lambda p: "(" + ", ".join(f"{round(float(x), 4) + 0:g}" for x in p) + ")"
            print(f"at {ref}: origin {v(fr.origin)}  x {v(fr.x)}  y {v(fr.y)}  z {v(fr.z)}")
    if a.cmd == "inspect":
        import json
        from .modelinfo import format_text, inspect_model
        info = inspect_model(res, bodies=a.body, points=a.points, faces=not a.no_faces, edges=not a.no_edges)
        print(json.dumps(info, indent=1) if a.json else format_text(info))
        return 0 if res.ok else 1
    from .render import render_png
    pts = [fr.origin for _, fr in probes if not isinstance(fr, str)]
    for p in a.point or []:
        try:
            pts.append([float(x) for x in p.split(",")])
        except ValueError:
            raise SystemExit(f"--point expects X,Y,Z, got '{p}'")
    known = {b.id for b in res.bodies.values()}
    for b, n in _pairs(a.face, "face") + _pairs(a.edge, "edge"):
        if b not in known:
            raise SystemExit(f"no body '{b}' (bodies: {', '.join(sorted(known))})")
    for b, n in _pairs(a.face, "face"):
        if not res.bodies[b].faces_named(n):
            raise SystemExit(f"{b} has no face '{n}' (see: openfusion inspect {a.script} --body {b})")
    from .body import NameError_
    for b, n in _pairs(a.edge, "edge"):
        try:
            found = res.bodies[b].edges_named(n)
        except NameError_ as e:
            raise SystemExit(str(e))
        if not found:
            raise SystemExit(f"{b} has no edge '{n}' (see: openfusion inspect {a.script} --body {b})")
    views = a.view or ["iso", "front", "top", "right"]
    try:
        png = render_png(res, views=views, size=a.size, bodies=a.body, highlight_faces=_pairs(a.face, "face"),
                         highlight_edges=_pairs(a.edge, "edge"), points=pts)
    except ValueError as e:
        raise SystemExit(str(e))
    pathlib.Path(a.output).write_bytes(png)
    print(res.summary())
    print(f"Wrote {a.output} ({', '.join(views)})")
    return 0 if res.ok else 1


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if argv is None and hasattr(signal, "SIGPIPE") and args[:1] not in (["gui"], ["watch"], ["app"]):
        # `openfusion inspect ... | head` just stops. Not for the servers: a browser dropping a
        # connection (a reload) would kill them, so they keep Python's BrokenPipeError instead.
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    if args[:1] == ["mcp"]:                    # (its own options; stdout belongs to the protocol)
        from .mcp_server import main as mcp_main
        return mcp_main(args[1:])
    ap = argparse.ArgumentParser(prog="openfusion", description="Parametric, anchor-based modeling for 3D printing.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("mcp", help="serve build, inspect and render to MCP clients (local LLM tools, Claude...): openfusion mcp --help")
    b = sub.add_parser("build", help="build a script, print the timeline report, export files")
    b.add_argument("script")
    b.add_argument("--set", action="append", metavar="NAME=VALUE", help="override a parameter (repeatable)")
    b.add_argument("-o", "--output", action="append", help="export: .3mf, .stl or .step (repeatable)")
    b.add_argument("--tolerance", type=float, default=0.01, help="mesh deviation for STL/3MF in mm (default 0.01)")
    b.add_argument("--body", action="append", metavar="NAME",
                   help="export only this body (repeatable; picks reference bodies too). Default: every solid body")
    b.add_argument("--each", action="store_true", help="one file per body: part.stl becomes part-plate.stl, part-post.stl, ...")
    b.add_argument("--quiet", action="store_true", help="only print problems and the summary")
    w = sub.add_parser("watch", help="live viewer that rebuilds on every save")
    w.add_argument("script")
    w.add_argument("--port", type=int, default=8765)
    w.add_argument("--set", action="append", metavar="NAME=VALUE")
    w.add_argument("--no-browser", action="store_true")
    v = sub.add_parser("view", help="write a self-contained HTML viewer of the model")
    v.add_argument("script")
    v.add_argument("-o", "--output", required=True)
    v.add_argument("--set", action="append", metavar="NAME=VALUE")
    g = sub.add_parser("gui", help="the modeling app: build by clicking, the script is written for you")
    g.add_argument("paths", nargs="*", metavar="PART_OR_FOLDER",
                   help="parts to open, each in a tab, or a folder to open parts from (none: the start screen)")
    g.add_argument("--port", type=int, default=8770)
    g.add_argument("--no-browser", action="store_true")
    ap_ = sub.add_parser("app", help="the modeling app in its own window (needs: pip install 'openfusion[app]')")
    ap_.add_argument("paths", nargs="*", metavar="PART_OR_FOLDER")
    n = sub.add_parser("new", help="create a starter script")
    n.add_argument("script")
    i = sub.add_parser("inspect", help="list every body's faces, edges and named points, with the names to use in a script")
    i.add_argument("script")
    i.add_argument("--body", action="append", metavar="NAME", help="only this body (repeatable); also shows sketches and removed bodies")
    i.add_argument("--points", action="store_true", help="also list the named points of every flat face (corners, arc centres, holes...)")
    i.add_argument("--no-faces", action="store_true")
    i.add_argument("--no-edges", action="store_true")
    i.add_argument("--json", action="store_true", help="print JSON instead of text")
    i.add_argument("--at", action="append", metavar="REF", help='where a reference lands, e.g. --at \'plate.face("+Z").corner("+X+Y")\' (repeatable)')
    i.add_argument("--set", action="append", metavar="NAME=VALUE")
    rd = sub.add_parser("render", help="write a PNG of the model from one or more directions (no browser needed)")
    rd.add_argument("script")
    rd.add_argument("-o", "--output", required=True, help="the .png to write")
    rd.add_argument("--view", action="append", help="iso, iso_back, iso_below, front, back, left, right, top, bottom (repeatable; default: iso, front, top, right)")
    rd.add_argument("--size", type=int, default=480, help="pixels per view (default 480)")
    rd.add_argument("--body", action="append", metavar="NAME", help="draw only this body (repeatable)")
    rd.add_argument("--face", action="append", metavar="BODY:FACE", help="paint a face orange, e.g. plate:+Z (repeatable)")
    rd.add_argument("--edge", action="append", metavar="BODY:EDGE", help="draw an edge thick orange, e.g. plate:+X+Z (repeatable)")
    rd.add_argument("--point", action="append", metavar="X,Y,Z", help="mark a point red (repeatable)")
    rd.add_argument("--at", action="append", metavar="REF", help="mark where a reference lands, e.g. 'plate.face(\"+Z\").corner(\"+X+Y\")' (repeatable)")
    rd.add_argument("--set", action="append", metavar="NAME=VALUE")
    a = ap.parse_args(argv)
    _quiet_occt()

    if a.cmd == "gui":
        from .gui.server import serve as serve_gui
        serve_gui(a.paths, a.port, open_browser=not a.no_browser)
        return 0

    if a.cmd == "app":
        from .app import main as app_main
        app_main(list(a.paths))
        return 0

    if a.cmd == "new":
        p = pathlib.Path(a.script)
        if p.exists():
            raise SystemExit(f"{p} already exists")
        p.write_text(TEMPLATE)
        print(f"Created {p}. Next: openfusion gui {p}")
        return 0

    if not os.path.exists(a.script):
        raise SystemExit(f"no such file: {a.script}")
    ov = _overrides(getattr(a, "set", None))
    if a.cmd in ("inspect", "render"):
        return _inspect_or_render(a, ov)
    bad = [o for o in (getattr(a, "output", None) or []) if a.cmd == "build"
           and not o.lower().endswith((".stl", ".3mf", ".step", ".stp"))]
    if bad:
        raise SystemExit(f"-o {bad[0]}: the file name must end in .stl, .3mf or .step")

    if a.cmd == "watch":
        from .viewer import serve
        serve(a.script, a.port, ov, open_browser=not a.no_browser)
        return 0

    res = _engine().run_file(a.script, ov)

    if a.cmd == "view":
        from .viewer import static_page
        pathlib.Path(a.output).write_text(static_page(res, os.path.abspath(a.script)), encoding="utf-8")
        print(res.summary())
        print(f"Wrote {a.output}")
        return 0 if res.ok else 1

    if a.quiet:
        lines = [l for l in res.report().splitlines() if l.startswith((" X", " -", " !", "      ", "SCRIPT"))]
        print("\n".join(lines + [res.summary()]))
    else:
        print(res.report())
    from .export import export
    if a.body:
        missing = [n for n in a.body if n not in res.bodies or res.bodies[n].role == "removed"]
        if missing:
            print(f"No body named {', '.join(missing)}. Bodies: {', '.join(res.bodies)}", file=sys.stderr)
            return 1
        stale = [f"{n} ({res.stale[n]} failed)" for n in a.body if n in res.stale]
        if stale:
            print(f"Out of date, nothing exported: {', '.join(stale)}", file=sys.stderr)
            return 1
        chosen = [res.bodies[n] for n in a.body]
    else:
        if not res.ok:
            print("Build has errors; nothing exported." if a.output else "", file=sys.stderr)
            return 1
        chosen = res.solids()
    for out in a.output or []:
        targets = [(out, [b]) for b in chosen] if a.each else [(out, chosen)]
        for path, bs in targets:
            if a.each:
                stem, _, ext = out.rpartition(".")
                path = f"{stem}-{bs[0].id.replace('/', '.')}.{ext}"      # (a component's part: engine.bell)
            k = export(bs, path, a.tolerance, only_solid=not a.body)
            print(f"Wrote {path} ({k} {'triangles' if path.lower().endswith('.stl') else 'bodies'})")
    return 0 if res.ok or a.body else 1


if __name__ == "__main__":
    sys.exit(main())
