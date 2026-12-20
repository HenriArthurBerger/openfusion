"""Query references: faces and edges picked by what they are, not by their names.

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
"""
from __future__ import annotations

import fnmatch
import math

import numpy as np

from . import topo
from .refs import FaceAnchorRef, FaceRef, Handle, Ref, RefError, _q, sig

AXES = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}
FACE_TYPES = ("plane", "cylinder", "cone", "sphere", "torus", "bspline", "other")
EDGE_TYPES = ("line", "circle", "curve")


def parse_direction(spec, what="direction"):
    """'+Z', '-X', 'Z' (either way) or (x, y, z) -> (unit vector, either way?)."""
    if isinstance(spec, str):
        s = spec.strip().upper()
        sign = s[0] if s[:1] in ("+", "-") else ""
        if s.lstrip("+-") not in AXES:
            raise ValueError(f"{what}: use '+X', '-Y', 'Z' (either way)... or (x, y, z), not {spec!r}")
        v = np.array(AXES[s.lstrip("+-")]) * (-1.0 if sign == "-" else 1.0)
        return v, sign == ""
    try:
        v = np.asarray([float(c) for c in spec])
    except (TypeError, ValueError):
        v = np.zeros(0)
    if v.shape != (3,) or np.linalg.norm(v) < 1e-12:
        raise ValueError(f"{what}: use '+X', '-Y', 'Z' (either way)... or (x, y, z), not {spec!r}")
    return v / np.linalg.norm(v), False


def _in_frame(v, body, frame):
    if frame == "world":
        return v
    fr = body.frame
    w = v[0] * fr.x + v[1] * fr.y + v[2] * fr.z
    return w / np.linalg.norm(w)


def _check_frame(frame):
    if frame not in ("local", "world"):
        raise ValueError("frame must be 'local' (the body's own axes) or 'world'")


def _axis_name(v, body) -> str:
    """'+Z' when v is along one of the body's axes, else rounded numbers."""
    fr = body.frame
    for name, ax in (("X", fr.x), ("Y", fr.y), ("Z", fr.z)):
        d = float(np.dot(v, ax))
        if abs(abs(d) - 1) < 1e-4:
            return ("+" if d > 0 else "-") + name
    return "(" + ", ".join(f"{c:.2f}" for c in v) + ")"


# ===================================================================== measurements
def _normal(face):
    return topo.face_outward_normal(face)


def _face_point(face):
    return topo.face_area_centroid(face)[1]


def _edge_dir(edge):
    a, b = topo.edge_endpoints(edge)
    d = b - a
    n = np.linalg.norm(d)
    return d / n if n > 1e-12 else d


def describe_face(body, f) -> str:
    kind = topo.surface_kind(f)
    lab = body.label_of(f) or "?"
    if kind == "plane":
        return f"{lab} (plane, facing {_axis_name(_normal(f), body)})"
    return f"{lab} ({kind})"


def describe_edge(body, e, efmap=None) -> str:
    kind = topo.edge_kind(e)
    lab = body.edge_label(e, efmap)
    if kind == "line":
        return f"{lab} (line along {_axis_name(_edge_dir(e), body).lstrip('+-')}, {topo.edge_length(e):.4g} long)"
    if kind == "circle":
        return f"{lab} (circle r={topo.circle_center_radius(e)[1]:.4g})"
    return f"{lab} (curve)"


def _listing(body, items, faces: bool, limit=14) -> str:
    efmap = None if faces else topo.edge_face_map(body.shape)
    ds = [describe_face(body, x) if faces else describe_edge(body, x, efmap) for x in items[:limit]]
    more = f", and {len(items) - limit} more" if len(items) > limit else ""
    return ", ".join(ds) + more


# ===================================================================== steps
FACE_FILTERS = ("type", "facing", "named", "frame", "angle")
EDGE_FILTERS = ("type", "along", "convex", "named", "frame", "angle")


def _filter_step(faces: bool, kw: dict):
    allowed = FACE_FILTERS if faces else EDGE_FILTERS
    bad = [k for k in kw if k not in allowed]
    if bad:
        raise TypeError(f"{'faces' if faces else 'edges'}: no filter {', '.join(bad)} "
                        f"(filters: {', '.join(allowed)})")
    kw = {k: v for k, v in kw.items() if v is not None}
    kw.setdefault("frame", "local")
    kw.setdefault("angle", 1.0)
    _check_frame(kw["frame"])
    types = FACE_TYPES if faces else EDGE_TYPES
    t = kw.get("type")
    if t is not None:
        ts = [t] if isinstance(t, str) else list(t)
        for x in ts:
            if x not in types:
                raise ValueError(f"type: one of {', '.join(types)}, not {x!r}")
        kw["type"] = tuple(ts)
    for key in ("facing", "along"):
        if key in kw:
            v = kw[key]
            parse_direction(v, key)
            kw[key] = v if isinstance(v, str) else tuple(float(c) for c in v)
    if "convex" in kw and not isinstance(kw["convex"], bool):
        raise ValueError("convex: True (outside edges) or False (inside corners)")
    if "named" in kw and not isinstance(kw["named"], str):
        raise ValueError("named: a face or edge name, with * and ? as wildcards ('fillet1(*')")
    if not 0 < float(kw["angle"]) < 90:
        raise ValueError("angle: the tolerance in degrees, between 0 and 90")
    return ("filter", tuple(sorted(kw.items())))


def _step_repr(step) -> str:
    kind = step[0]
    if kind == "filter":
        kw = dict(step[1])
        shown = [f"{k}={_q(v) if isinstance(v, str) else (_q(v[0]) if k == 'type' and len(v) == 1 else repr(v))}"
                 for k, v in kw.items() if not ((k == "frame" and v == "local") or (k == "angle" and v == 1.0))]
        return ", ".join(shown)
    if kind in ("max", "min"):
        ax = _q(step[1]) if isinstance(step[1], str) else repr(tuple(step[1]))
        return f".{kind}({ax}{', frame=' + _q(step[2]) if step[2] != 'local' else ''})"
    if kind == "nearest":
        return f".nearest({step[1]!r})"
    return f".{kind}()"


class _Query:
    """Shared by FaceQuery and EdgeQuery: a source reference and the steps that narrow it."""

    faces_kind = True

    def _start(self, ctx):  # pragma: no cover  (each kind of query has its own)
        raise NotImplementedError

    def _with(self, step):
        c = object.__new__(type(self))
        c.__dict__.update(self.__dict__)
        c.steps = self.steps + (step,)
        return c

    def _sig(self, tag):
        return f"{tag}({sig(self.source)};{sig(list(self.steps))})"

    def _repr(self, plural):
        from .refs import AllEdgesRef, FaceEdgesRef
        src = self.source
        steps = list(self.steps)
        lead = None                      # how the source was written: plate.faces(...), plate.edges("+Z", ...)
        if isinstance(src, Handle):
            lead, args = src.body_id, []
        elif isinstance(src, AllEdgesRef):
            lead, args = src.handle.body_id, []
        elif (isinstance(src, FaceEdgesRef) and type(src.face_ref) is FaceRef and src.face_ref.hint is None):
            lead, args = src.face_ref.handle.body_id, [_q(src.face_ref.name)] + ([f"kind={_q(src.kind)}"] if src.kind != "all" else [])
        if lead is not None:
            if steps and steps[0][0] == "filter":
                args.append(_step_repr(steps.pop(0)))
            text = f"{lead}.{plural}({', '.join(args)})"
        else:
            text = repr(src)
        for st in steps:
            if st[0] == "filter":
                text += f".filter({_step_repr(st)})"
            elif st[0] in ("union", "minus"):
                text = f"({text} {'|' if st[0] == 'union' else '-'} {st[1]!r})"
            else:
                text += _step_repr(st)
        return text

    def _resolve(self, ctx):
        body, items = self._start(ctx)
        what = "face" if self.faces_kind else "edge"
        everything = list(items)
        for st in self.steps:
            before = items
            items = self._apply(ctx, body, items, st)
            if not items:
                if st[0] == "one":
                    break
                done = self._repr_upto(st)
                raise RefError(f"{done} matched no {what}. {body.id}'s {what}s here: "
                               f"{_listing(body, before or everything, self.faces_kind)}")
        return body, items

    def _repr_upto(self, step):
        k = self.steps.index(step) + 1
        c = object.__new__(type(self))
        c.__dict__.update(self.__dict__)
        c.steps = self.steps[:k]
        return repr(c)

    def _apply(self, ctx, body, items, st):
        kind = st[0]
        lo, hi = topo.bbox(body.shape)
        tol = 1e-6 * max(1.0, float(np.linalg.norm(hi - lo)))
        if kind == "filter":
            return self._filter(body, items, dict(st[1]))
        if kind in ("max", "min"):
            v, _ = parse_direction(st[1], kind)
            v = _in_frame(v, body, st[2])
            pos = [float(np.dot(self._point(x), v)) for x in items]
            best = max(pos) if kind == "max" else min(pos)
            return [x for x, p in zip(items, pos) if abs(p - best) <= tol * 10]
        if kind in ("largest", "smallest", "longest", "shortest"):
            size = [self._size(x) for x in items]
            best = max(size) if kind in ("largest", "longest") else min(size)
            return [x for x, s in zip(items, size) if abs(s - best) <= max(tol, 1e-6 * abs(best))]
        if kind == "nearest":
            p = ctx.frame(st[1]).origin
            d = [_dist(p, x) for x in items]
            best = min(d)
            return [x for x, dd in zip(items, d) if dd - best <= tol * 10]
        if kind == "one":
            if len(items) != 1:
                raise RefError(f"{self._repr_upto(st)}: expected exactly one {'face' if self.faces_kind else 'edge'}, "
                               f"found {len(items)}: {_listing(body, items, self.faces_kind)}")
            return items
        if kind in ("union", "minus"):
            ob, others = st[1].resolve(ctx)
            if ob.id != body.id:
                raise RefError(f"{st[1]!r} is on {ob.id}, not {body.id}: a query combines {'faces' if self.faces_kind else 'edges'} of one body")
            if kind == "union":
                return items + [x for x in others if not any(x.IsSame(y) for y in items)]
            return [x for x in items if not any(x.IsSame(y) for y in others)]
        raise ValueError(f"unknown query step {kind}")   # pragma: no cover

    # -- narrowing (shared by both kinds) ---------------------------------
    def max(self, axis="Z", frame="local"):
        """Those furthest along an axis ('Z', '-X', (x, y, z)): the top faces, the top edges."""
        parse_direction(axis, "max")
        _check_frame(frame)
        return self._with(("max", axis if isinstance(axis, str) else tuple(map(float, axis)), frame))

    def min(self, axis="Z", frame="local"):
        """Those least far along an axis: min("Z") is the bottom."""
        parse_direction(axis, "min")
        _check_frame(frame)
        return self._with(("min", axis if isinstance(axis, str) else tuple(map(float, axis)), frame))

    def nearest(self, to):
        """Those closest to a point (an anchor, a face point, world.point(...))."""
        return self._with(("nearest", to))

    def one(self):
        """Exactly one, or the step fails and lists what there is."""
        return self._with(("one",))

    def __or__(self, other):
        return self._with(("union", other))

    def __sub__(self, other):
        return self._with(("minus", other))


def _dist(p, shape):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.gp import gp_Pnt
    d = BRepExtrema_DistShapeShape(BRepBuilderAPI_MakeVertex(gp_Pnt(*map(float, p))).Vertex(), shape)
    return d.Value() if d.IsDone() else math.inf


# ===================================================================== faces
class FaceQuery(_Query, FaceRef):
    """Faces of a body picked by kind, direction, position or size (see the module's docstring)."""

    faces_kind = True
    query_ = True

    def __init__(self, source, steps=()):
        handle = source if isinstance(source, Handle) else source.handle
        FaceRef.__init__(self, handle, "", None)
        self.source, self.steps = source, tuple(steps)

    def sig(self):
        return self._sig("FQ")

    def __repr__(self):
        return self._repr("faces")

    def _start(self, ctx):
        if isinstance(self.source, Handle):
            body = ctx.body(self.source)
            return body, topo.faces(body.shape)
        return self.source.resolve(ctx)

    def resolve(self, ctx):
        return self._resolve(ctx)

    def _point(self, f):
        return _face_point(f)

    def _size(self, f):
        return topo.face_area_centroid(f)[0]

    def _filter(self, body, faces, kw):
        out = faces
        if "type" in kw:
            out = [f for f in out if topo.surface_kind(f) in kw["type"]]
        if "facing" in kw:             # (flat faces: a round face faces every way)
            v, either = parse_direction(kw["facing"], "facing")
            v = _in_frame(v, body, kw["frame"])
            c = math.cos(math.radians(float(kw["angle"])))
            out = [f for f in out if topo.surface_kind(f) == "plane"
                   for d in [float(np.dot(_normal(f), v))] if (abs(d) if either else d) >= c]
        if "named" in kw:
            pat = kw["named"]
            out = [f for f in out if fnmatch.fnmatchcase(body.label_of(f) or "", pat)]
        return out

    def filter(self, type=None, facing=None, named=None, frame="local", angle=1.0):
        """Keep the faces that are of a surface type ('plane', 'cylinder', 'cone', 'sphere',
        'torus', 'bspline' or a list), are flat and face a direction ('+Z', 'X' either way,
        (x, y, z)) or have a name matching a pattern (* and ? as wildcards)."""
        return self._with(_filter_step(True, dict(type=type, facing=facing, named=named, frame=frame, angle=angle)))

    def largest(self):
        """The face with the most area (all of them if several tie)."""
        return self._with(("largest",))

    def smallest(self):
        """The face with the least area (all of them if several tie)."""
        return self._with(("smallest",))

    def anchor(self):
        # a query that finds nothing is an error, not a fallback to the body's origin
        return FaceAnchorRef(self).strict()

    def edges(self, kind="all"):
        from .refs import FaceEdgesRef
        return FaceEdgesRef(self, kind)


# ===================================================================== edges
class EdgeQuery(_Query, Ref):
    """Edges of a body picked by kind, direction, convexity, position or length."""

    faces_kind = False

    def __init__(self, source, steps=()):
        self.source, self.steps = source, tuple(steps)

    def sig(self):
        return self._sig("EQ")

    def __repr__(self):
        return self._repr("edges")

    def _start(self, ctx):
        body, edges = self.source.resolve(ctx)
        # a seam (where a round face meets itself) is not an edge anyone means to pick
        efmap = topo.edge_face_map(body.shape)
        real = [e for e in edges if len(_distinct(efmap.get(e, []))) != 1]
        return body, real

    def resolve(self, ctx, who=None):
        return self._resolve(ctx)

    def _point(self, e):
        return topo.edge_midpoint(e)

    def _size(self, e):
        return topo.edge_length(e)

    def _filter(self, body, edges, kw):
        out = edges
        if "type" in kw:
            out = [e for e in out if topo.edge_kind(e) in kw["type"]]
        if "along" in kw:
            v, _ = parse_direction(kw["along"], "along")
            v = _in_frame(v, body, kw["frame"])
            c = math.cos(math.radians(float(kw["angle"])))
            out = [e for e in out if topo.edge_kind(e) == "line" and abs(float(np.dot(_edge_dir(e), v))) >= c]
        if "convex" in kw:
            want = _concavity(body.shape, "convex" if kw["convex"] else "concave")
            out = [e for e in out if want(e)]
        if "named" in kw:
            efmap = topo.edge_face_map(body.shape)
            out = [e for e in out if fnmatch.fnmatchcase(body.edge_label(e, efmap), kw["named"])]
        return out

    def filter(self, type=None, along=None, convex=None, named=None, frame="local", angle=1.0):
        """Keep the edges that are of a type ('line', 'circle', 'curve'), straight and along a
        direction ('Z', (x, y, z)), convex (True: outside edges, a box's; False: inside corners,
        where a boss meets a plate; edges between faces that meet smoothly are neither) or have
        a name matching a pattern (* and ? as wildcards)."""
        return self._with(_filter_step(False, dict(type=type, along=along, convex=convex, named=named,
                                                   frame=frame, angle=angle)))

    def longest(self):
        """The longest edge (all of them if several tie)."""
        return self._with(("longest",))

    def shortest(self):
        """The shortest edge (all of them if several tie)."""
        return self._with(("shortest",))


def _distinct(faces):
    out = []
    for f in faces:
        if not any(f.IsSame(g) for g in out):
            out.append(f)
    return out


def _concavity(shape, want):
    from OCP.BRepOffset import BRepOffset_Analyse
    from OCP.ChFiDS import ChFiDS_Concave, ChFiDS_Convex
    an = BRepOffset_Analyse(shape, math.radians(1.0))
    target = ChFiDS_Convex if want == "convex" else ChFiDS_Concave

    def test(e):
        try:
            types = [it.Type() for it in an.Type(e)]
        except Exception:
            return False
        return bool(types) and all(t == target for t in types)
    return test


def faces_of(handle, **filters):
    """handle.faces(...): every face of the body, narrowed by the filters given."""
    _filter_step(True, filters)           # (mistakes fail on the script's line)
    q = FaceQuery(handle)
    return q.filter(**filters) if any(v is not None for k, v in filters.items() if k not in ("frame", "angle")) else q


def edges_query(base, **filters):
    """handle.edges(..., filters): the edges of `base` narrowed by the filters given."""
    _filter_step(False, filters)
    if any(v is not None for k, v in filters.items() if k not in ("frame", "angle")):
        return EdgeQuery(base).filter(**filters)
    return base
