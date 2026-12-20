"""Checks: steps that read the model and fail the build when it isn't what was meant.

A model can build without errors and still be wrong: a lid 0.1 mm too big for its case, a
post that came out as a second solid, a wall thinner than a nozzle can print. Saying what the
part must be, in the script, turns those into errors at the step that says so:

    expect(case, solids=1, size=(80, 50, 30))
    clearance(lid, case, min=0.2)
    min_wall(case, 1.2)

A check changes nothing. When it passes its result says what it measured; when it fails the
step is an error (or, with warn=True, a warning) that says what was found and where.
"""
from __future__ import annotations

import math

import numpy as np

from . import topo
from .ops import _record


class CheckFailed(RuntimeError):
    """A check found the model isn't what the script says it must be."""


def _verdict(ctx, who: str, problems: list, facts: str, warn: bool):
    if problems:
        msg = f"{who}: {'; '.join(problems)}" + (f" (measured: {facts})" if facts else "")
        if warn:
            ctx.warn(msg)
            return
        raise CheckFailed(msg)
    ctx.note(f"{who}: {facts}" if facts else f"{who}: ok")


def _f(x) -> str:
    return f"{x:.3f}".rstrip("0").rstrip(".") if abs(x) < 1e9 else f"{x:.4g}"


def _a(x) -> str:
    """An area, as precisely as it is worth saying."""
    return f"{x:.0f}" if x >= 10 else f"{x:.2g}"


def _xyz(p) -> str:
    return "(" + ", ".join(_f(float(c)) for c in p) + ")"


def _range_problem(what: str, value: float, want, unit: str, rel=0.01):
    """want: a number (within rel of it) or (low, high), either end None for open."""
    if want is None:
        return None
    if isinstance(want, (tuple, list)):
        if len(want) != 2:
            raise ValueError(f"{what}: give a number or (low, high)")
        lo, hi = want
        if (lo is not None and value < lo) or (hi is not None and value > hi):
            lo_s = "…" if lo is None else _f(lo)
            hi_s = "…" if hi is None else _f(hi)
            return f"{what} is {_f(value)} {unit}, expected {lo_s} to {hi_s} {unit}"
        return None
    want = float(want)
    if abs(value - want) > rel * abs(want) + 1e-9:
        return f"{what} is {_f(value)} {unit}, expected {_f(want)} {unit} (±{rel * 100:g}%)"
    return None


def _shapes(ctx, items):
    return [b.shape for b in ctx.bodies(items if isinstance(items, (list, tuple)) else [items])]


def _names(ctx, items) -> str:
    return ", ".join(b.id for b in ctx.bodies(items if isinstance(items, (list, tuple)) else [items]))


def _overlap(a, b) -> float:
    """Volume two shapes share (0 when their boxes don't meet)."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    la, ha = topo.bbox(a)
    lb, hb = topo.bbox(b)
    if np.any(ha < lb) or np.any(hb < la):
        return 0.0
    if not topo.solids(a) or not topo.solids(b):
        return 0.0
    common = BRepAlgoAPI_Common(a, b)
    if not common.IsDone():
        raise RuntimeError("the geometry kernel couldn't intersect these bodies to check them")
    return abs(topo.volume(common.Shape()))


# ===================================================================== expect
@_record("check")
def _expect(ctx, body, solids=1, size=None, volume=None, area=None, fits_in=None, tol=0.05, warn=False):
    """Say what a body must be; the step fails if it isn't. Everything in world mm:
      solids=1          how many separate solids it is (None: don't check). It must also be a
                        sound solid (the kernel's validity check).
      size=(x, y, z)    its bounding box, each within tol mm; None skips an axis: size=(80, None, 3)
      fits_in=(x, y, z) its bounding box is no bigger than this (a printer's bed and height)
      volume=, area=    mm³ / mm²: a number (within 1%) or (low, high), an end may be None
      warn=True         a warning instead of an error
    When it passes, its result lists what it measured."""
    b = ctx.body(body)
    shape = b.shape
    problems = []
    n = len(topo.solids(shape))
    if solids is not None and n != int(solids):
        problems.append(f"it is {n} solid{'s' if n != 1 else ''}, expected {int(solids)}"
                        + (" (a part that should be joined isn't, or a cut went right through)" if n > solids else ""))
    if n and not topo.is_valid(shape):
        problems.append("it is not a sound solid (the geometry kernel's check fails on it)")
    lo, hi = topo.bbox(shape)
    ext = hi - lo
    facts = [f"{n} solid{'s' if n != 1 else ''}", "size " + " × ".join(_f(float(e)) for e in ext)]
    if size is not None:
        if len(size) != 3:
            raise ValueError("size=(x, y, z): give three values (None skips one)")
        for ax, want, got in zip("XYZ", size, ext):
            if want is not None and abs(float(got) - float(want)) > tol:
                problems.append(f"{ax} size is {_f(float(got))} mm, expected {_f(float(want))} (±{_f(tol)})")
    if fits_in is not None:
        if len(fits_in) != 3:
            raise ValueError("fits_in=(x, y, z): give three values (None skips one)")
        for ax, lim, got in zip("XYZ", fits_in, ext):
            if lim is not None and float(got) > float(lim) + 1e-9:
                problems.append(f"{ax} size is {_f(float(got))} mm, more than the {_f(float(lim))} it must fit in")
    if volume is not None:
        v = topo.volume(shape)
        facts.append(f"volume {_f(v)} mm³")
        p = _range_problem("volume", v, volume, "mm³")
        if p:
            problems.append(p)
    if area is not None:
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        props = GProp_GProps()
        BRepGProp.SurfaceProperties_s(shape, props)
        facts.append(f"area {_f(props.Mass())} mm²")
        p = _range_problem("area", props.Mass(), area, "mm²")
        if p:
            problems.append(p)
    _verdict(ctx, f"expect({b.id})", problems, ", ".join(facts), warn)


# ===================================================================== clearance
@_record("check")
def _clearance(ctx, a, b, min=0.0, max=None, warn=False):
    """The gap between bodies a and b (each a body, a group or a list) is at least min mm (and,
    with max=, at most max mm): clearance(lid, case, min=0.2) for a lid that must drop in,
    clearance(pin, hole, min=0.1, max=0.3) for a fit. min=0 only rules out overlapping.
    Bodies that overlap fail, with the volume they share, unless min=None: then
    clearance(a, b, min=None, max=0) says they must touch or overlap."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    need_lo, need_hi = min, max
    if need_lo is None and need_hi is None:
        raise ValueError("clearance: give min= or max= (mm)")
    sa, sb = topo.compound(_shapes(ctx, a)), topo.compound(_shapes(ctx, b))
    who = f"clearance({_names(ctx, a)} ↔ {_names(ctx, b)})"
    shared = sum(_overlap(x, y) for x in _shapes(ctx, a) for y in _shapes(ctx, b))
    if shared > 1e-6:
        if need_lo is None:              # overlapping is allowed: the gap counts as none
            _verdict(ctx, who, [], f"they overlap by {_f(shared)} mm³", warn)
        else:
            _verdict(ctx, who, [f"they overlap: {_f(shared)} mm³ of material is in both"], "", warn)
        return
    dss = BRepExtrema_DistShapeShape(sa, sb)
    if not dss.IsDone():
        raise RuntimeError("the geometry kernel couldn't measure the gap between these bodies")
    gap = dss.Value()
    where = _xyz(topo.to_np(dss.PointOnShape1(1))) if dss.NbSolution() else ""
    problems = []
    if need_lo is not None and gap < float(need_lo) - 1e-7:
        problems.append(f"the gap is {_f(gap)} mm at {where}, less than {_f(float(need_lo))}")
    if need_hi is not None and gap > float(need_hi) + 1e-7:
        problems.append(f"the gap is {_f(gap)} mm at {where}, more than {_f(float(need_hi))}")
    _verdict(ctx, who, problems, f"gap {_f(gap)} mm", warn)


@_record("check")
def _no_interference(ctx, bodies, tol=0.001, warn=False):
    """No two of these bodies (a list or a group) share material: parts of an assembly, or
    a print-in-place mechanism. tol: shared volume (mm³) small enough to ignore."""
    bs = ctx.bodies(bodies if isinstance(bodies, (list, tuple)) else [bodies])
    if len(bs) < 2:
        raise ValueError("no_interference: give two or more bodies")
    clashes = []
    for i in range(len(bs)):
        for j in range(i + 1, len(bs)):
            v = _overlap(bs[i].shape, bs[j].shape)
            if v > tol:
                clashes.append(f"{bs[i].id} and {bs[j].id} share {_f(v)} mm³")
    _verdict(ctx, f"no_interference({len(bs)} bodies)", clashes,
             "" if clashes else f"{len(bs) * (len(bs) - 1) // 2} pairs apart", warn)


# ===================================================================== printability
def _triangles(shape):
    """[(face, corners a, b, c, unit outward normals, areas)] from a print-quality mesh."""
    from .export import mesh_faces
    out = []
    for f, pos, _nrm, tris in mesh_faces(shape, tol=0.02):
        a, b, c = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
        cr = np.cross(b - a, c - a)
        ar = np.linalg.norm(cr, axis=1)
        ok = ar > 1e-12
        if ok.any():
            out.append((f, a[ok], b[ok], c[ok], cr[ok] / ar[ok, None], ar[ok] / 2))
    return out


def _spots(tris, samples):
    """Points spread evenly over the surface, about `samples` of them: [(face, point, normal,
    area it stands for)]. A flat face meshes into a few big triangles, so each triangle is
    split into k × k smaller ones and their centres are used."""
    total = sum(float(t[5].sum()) for t in tris)
    if total <= 0:
        return []
    spacing = math.sqrt(total / max(1, samples))
    out = []
    for f, A, B, C, N, AR in tris:
        for a, b, c, n, ar in zip(A, B, C, N, AR):
            longest = max(np.linalg.norm(b - a), np.linalg.norm(c - b), np.linalg.norm(a - c))
            k = max(1, min(40, math.ceil(longest / spacing)))
            uv = []
            for i in range(k):
                for j in range(k - i):
                    uv.append(((i + 1 / 3) / k, (j + 1 / 3) / k))
                    if i + j < k - 1:
                        uv.append(((i + 2 / 3) / k, (j + 2 / 3) / k))
            share = ar / (k * k)
            for u, v in uv:
                out.append((f, a + u * (b - a) + v * (c - a), n, share))
    if len(out) > samples * 2:           # (a mesh with many tiny triangles: thin it out evenly)
        step = math.ceil(len(out) / samples)
        out = [(f, p, n, ar * step) for f, p, n, ar in out[::step]]
    return out


def _by_face(b, hits: dict) -> str:
    worst = sorted(hits.items(), key=lambda kv: -kv[1])
    shown = ", ".join(f"{b.label_of(f) or '?'} ({_a(a)} mm²)" for f, a in worst[:5])
    return shown + (f" and {len(worst) - 5} more faces" if len(worst) > 5 else "")


def _on_surface():
    """(face, point, normal) -> the nearest point on the face's true surface and its outward
    normal there. A mesh triangle on a curved face is a chord, a little off the surface: inside
    the material on a rounded outside edge, in the air in a filleted inside corner, where a ray
    from it would find the surface itself a hair away and call the wall paper thin."""
    from OCP.BRep import BRep_Tool
    from OCP.GeomAPI import GeomAPI_ProjectPointOnSurf
    from OCP.gp import gp_Pnt
    surfaces = {}

    def exact(face, p, n):
        if topo.surface_kind(face) == "plane":
            return p, n
        surf = surfaces.get(id(face))           # (the same face objects come back, sample after sample)
        if surf is None:
            surf = surfaces[id(face)] = BRep_Tool.Surface_s(face)
        proj = GeomAPI_ProjectPointOnSurf(gp_Pnt(*map(float, p)), surf)
        if proj.NbPoints() == 0:
            return p, n
        u, v = proj.LowerDistanceParameters()
        q = topo.to_np(proj.NearestPoint())
        m = topo.face_normal_at(face, u, v)
        return (q, m) if float(np.dot(m, n)) > 0 else (q, -m)
    return exact


def _neighbours(shape):
    """(face a, face b) -> do they share an edge (and aren't the same face)?"""
    edges_of = topo.ShapeDict()
    for f in topo.faces(shape):
        es = topo.ShapeSet()
        for e in topo.edges(f):
            es.add(e)
        edges_of[f] = es
    memo = {}

    def test(a, b):
        if a.IsSame(b):
            return False
        key = (hash(a), hash(b))
        if key not in memo:
            eb = edges_of.get(b)
            memo[key] = eb is not None and any(eb.get(e) for e in topo.edges(a))
        return memo[key]
    return test


@_record("check")
def _min_wall(ctx, body, thickness, allow=0.5, samples=3000, warn=False):
    """Every wall of the body is at least `thickness` mm thick, measured straight through the
    material from points spread over its surface (up to `samples` of them). allow: thin area
    (mm²) small enough to ignore, such as where two chamfers meet in a sharp edge. A failure
    names the thinnest spot and the faces that are too thin."""
    from OCP.gp import gp_Dir, gp_Lin, gp_Pnt
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    if not thickness > 0:
        raise ValueError("min_wall: thickness must be positive")
    b = ctx.body(body)
    if not topo.solids(b.shape):
        raise ValueError(f"min_wall: {b.id} is not a solid")
    spots = _spots(_triangles(b.shape), int(samples))
    inter = IntCurvesFace_ShapeIntersector()
    inter.Load(b.shape, 1e-7)
    lo, hi = topo.bbox(b.shape)
    eps = max(1e-5, float(np.linalg.norm(hi - lo)) * 1e-7)
    thin, best = {}, None
    exact = _on_surface()
    neighbours = _neighbours(b.shape)
    for f, c, n, ar in spots:
        c, n = exact(f, c, n)
        start = c - eps * n
        inter.Perform(gp_Lin(gp_Pnt(*map(float, start)), gp_Dir(*map(float, -n))), 0.0, float(thickness))
        hits = [i for i in range(1, inter.NbPnt() + 1) if inter.WParameter(i) > eps]
        if not hits:
            continue
        i = min(hits, key=inter.WParameter)
        # a ray from near an edge that leaves through the face across that edge (the rim beside
        # a vase's inner wall) hasn't crossed a wall: the far side of a wall never borders the
        # face the ray started on (unless it is that same face, round a sphere or a tube)
        if neighbours(f, inter.Face(i)):
            continue
        t = inter.WParameter(i) + eps
        thin[f] = thin.get(f, 0.0) + ar
        if best is None or t < best[0]:
            best = (t, c, f)
    area = sum(thin.values())
    checked = len(spots)
    if best is not None and area > allow:
        t, c, f = best
        _verdict(ctx, f"min_wall({b.id}, {_f(thickness)})",
                 [f"thinnest wall is {_f(t)} mm, on {b.label_of(f) or '?'} at {_xyz(c)}; about "
                  f"{_a(area)} mm² is under {_f(thickness)} mm: {_by_face(b, thin)}"], "", warn)
        return
    note = f"{checked} spots checked, all at least {_f(thickness)} mm"
    if area:
        note += f" (apart from {_a(area)} mm², within allow={_f(allow)})"
    _verdict(ctx, f"min_wall({b.id}, {_f(thickness)})", [], note, warn)


@_record("check")
def _max_overhang(ctx, body, angle=45.0, max_area=1.0, warn=False):
    """No surface of the body, as it sits now (world Z up, printed from its lowest point), leans
    out more than `angle` degrees from vertical: those need support. max_area: overhanging area
    (mm²) small enough to ignore, such as the top of a small hole. Faces resting on the bed
    don't count. Turn the part with place_on_bed() before checking it."""
    if not 0 < angle < 90:
        raise ValueError("max_overhang: angle is in degrees from vertical, between 0 and 90")
    b = ctx.body(body)
    lo, _ = topo.bbox(b.shape)
    limit = math.sin(math.radians(angle))
    hits = {}
    for f, A, B, C, N, AR in _triangles(b.shape):
        on_bed = np.maximum(np.maximum(A[:, 2], B[:, 2]), C[:, 2]) < lo[2] + 0.01
        down = (-N[:, 2] > limit + 1e-9) & ~on_bed
        if down.any():
            hits[f] = float(AR[down].sum())
    area = sum(hits.values())
    who = f"max_overhang({b.id}, {_f(angle)}°)"
    if area > max_area:
        _verdict(ctx, who, [f"{_a(area)} mm² overhangs more than {_f(angle)}° (needs support): {_by_face(b, hits)}"],
                 "", warn)
        return
    _verdict(ctx, who, [], f"overhang {_a(area)} mm²" if area else "no overhang", warn)


expect, clearance, no_interference, min_wall, max_overhang = _expect, _clearance, _no_interference, _min_wall, _max_overhang
