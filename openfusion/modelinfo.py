"""What a built model is made of, by name: for people and language models writing scripts.

    info = inspect_model(result, bodies=None, points=False)   # plain data (JSON-ready)
    print(format_text(info))

For every solid body: its size, volume and design anchors; every face (name, kind,
where it is, which way it faces); every edge (name, kind, where it runs); and with
points=True every named point on its flat faces (corners, edge middles, arc centres,
holes), each with the exact reference text to use in a script.
"""
from __future__ import annotations

import json
import re

import numpy as np

from . import topo
from .export import FLAT_KINDS


def _r(v, nd=3):
    if isinstance(v, (list, tuple, np.ndarray)):
        return [_r(x, nd) for x in v]
    x = round(float(v), nd)
    return 0.0 if x == 0 else x


def body_expr(result, bid: str) -> str:
    """How a body is written in the script: its variable, group[k] for a pattern or copy, and
    component.part for a component's body (engine_l/bell -> engine_l.bell)."""
    from .component import expr_of
    return expr_of(bid, {x.name for x in result.results})


def _face_info(b, f):
    kind = topo.surface_kind(f)
    area, c = topo.face_area_centroid(f)
    d = {"name": b.label_of(f) or "?", "kind": kind, "area": _r(area, 2), "centre": _r(c)}
    if kind == "plane":
        d["normal"] = _r(topo.plane_normal(f))
    else:
        ax = topo.surface_axis(f)
        if ax is not None:
            d["axis_point"], d["axis"] = _r(ax[0]), _r(ax[1])
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Sphere
        s = BRepAdaptor_Surface(f)
        if s.GetType() == GeomAbs_Cylinder:
            d["radius"] = _r(s.Cylinder().Radius())
        elif s.GetType() == GeomAbs_Sphere:
            d["radius"] = _r(s.Sphere().Radius())
    return d


def _edge_info(b, e, efmap):
    kind = topo.edge_kind(e)
    d = {"name": b.edge_label(e, efmap), "kind": kind, "length": _r(topo.edge_length(e), 2)}
    if kind == "circle":
        c, r, ax = topo.circle_center_radius(e)
        d.update(centre=_r(c), radius=_r(r), axis=_r(ax))
        if not topo.edge_is_closed(e):
            a, z = topo.edge_endpoints(e)
            d.update(start=_r(a), end=_r(z))
    else:
        a, z = topo.edge_endpoints(e)
        d.update(start=_r(a), end=_r(z))
    return d


def _points(b, expr, f, label):
    from .refs import face_anchor_frame, face_points
    origin, base, _ = b.parse_face(label)
    own = origin == b.id
    fr = face_anchor_frame(b, [f], base if own else None)
    pts = face_points(b, f, fr)
    q = json.dumps
    out = [{"ref": f"{expr}.face({q(label)}).anchor()", "kind": "centre", "at": _r(fr.origin)}]
    for k in ("corner", "mid", "arc", "hole", "boss", "inner"):
        for nm, p in pts["named"][k]:
            out.append({"ref": f"{expr}.face({q(label)}).{k}({q(nm)})", "kind": k, "at": _r(p)})
    return out


def inspect_model(result, bodies=None, points=False, faces=True, edges=True) -> dict:
    out = {"ok": result.ok, "summary": result.summary(),
           "problems": [{"step": x.name, "status": x.status, "message": x.message or "; ".join(x.warnings or [])}
                        for x in result.results if x.status not in ("ok", "cached")],
           "bodies": []}
    for b in result.bodies.values():
        if b.shape is None or (bodies and b.id not in bodies):
            continue
        if b.role != "solid" and not bodies:
            continue
        expr = body_expr(result, b.id)
        lo, hi = topo.bbox(b.shape)
        d = {"id": b.id, "expr": expr, "kind": b.kind, "role": b.role,
             "bbox": {"min": _r(lo), "max": _r(hi), "size": _r(np.asarray(hi) - np.asarray(lo))},
             "anchors": b.anchor_names()}
        from .shapelib import _SHAPES
        if b.kind in _SHAPES:            # a library shape: the sizes it was built with, defaults included
            import inspect as _inspect
            have = dict(b.params)
            order = [k for k in _inspect.signature(_SHAPES[b.kind]).parameters if k in have]
            d["sizes"] = {k: have[k] for k in order}
        if b.kind not in FLAT_KINDS:
            try:
                d["volume"] = _r(topo.volume(b.shape), 2)
                d["valid"] = topo.is_valid(b.shape)
                sols = topo.solids(b.shape)
                d["solids"] = len(sols)
                if len(sols) > 1:        # which bits are loose: biggest first
                    ps = []
                    for so in sols:
                        lo_, hi_ = topo.bbox(so)
                        ps.append({"volume": _r(topo.volume(so), 2), "min": _r(lo_), "max": _r(hi_)})
                    d["pieces"] = sorted(ps, key=lambda x: -x["volume"])
            except Exception:
                pass
        d["frame"] = {"origin": _r(b.frame.origin), "x": _r(b.frame.x), "z": _r(b.frame.z)}
        if faces:
            d["faces"] = []
            for f in topo.faces(b.shape):
                fi = _face_info(b, f)
                if points and fi["kind"] == "plane" and b.kind not in FLAT_KINDS:
                    try:
                        fi["points"] = _points(b, expr, f, fi["name"])
                    except Exception:
                        pass
                d["faces"].append(fi)
        if edges:
            efmap = topo.edge_face_map(b.shape)
            d["edges"] = sorted((_edge_info(b, e, efmap) for e, _ in efmap.items()), key=lambda x: x["name"])
        out["bodies"].append(d)
    return out


def _v(p):
    return "(" + ", ".join(f"{x:g}" for x in p) + ")"


def format_text(info: dict) -> str:
    lines = [info["summary"]]
    for p in info["problems"]:
        lines.append(f"  {p['status'].upper()} {p['step']}: {p['message']}")
    for b in info["bodies"]:
        bb = b["bbox"]
        head = f"\nBODY {b['expr']}" + (f" (id {b['id']})" if b["expr"] != b["id"] else "")
        head += f"  {b['kind']}, {b['role']}"
        if "volume" in b:
            head += f", volume {b['volume']:g} mm³" + ("" if b.get("valid", True) else ", BROKEN SOLID")
            if b.get("solids", 1) > 1:
                head += f", {b['solids']} separate pieces"
        lines.append(head)
        lines.append(f"  box {_v(bb['min'])} to {_v(bb['max'])}  size {_v(bb['size'])}")
        for k, pc in enumerate(b.get("pieces", [])):
            lines.append(f"  piece {k}: volume {pc['volume']:g}  box {_v(pc['min'])} to {_v(pc['max'])}")
        lines.append(f"  frame origin {_v(b['frame']['origin'])} x {_v(b['frame']['x'])} z {_v(b['frame']['z'])}")
        lines.append(f"  anchors: {', '.join(b['anchors'])}")
        if "sizes" in b:
            lines.append("  sizes: " + ", ".join(f"{k}={v:g}" for k, v in b["sizes"].items()))
        if "faces" in b:
            lines.append(f"  faces ({len(b['faces'])}):")
            for f in b["faces"]:
                s = f"    {f['name']:<34} {f['kind']:<8} area {f['area']:<9g} centre {_v(f['centre'])}"
                if "normal" in f:
                    s += f" normal {_v(f['normal'])}"
                if "radius" in f:
                    s += f" r {f['radius']:g}"
                if "axis" in f:
                    s += f" axis {_v(f['axis'])} through {_v(f['axis_point'])}"
                lines.append(s)
                for p in f.get("points", []):
                    lines.append(f"        {p['ref']:<70} {_v(p['at'])}")
        if "edges" in b:
            lines.append(f"  edges ({len(b['edges'])}):")
            for e in b["edges"]:
                s = f"    {e['name']:<44} {e['kind']:<6} length {e['length']:<8g}"
                if "radius" in e:
                    s += f" r {e['radius']:g} centre {_v(e['centre'])}"
                if "start" in e:
                    s += f" {_v(e['start'])} -> {_v(e['end'])}"
                lines.append(s)
    return "\n".join(lines)
