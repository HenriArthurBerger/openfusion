"""Operations. Each public function records a Feature; the matching `_x`
function runs it against a Ctx during evaluation."""
from __future__ import annotations

import functools

import re

import numpy as np
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepFilletAPI import BRepFilletAPI_MakeChamfer, BRepFilletAPI_MakeFillet
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCP.collections import List_TopoDS_Shape
from OCP.gp import gp_Vec

from . import topo
from .body import (Body, Design, FaceName, NameError_, ROLES, heal_slivers, propagate_names, sort_key_local,
                   unify_faces)
from .document import Feature, caller_line, current_doc
from .geom import Frame, rotation_about, translation, unit
from .primitives import BUILDERS
from .refs import (FaceRef, FrameRef, GroupHandle, Handle, RefError, WorldRef)


def _record(kind: str):
    """Turn `_impl(ctx, ...)` into a public API function that records a Feature."""

    def deco(impl):
        name = impl.__name__.lstrip("_")

        @functools.wraps(impl)
        def api(*args, **kwargs):
            doc = current_doc()
            feat = doc.add(Feature(name, impl, args, kwargs, kind, caller_line()))
            if kind == "check":
                return None                 # a check reads the model and changes nothing
            if kind == "create":
                return Handle(feat)
            if kind == "group":
                return GroupHandle(feat, args[0] if args else kwargs["body"])
            target = kwargs.get("body") or (args[0] if args else kwargs.get("target") or kwargs.get("at"))
            if isinstance(target, (list, tuple)) and target:
                target = target[0]
            if isinstance(target, FrameRef) and target.owner() is not None:
                target = target.owner()
            if isinstance(target, FaceRef):
                target = target.handle
            if isinstance(target, Handle):
                return Handle(feat, target)
            return Handle(feat)

        api.__doc__ = impl.__doc__
        api.__name__ = name
        api.kind = kind
        return api

    return deco


def _role(role):
    if role not in ("solid", "reference"):
        raise ValueError("role must be 'solid' or 'reference' at creation")
    return role


def _creation_frame(ctx, at, spin, height=None, shift_y=0.0):
    """The frame a primitive is built in. A negative height turns the frame over
    (180 degrees about its X axis), so the primitive grows the other way, e.g. into
    the face it sits on. shift_y keeps a corner-based footprint where it was drawn."""
    fr = ctx.frame(at)
    fr = fr.spin(spin) if spin else fr
    if height is not None and height < 0:
        fr = Frame(fr.origin + shift_y * fr.y, fr.x, -fr.z)
    return fr


# ===================================================================== primitives
@_record("create")
def _box(ctx, length, width, height, origin="corner", at=None, spin=0.0, role="solid"):
    """Box in the frame `at` (default world origin). length = local X, width = Y, height = Z.
    origin: 'corner' (default), 'center' or 'center_xy'.
    A negative height builds the box the other way (its frame turned over), keeping the footprint."""
    shift = width if origin == "corner" else 0.0
    ctx.put(BUILDERS["box"](ctx.fid, _creation_frame(ctx, at, spin, height, shift), _role(role), length, width,
                            abs(height), origin))


@_record("create")
def _cylinder(ctx, r, h, at=None, spin=0.0, role="solid"):
    """Cylinder on the frame `at`; axis = its Z, angle 0 = its X (rotate with spin=).
    A negative h builds it the other way (its frame turned over), e.g. into a face to cut a hole."""
    ctx.put(BUILDERS["cylinder"](ctx.fid, _creation_frame(ctx, at, spin, h), _role(role), r, abs(h)))


@_record("create")
def _cone(ctx, r1, r2, h, at=None, spin=0.0, role="solid"):
    """Cone: r1 at the base (z=0), r2 at the top (z=h)."""
    ctx.put(BUILDERS["cone"](ctx.fid, _creation_frame(ctx, at, spin, h), _role(role), r1, r2, abs(h)))


@_record("create")
def _sphere(ctx, r, at=None, spin=0.0, role="solid"):
    """Sphere centered on `at`. Longitude 0 = its X, poles on its Z."""
    ctx.put(BUILDERS["sphere"](ctx.fid, _creation_frame(ctx, at, spin), _role(role), r))


@_record("create")
def _torus(ctx, R, r, at=None, spin=0.0, role="solid"):
    """Torus around the Z of `at`. theta = angle about Z from X; phi = angle around the tube."""
    ctx.put(BUILDERS["torus"](ctx.fid, _creation_frame(ctx, at, spin), _role(role), R, r))


@_record("create")
def _coil(ctx, R, turns, pitch, size, section="circle", hand="right", at=None, spin=0.0, role="solid", side="outside"):
    """Helical coil rising along Z, starting at angle 0. size = section diameter or side.
    Thread profiles: section='iso' (60 degree V), 'acme' (29 degree), 'trapezoidal' (metric Tr,
    30 degree) or 'buttress' (7/45 degree, the steep side up); size is then the thread's pitch
    (the profile is sized from it; usually the coil's pitch), and the thread stands on the
    cylinder of radius R: side='outside' for a thread on a shaft of radius R (join them),
    'inside' for a thread inside a hole of radius R (cut it from the hole's wall, or join it to
    a nut). Faces: 'start', 'end' and 'outer', 'inner', 'top', 'bottom' (square and threads)."""
    ctx.put(BUILDERS["coil"](ctx.fid, _creation_frame(ctx, at, spin, pitch), _role(role), R, turns, abs(pitch), size,
                             section, hand, side))


@_record("create")
def _gear(ctx, module, teeth, thickness, pressure_angle=20.0, backlash=0.0, bore=0.0, helix=0.0, herringbone=False,
          internal=False, rim=None, at=None, spin=0.0, role="solid"):
    """Involute spur gear on the frame `at`, its axis along Z, `thickness` thick; tooth 0 along X.
    module: tooth size (pitch diameter = module * teeth); gears mesh with the same module and
    pressure angle, their centres module * (teeth1 + teeth2) / 2 apart. backlash: play at the pitch
    circle in mm (0.1-0.2 for printed gears). bore: a hole through the middle (diameter).
    helix: helix angle in degrees for a helical gear (mesh a +angle gear with a -angle one);
    herringbone=True turns it back halfway (no side thrust). internal=True: a ring gear, teeth
    inside, rim = its outside diameter. Faces: '+Z', '-Z', 'teeth#k', 'bore' / 'rim'."""
    ctx.put(BUILDERS["gear"](ctx.fid, _creation_frame(ctx, at, spin), _role(role), module, teeth, thickness,
                             pressure_angle, backlash, bore, helix, herringbone, internal, rim))


@_record("create")
def _polygon(ctx, n, h, r=None, a=None, at=None, spin=0.0, role="solid"):
    """Regular n-sided prism. r = circumradius (v0 at angle 0) or a = apothem (s0 midpoint at angle 0)."""
    ctx.put(BUILDERS["polygon"](ctx.fid, _creation_frame(ctx, at, spin, h), _role(role), n, abs(h), r, a))


# ===================================================================== placement
def _owner_body(ctx, ref):
    if isinstance(ref, Handle):
        return ctx.body(ref)
    owner = ref.owner() if isinstance(ref, FrameRef) else None
    if owner is None:
        raise ValueError(f"{ref!r} does not belong to a body, so nothing can be moved")
    return ctx.body(owner)


@_record("modify")
def _place(ctx, source, onto=None, mode="mate", gap=0.0, angle=0.0, offset=(0.0, 0.0)):
    """Move the body owning `source` so that anchor lands on `onto`.

    mode 'mate'  : normals opposed (stack a part on a face)  [default]
    mode 'flush' : normals the same (tops level, tool sunk into a part)
    mode 'axis'  : same as flush; reads better for shafts in holes
    gap moves along the target normal, angle spins about it, offset shifts in its X/Y.
    Bodies passed instead of anchors use source '-Z' onto target '+Z'.
    """
    if isinstance(source, Handle):
        source = source.anchor("-Z")
    if isinstance(onto, Handle):
        onto = onto.anchor("+Z")
    body = _owner_body(ctx, source)
    if isinstance(onto, FrameRef) and onto.owner() is not None and onto.owner().body_id == body.id:
        raise ValueError("cannot place a body onto itself")
    if mode not in ("mate", "flush", "axis"):
        raise ValueError("mode must be 'mate', 'flush' or 'axis'")
    t = ctx.frame(onto, WorldRef("bed"))
    ox, oy = (list(offset) + [0.0, 0.0])[:2]
    t = t.offset(ox, oy, gap)
    if angle:
        t = t.spin(angle)
    want = Frame(t.origin, t.x, -t.z) if mode == "mate" else t
    have = ctx.frame(source)
    m = want.matrix() @ np.linalg.inv(have.matrix())
    ctx.put(body.moved(m, ctx.fid))


@_record("modify")
def _place_parts(ctx, body, at=None, spin=0.0):
    """Place a component: move every body it made (consumed tools too, so their design anchors
    come along) so that the component's origin lands on `at`, turned by `spin` about its Z."""
    fr = ctx.frame(at) if at is not None else Frame.world()
    if spin:
        fr = fr.spin(spin)
    m = fr.matrix()
    items = body if isinstance(body, (list, tuple)) else [body]
    ids = []
    for h in items:
        if isinstance(h, GroupHandle):
            ids += list(ctx.groups.get(h._feature.name, ()))
        elif h._feature.kind == "modify":
            ids.append(h._feature.name)          # (only if the step made a body of that name)
        else:
            ids.append(h.body_id)
    seen = set()
    for bid in ids:
        b = ctx.state.get(bid)
        if b is None or bid in ctx.tainted or bid in seen:
            continue
        seen.add(bid)
        ctx.put(b.moved(m, ctx.fid))


@_record("modify")
def _place_on_bed(ctx, body, face="-Z"):
    """Print orientation: put the named face's design anchor down on the bed at the origin."""
    b = ctx.body(body)
    src = b.anchor(face)
    t = WorldRef("bed").frame(ctx)
    want = Frame(t.origin, t.x, -t.z)
    m = want.matrix() @ np.linalg.inv(src.matrix())
    ctx.put(b.moved(m, ctx.fid))


def _move_impl(ctx, body, dx=0.0, dy=0.0, dz=0.0, rx=0.0, ry=0.0, rz=0.0, frame="local", along=None, pivot=None,
               to=None, point=None, copy=False):
    """Move bodies: rotate, then translate (like Fusion's Move).
    body: one body, or a list of them (they move together; the first one's axes and origin
    are the default axes, pivot and point). copy=True leaves the originals where they are and
    moves copies of them instead (the step's own bodies: move1, or move1, move1_1, ... for several).
    Axes: frame='local' (default) uses the (first) body's own axes, or the anchor `along`;
    frame='world' uses world X/Y/Z.
    rx, ry, rz: degrees about those axes through `pivot` (an anchor; default the body origin),
    applied X, then Y, then Z. dx, dy, dz: distance along those axes.
    Point to point: to= an anchor, snap point or (x, y, z); the body moves so `point`
    (an anchor; default the body origin) lands there. dx/dy/dz then add an offset."""
    items = list(body) if isinstance(body, (list, tuple)) else [body]
    bodies = []
    for it in items:
        if isinstance(it, GroupHandle):               # a pattern: all of it
            bodies += [ctx.state[i] for i in it.members(ctx)]
        else:
            bodies.append(ctx.body(it))
    if not bodies:
        raise ValueError("give the body (or bodies) to move")
    if len({b.id for b in bodies}) != len(bodies):
        raise ValueError("a body is in the list twice")
    b = bodies[0]
    if frame not in ("local", "world"):
        raise ValueError("frame must be 'local' or 'world'")
    f = (ctx.frame(along) if along is not None else b.frame) if frame == "local" else Frame.world()
    c = ctx.frame(pivot).origin if pivot is not None else b.frame.origin
    m = np.eye(4)
    for ang, ax in ((rx, f.x), (ry, f.y), (rz, f.z)):
        if ang:
            m = rotation_about(c, ax, float(ang)) @ m
    v = float(dx) * f.x + float(dy) * f.y + float(dz) * f.z
    if to is not None:
        target = np.asarray(to, float) if isinstance(to, (tuple, list)) else ctx.frame(to).origin
        src = ctx.frame(point).origin if point is not None else b.frame.origin
        src = (m @ np.append(src, 1.0))[:3]
        v = v + (target - src)
    tm = translation(v) @ m
    if not copy:
        for x in bodies:
            ctx.put(x.moved(tm, ctx.fid))
        return
    ids = []
    for k, x in enumerate(bodies):
        cid = ctx.fid if k == 0 else f"{ctx.fid}_{k}"
        ctx.put(x.renamed_copy(cid, ctx.fid).moved(tm, ctx.fid))
        ids.append(cid)
    ctx.groups[ctx.fid] = ids
    ctx.info["copies"] = ids


def _move(ctx, body, dx=0.0, dy=0.0, dz=0.0, rx=0.0, ry=0.0, rz=0.0, frame="local", along=None, pivot=None,
          to=None, point=None, copy=False):
    _move_impl(ctx, body, dx, dy, dz, rx, ry, rz, frame, along, pivot, to, point, copy)


_move.__doc__ = _move_impl.__doc__
_move_modify = _record("modify")(_move)
_move_create = _record("create")(_move)
_move_group = _record("group")(_move)


def move(body, dx=0.0, dy=0.0, dz=0.0, rx=0.0, ry=0.0, rz=0.0, frame="local", along=None, pivot=None,
         to=None, point=None, copy=False):
    kw = dict(dx=dx, dy=dy, dz=dz, rx=rx, ry=ry, rz=rz, frame=frame, along=along, pivot=pivot, to=to, point=point)
    if copy:
        kw["copy"] = True
    several = isinstance(body, (list, tuple)) and (len(body) > 1 or any(isinstance(x, GroupHandle) for x in body)) \
        or isinstance(body, GroupHandle)
    if not copy:
        # the handle is the (first) moved body, as for any change to a body
        return _move_modify(body=body, **kw)
    if several:
        rec = _move_group(body=body, **kw)
        return GroupHandle(rec._feature, Handle(rec._feature))
    return _move_create(body=body, **kw)


move.__doc__ = _move_impl.__doc__
move.kind = "modify"          # (a copy=True move makes bodies: the app asks its arguments)


@_record("modify")
def _rotate(ctx, body, angle, about=None, axis="Z", frame="local"):
    """Rotate a body by `angle` degrees (right-hand rule).
    about: an anchor; the rotation axis is its Z through its origin.
    Otherwise axis 'X'/'Y'/'Z' of the body frame (local, default) or world."""
    b = ctx.body(body)
    if about is not None:
        f = ctx.frame(about)
        m = rotation_about(f.origin, f.z, angle)
    else:
        f = b.frame if frame == "local" else Frame.world()
        d = {"X": f.x, "Y": f.y, "Z": f.z}[axis.upper()]
        m = rotation_about(f.origin, d, angle)
    ctx.put(b.moved(m, ctx.fid))


@_record("create")
def _copy(ctx, body):
    """Independent copy with the same names and anchors."""
    ctx.put(ctx.body(body).renamed_copy(ctx.fid, ctx.fid))


# ===================================================================== patterns / mirror / scale
def _count_step(spec, axis):
    if spec is None:
        return 1, 0.0
    if not isinstance(spec, (tuple, list)) or len(spec) != 2:
        raise ValueError(f"{axis} must be (count, spacing)")
    n, d = spec
    if int(n) != n or n < 1:
        raise ValueError(f"{axis} count must be a positive integer")
    return int(n), float(d)


def _is_line_ref(ref) -> bool:
    from .refs import EdgeBetweenRef, EdgeRef
    return isinstance(ref, (EdgeRef, EdgeBetweenRef, FaceRef))


def _sense(d, frame):
    """Give a direction its right-handed sense: it points the positive way of whichever
    axis of the owning body it most nearly follows (an edge parallel to the block's X
    points +X). Negative spacings and angles then flip it."""
    d = unit(np.asarray(d, float))
    dots = [float(np.dot(d, a)) for a in (frame.x, frame.y, frame.z)]
    k = max(range(3), key=lambda i: (round(abs(dots[i]), 6), -i))
    return d if dots[k] >= 0 else -d


def ref_line(ctx, ref, what="direction", normals=None):
    """(point, unit direction) from a straight edge, a circular edge (its axis) or a
    round face (its axis), with the sense given by _sense on the edge's own body.
    If `normals` is a list, the outward normals of the flat faces along the edge are added to it."""
    if isinstance(ref, FaceRef):
        body, faces = ref.resolve(ctx)
        ax = topo.surface_axis(faces[0])
        if ax is None:
            raise RefError(f"{what}: {ref!r} is flat; pick an edge, or a round face for its axis")
        pt, d = ax
    else:
        body, edges = ref.resolve(ctx)
        e = edges[0]
        kind = topo.edge_kind(e)
        if kind == "line":
            a, b = topo.edge_endpoints(e)
            pt, d = a, b - a
        elif kind == "circle":
            pt, _, d = topo.circle_center_radius(e)
        else:
            raise RefError(f"{what}: {ref!r} is curved; pick a straight edge or a circle")
        if normals is not None:
            for f in topo.edge_face_map(body.shape).get(e) or []:
                if topo.surface_kind(f) == "plane":
                    normals.append(topo.plane_normal(f))
    return np.asarray(pt, float), _sense(d, body.frame)


@_record("group")
def _pattern_rect(ctx, body, x=None, y=None, z=None, frame="local", along=None, y_along=None, z_along=None):
    """Rectangular pattern of a body. x/y/z = (count, spacing); negative spacing goes the other way.
    Directions follow the body's axes (default), the world (frame='world'), an anchor
    (along=anchor: its X/Y/Z), or edges of another body:
      along=edge     x runs along the edge; y is the right-hand perpendicular on the face the
                     edge borders that the seed sits on (y = face normal x edge), z = x cross y
      y_along=edge   y runs along this edge instead (need not be perpendicular)
      z_along=edge   z runs along this edge
    A straight edge points the positive way of the axis of its body it most nearly
    follows; a circular edge or round face gives its axis.
    Returns a group: pattern[0] is the seed, pattern[1..] the copies."""
    b = ctx.body(body)
    if frame not in ("local", "world"):
        raise ValueError("frame must be 'local' or 'world'")
    if along is not None and _is_line_ref(along):
        normals: list = []
        _, dx = ref_line(ctx, along, "along", normals)
        # "up" is the outward normal of the face the edge borders that the seed stands on
        # (the one most parallel to the seed's Z, whichever way the seed itself points)
        up = max(normals, key=lambda n: abs(float(np.dot(n, b.frame.z)))) if normals else b.frame.z
        up = up - np.dot(up, dx) * dx
        if np.linalg.norm(up) < 1e-6:          # runs along the edge: fall back to the seed's axes
            up = b.frame.z - np.dot(b.frame.z, dx) * dx
            if np.linalg.norm(up) < 1e-6:
                up = b.frame.x - np.dot(b.frame.x, dx) * dx
        dz = unit(up)
        dy = np.cross(dz, dx)
    else:
        f = ctx.frame(along) if along is not None else (b.frame if frame == "local" else Frame.world())
        dx, dy, dz = f.x, f.y, f.z
    if y_along is not None:
        _, dy = ref_line(ctx, y_along, "y_along")
        if np.linalg.norm(np.cross(dx, dy)) < 1e-6:
            raise ValueError("y_along runs parallel to the x direction; pick an edge that crosses it")
        if z_along is None:
            dz = unit(np.cross(dx, dy))
    if z_along is not None:
        _, dz = ref_line(ctx, z_along, "z_along")
    (nx, sx), (ny, sy), (nz, sz) = _count_step(x, "x"), _count_step(y, "y"), _count_step(z, "z")
    ctx.info = {"kind": "rect", "seed": b.id, "origin": [float(c) for c in b.frame.origin],
                "dirs": [{"d": [float(c) for c in d], "n": n, "s": sp}
                         for d, n, sp in ((dx, nx, sx), (dy, ny, sy), (dz, nz, sz))]}
    ids, k = [b.id], 0
    for i in range(nx):
        for j in range(ny):
            for l in range(nz):
                if i == j == l == 0:
                    continue
                k += 1
                v = i * sx * dx + j * sy * dy + l * sz * dz
                nb = b.renamed_copy(f"{ctx.fid}_{k}", ctx.fid).moved(translation(v), ctx.fid)
                ctx.put(nb)
                ids.append(nb.id)
    ctx.groups[ctx.fid] = ids


@_record("group")
def _pattern_circ(ctx, body, count, axis=None, angle=360.0):
    """Circular pattern. axis: an anchor (about its Z through its origin; default world Z),
    a straight edge (about that line), or a circular edge / round face (about its axis).
    Turns follow the right-hand rule about the axis; a negative angle turns the other way.
    angle=360 spreads count copies evenly; otherwise first to last span `angle`."""
    b = ctx.body(body)
    if int(count) != count or count < 2:
        raise ValueError("count must be an integer >= 2")
    count = int(count)
    if axis is not None and _is_line_ref(axis):
        origin, d = ref_line(ctx, axis, "axis")
    else:
        f = ctx.frame(axis, WorldRef("origin"))
        origin, d = f.origin, f.z
    full = abs(abs(angle) - 360.0) < 1e-9
    step = angle / count if full else angle / (count - 1)
    ctx.info = {"kind": "circ", "seed": b.id, "origin": [float(c) for c in origin], "axis": [float(c) for c in d],
                "angle": float(angle), "step": float(step), "seed_origin": [float(c) for c in b.frame.origin]}
    ids = [b.id]
    for k in range(1, count):
        m = rotation_about(origin, d, step * k)
        nb = b.renamed_copy(f"{ctx.fid}_{k}", ctx.fid).moved(m, ctx.fid)
        ctx.put(nb)
        ids.append(nb.id)
    ctx.groups[ctx.fid] = ids


@_record("create")
def _mirror(ctx, body, plane="YZ"):
    """Mirrored copy. plane: an anchor (its XY plane) or 'XY'/'XZ'/'YZ' world planes.
    The copy is named as if built from scratch: right-handed, X and Z names match the original."""
    b = ctx.body(body)
    p = ctx.frame(plane)
    ctx.put(b.mirrored_copy(ctx.fid, p, ctx.fid))


@_record("modify")
def _scale(ctx, body, factor, about=None):
    """Scale a body. factor: number, or (sx, sy, sz) along the body's own axes.
    about: anchor to scale around (default the body origin). Non-uniform scaling turns faces into B-splines."""
    b = ctx.body(body)
    s = np.array(factor if isinstance(factor, (tuple, list)) else (factor,) * 3, float)
    if np.any(s <= 0):
        raise ValueError("scale factors must be positive")
    c = b.frame.to_local(ctx.frame(about).origin) if about is not None else np.zeros(3)
    a = translation(c) @ np.diag([s[0], s[1], s[2], 1.0]) @ translation(-c)
    ctx.put(b.scaled_local(a, ctx.fid))


# ===================================================================== booleans
def _single_solid(shape):
    sols = topo.solids(shape)
    if len(sols) == 1:
        return sols[0], 1
    return shape, len(sols)


# Booleans treat geometry closer than this as touching (Fusion's modeller is similarly tolerant).
# It absorbs the tiny differences left by smoothed loft sections and healed fillet slivers;
# 0.0002 mm is far below anything a printer or a STEP consumer cares about.
FUZZY = 2e-4


# When the kernel gets a boolean wrong it usually does so silently: a pin whose shaft exactly
# fills a hole can "cut" nothing at all, with no error. So every boolean is checked against
# where its inputs are (points inside a cutter must be gone, inside a joined tool must be
# there), and if it's wrong it is tried again with the touching tolerance raised step by step
# (0.01 mm is still far below a printer's resolution). FUZZY_LADDER[0] is the normal value.
FUZZY_LADDER = (FUZZY, 2e-3, 1e-2, 3e-2)
CHECK_POINTS = 600
CHECK_SECONDS = 0.15


def _boolean_once(op, target, tools, fuzzy):
    algo = {"join": BRepAlgoAPI_Fuse, "cut": BRepAlgoAPI_Cut, "intersect": BRepAlgoAPI_Common}[op]()
    args, tls = List_TopoDS_Shape(), List_TopoDS_Shape()
    args.Append(target.shape)
    for t in tools:
        tls.Append(t.shape)
    algo.SetArguments(args)
    algo.SetTools(tls)
    algo.SetRunParallel(True)
    algo.SetFuzzyValue(fuzzy)
    # leave the inputs alone: by default the kernel edits them in place, which changes bodies
    # the engine has cached for other steps, and can blow a tolerance up to tens of millimetres
    algo.SetNonDestructive(True)
    algo.Build()
    return algo


def _classifier(shape):
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    return [BRepClass3d_SolidClassifier(s) for s in topo.solids(shape)]


def _state(cls, p):
    """1 inside, 0 outside, None on the boundary (no verdict)."""
    from OCP.TopAbs import TopAbs_IN, TopAbs_ON
    from OCP.gp import gp_Pnt
    g = gp_Pnt(*p)
    on = False
    for c in cls:
        c.Perform(g, 1e-7)
        st = c.State()
        if st == TopAbs_IN:
            return 1
        on = on or st == TopAbs_ON
    return None if on else 0


def _bbox(shape):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_Box()
    BRepBndLib.Add_s(shape, b)
    lo, hi = b.CornerMin(), b.CornerMax()
    return np.array([lo.X(), lo.Y(), lo.Z()]), np.array([hi.X(), hi.Y(), hi.Z()])


def boolean_mismatches(op, target_shape, tool_shapes, result_shape, n=CHECK_POINTS, budget=CHECK_SECONDS):
    """Sample points where the boolean changes things and count those the result has wrong
    (a point inside a cutter and the target that is still there, a point inside a joined tool
    that isn't). Returns (wrong, checked). The points are the same for the same inputs; the
    check stops early after `budget` seconds (the kernel's point test is slow on some faces)."""
    import time
    if op == "intersect":
        boxes = [_bbox(target_shape)]
    else:
        boxes = [_bbox(s) for s in tool_shapes]
        if op == "cut":
            tlo, thi = _bbox(target_shape)
            boxes = [(np.maximum(lo, tlo), np.minimum(hi, thi)) for lo, hi in boxes]
        boxes = [(lo, hi) for lo, hi in boxes if np.all(hi > lo)]
    if not boxes:
        return 0, 0
    tc, rc = _classifier(target_shape), _classifier(result_shape)
    kc = [_classifier(s) for s in tool_shapes]
    rng = np.random.default_rng(1234)
    per = max(1, n // len(boxes))
    pts = np.concatenate([rng.uniform(lo, hi, (per, 3)) for lo, hi in boxes])
    rng.shuffle(pts)
    wrong = checked = 0
    t0 = time.monotonic()
    for i, p in enumerate(pts):
        if i % 16 == 15 and time.monotonic() - t0 > budget:
            break
        ks = [_state(c, p) for c in kc]
        if None in ks:
            continue
        ink = any(ks)
        if op != "intersect" and not ink:
            continue
        if op == "join":
            expect = 1
        else:
            it = _state(tc, p)
            if not it:                      # outside the target (or on it): nothing to check
                continue
            expect = 0 if op == "cut" else (1 if ink else 0)
        got = _state(rc, p)
        if got is None:
            continue
        checked += 1
        wrong += got != expect
    return wrong, checked


def _surface_key(face):
    """(kind, numbers) for the analytic surfaces booleans trip over when two coincide."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane, GeomAbs_Cylinder, GeomAbs_Cone, GeomAbs_Sphere
    a = BRepAdaptor_Surface(face)
    t = a.GetType()
    def v(p):
        return np.array([p.X(), p.Y(), p.Z()])
    if t == GeomAbs_Plane:
        pl = a.Plane()
        return "plane", v(pl.Location()), v(pl.Axis().Direction()), 0.0
    if t == GeomAbs_Cylinder:
        c = a.Cylinder()
        return "cyl", v(c.Location()), v(c.Axis().Direction()), c.Radius()
    if t == GeomAbs_Cone:
        c = a.Cone()
        return "cone", v(c.Apex()), v(c.Axis().Direction()), c.SemiAngle()
    if t == GeomAbs_Sphere:
        c = a.Sphere()
        return "sphere", v(c.Location()), np.zeros(3), c.Radius()
    return None


def _same_surface(a, b, tol=1e-3):
    if a[0] != b[0]:
        return False
    kind, pa, da, ra = a
    _, pb, db, rb = b
    if abs(ra - rb) > (1e-6 if kind == "cone" else tol):
        return False
    if kind == "sphere":
        return float(np.linalg.norm(pa - pb)) < tol
    if abs(abs(float(da @ db)) - 1) > 1e-9:
        return False
    d = pb - pa
    if kind == "plane":
        return abs(float(d @ da)) < tol
    if kind == "cone":
        return float(np.linalg.norm(d)) < tol
    return float(np.linalg.norm(d - (d @ da) * da)) < tol            # cylinder: same axis line


def coincident_faces(target_shape, tool_shapes, tol=1e-3) -> bool:
    """Does a face of a tool lie on the same cylinder / cone / sphere as a face of the target,
    where the two faces overlap? That's where the kernel gets booleans wrong. (Faces on the
    same plane are everywhere, parts sitting on one base, and it handles those well.)"""
    tk = []
    for f in topo.faces(target_shape):
        k = _surface_key(f)
        if k and k[0] != "plane":
            tk.append((k, _bbox(f)))
    if not tk:
        return False
    for s in tool_shapes:
        for g in topo.faces(s):
            kg = _surface_key(g)
            if not kg or kg[0] == "plane":
                continue
            glo, ghi = _bbox(g)
            for kf, (flo, fhi) in tk:
                if np.all(flo <= ghi + tol) and np.all(glo <= fhi + tol) and _same_surface(kf, kg, tol):
                    return True
    return False


def _looks_wrong(wrong, checked):
    # (a point within the touching tolerance of a face can honestly go either way, but two of
    # them in one sample is vanishingly unlikely)
    return wrong >= 2 and wrong > 0.02 * checked


class _Checked:
    """The kernel's boolean (everything passes through to it) plus how it was checked."""

    def __init__(self, algo, fuzzy, suspect):
        self._algo, self.of_fuzzy, self.of_suspect = algo, fuzzy, suspect

    def __getattr__(self, name):
        return getattr(self._algo, name)


def _boolean(op, target, tools, fid):
    best = None
    try:
        risky = coincident_faces(target.shape, [t.shape for t in tools])
    except Exception:
        risky = True
    for fz in FUZZY_LADDER:
        algo = _boolean_once(op, target, tools, fz)
        if not algo.IsDone():
            continue
        if not risky:          # no faces on top of each other: the kernel is reliable here
            return _Checked(algo, fz, False)
        try:
            wrong, checked = boolean_mismatches(op, target.shape, [t.shape for t in tools], algo.Shape())
        except Exception:          # the check itself must never break a working boolean
            wrong, checked = 0, 0
        algo = _Checked(algo, fz, _looks_wrong(wrong, checked))
        if not algo.of_suspect:
            return algo
        if best is None or wrong < best[0]:
            best = (wrong, algo)
    if best is None:
        raise RuntimeError(f"{op} failed in the geometry kernel")
    return best[1]


@_record("modify")
def _combine(ctx, target, tools, op="join", keep_tools=False):
    """Join, cut or intersect `tools` into `target`. The target keeps its identity and names.
    keep_tools: False (default) = tools are Removed (their design anchors stay usable),
    True = tools stay as solids, 'reference' = tools become reference bodies."""
    if op not in ("join", "cut", "intersect"):
        raise ValueError("op must be 'join', 'cut' or 'intersect'")
    t = ctx.body(target)
    tl = [x for x in ctx.bodies(tools) if x.id != t.id]
    if not tl:
        raise ValueError("no tool bodies")
    algo = _boolean(op, t, tl, ctx.fid)
    _report_boolean(ctx, op, algo)
    shape, nsol = _single_solid(algo.Shape())
    if nsol == 0:
        raise RuntimeError(f"{op} produced no solid (do the bodies overlap?)")
    if nsol > 1:
        ctx.warn(f"result has {nsol} separate solids")
    v0, v1 = topo.volume(t.shape), topo.volume(shape)
    if op == "cut" and abs(v0 - v1) < 1e-9 * max(1.0, v0):
        ctx.warn("the tools do not overlap the target, nothing was removed "
                 "(face anchors point outward: use .flipped() to grow a cutter into a face)")
    if op == "join" and abs(v1 - v0 - sum(topo.volume(x.shape) for x in tl)) < 1e-9 * max(1.0, v1) and nsol > 1:
        ctx.warn("the tools do not touch the target")
    inputs = list(t.face_names) + [fn for x in tl for fn in x.face_names]
    names = propagate_names(algo, inputs, shape, t.frame, t.id, own=len(t.face_names))
    if nsol == 1:
        shape, names = unify_faces(shape, names, t.frame, t.id)
    ctx.put(t.evolve(shape=shape, face_names=names, touched_by=ctx.fid))
    for x in tl:
        if keep_tools is True:
            continue
        role = "reference" if keep_tools == "reference" else "removed"
        ctx.put(x.evolve(role=role, touched_by=ctx.fid))


def _report_boolean(ctx, op, algo):
    word = {"join": "join", "cut": "cut", "intersect": "intersection"}[op]
    if getattr(algo, "of_suspect", False):
        ctx.warn(f"the geometry kernel couldn't do this {word} correctly (faces that exactly coincide, "
                 "such as a pin exactly filling a hole, are the usual cause): check the result, or make "
                 "the tool a hair bigger or smaller.")
    elif getattr(algo, "of_fuzzy", FUZZY) != FUZZY:
        ctx.info["boolean_tolerance"] = algo.of_fuzzy     # (redone with a looser touching tolerance)


def _boolean_op(op):
    def impl(ctx, target, tools, keep_tools=False):
        _combine.__wrapped__(ctx, target, tools, op=op, keep_tools=keep_tools)
    impl.__name__ = "_" + op
    impl.__doc__ = {"cut": "Subtract tools from target (see combine).",
                    "intersect": "Keep only the volume shared with the tools (see combine).",
                    "join": "Add tools to target (see combine)."}[op]
    return _record("modify")(impl)


cut, intersect, join = _boolean_op("cut"), _boolean_op("intersect"), _boolean_op("join")
combine = _combine


# ===================================================================== fillet / chamfer / extrude
def _edges_tolerant(ctx, b, items):
    """Resolve edges; an edge whose two faces still exist but no longer meet was already
    rounded by an earlier fillet chain: report it and skip it instead of failing."""
    from .body import split_edge_name
    from .refs import EdgeRef
    if not isinstance(items, (list, tuple)):
        items = [items]
    out, skipped = [], []
    for it in items:
        name = it if isinstance(it, str) else (it.name if isinstance(it, EdgeRef) else None)
        try:
            es = ctx.edges(b, [it])
        except RefError:
            if name is None:
                raise
            try:
                fa, fb = split_edge_name(name)
            except NameError_:
                raise RefError(f'{b.id}.edge("{name}") not found')
            if b.faces_named(fa) and b.faces_named(fb):
                skipped.append(name)
                continue
            raise
        out += [e for e in es if not any(e.IsSame(x) for x in out)]
    return out, skipped


# When two roundings meet exactly (a 1 mm wall with r=0.5 on both edges), the face between them
# shrinks to zero height, which a B-rep cannot hold. Retrying a hair smaller leaves an invisible
# sliver instead: 0.00001 mm, far below any printer's resolution.
EXACT_FIT = 1e-5


def _shrink(r):
    return float(r) - min(EXACT_FIT, float(r) * 1e-3)


def _make_fillet(shape, pairs):
    for attempt in (0, 1):
        mk = BRepFilletAPI_MakeFillet(shape)
        for e, r in pairs:
            mk.Add(float(r) if attempt == 0 else _shrink(r), e)
        try:
            mk.Build()
            if mk.IsDone() and topo.is_valid(mk.Shape()):
                return mk
        except Exception:
            pass
    return None


def _plain(label):
    """An edge name without its ~k: the faces a fillet makes along two edges between the same
    faces are that fillet's pieces #0, #1 (as they always were), not two different names."""
    return re.sub(r"~\d+$", "", label)


def _chain_gen(mk, picked, labels, owner, fid, body=None):
    """A fillet follows smooth chains: rounding one edge rounds the edges that continue it
    smoothly. Every face it makes is named after the edge it rounds, picked or not
    ("fillet1(+X+Z)"), and the corners along the chain after the feature."""
    out, chain_edges = [], []
    try:
        efmap = topo.edge_face_map(body.shape) if body is not None else None
        for ic in range(1, mk.NbContours() + 1):
            es = [mk.Edge(ic, ie) for ie in range(1, mk.NbEdges(ic) + 1)]
            chain_edges += es
            name = next((labels[k] for k, p in enumerate(picked) if any(p.IsSame(e) for e in es)), None)
            if name is None:
                continue
            for e in es:
                if not any(p.IsSame(e) for p in picked):
                    own = _plain(body.edge_label(e, efmap)) if body is not None else _plain(name)
                    out.append((e, owner, f"{fid}({own})"))
    except Exception:
        pass
    return out + _corner_gen(list(picked) + chain_edges, owner, fid)


def _corner_gen(edges, owner, fid):
    """Where rounded edges meet, the kernel makes corner patches from the vertices: they are
    "<feature>(corner)" (pieces #0, #1... by position), not anonymous "new" faces."""
    out, seen = [], topo.ShapeDict()
    for e in edges:
        for v in topo.vertices(e):
            if seen.get(v) is None:
                seen[v] = True
                out.append((v, owner, f"{fid}(corner)"))
    return out


@_record("modify")
def _fillet(ctx, body, edges, r):
    """Round edges with radius r. edges: edge refs or names such as '+X+Z', 'rim+Z',
    or body.edges() for every edge. Smoothly continuing edges are rounded with them.
    Fillets can be added in any order: if OCCT cannot add this one on top of earlier
    fillets on the same body, they are rebuilt together as one combined fillet."""
    if not r > 0:
        raise ValueError("fillet radius must be positive")
    b = ctx.body(body)
    es, skipped = _edges_tolerant(ctx, b, edges)
    for s in skipped:
        ctx.warn(f'edge "{s}" was already rounded by an earlier fillet (fillets follow smooth chains); skipped')
    if not es:
        ctx.warn("nothing left to round")
        return
    efmap = topo.edge_face_map(b.shape)
    labels = [b.edge_label(e, efmap) for e in es]
    prior = b.rounds if (b.rounds is not None and b.rounds[1] is b.shape) else None
    base, items = (prior[0], prior[2]) if prior else (b, ())
    record = tuple(items) + tuple((lbl, r, ctx.fid) for lbl in labels)
    mk = _make_fillet(b.shape, [(e, r) for e in es])
    if mk is not None:
        gen = [(e, b.id, f"{ctx.fid}({_plain(lbl)})", f"{ctx.fid}({b.legacy_edge_label(e, efmap)})")
               for e, lbl in zip(es, labels)] + _chain_gen(mk, es, labels, b.id, ctx.fid, b)
        shape, _ = _single_solid(mk.Shape())
        names = propagate_names(mk, list(b.face_names), shape, b.frame, b.id, gen)
    else:
        # rebuild every consecutive fillet on this body as one operation on the body before them
        allitems = list(items) + [(lbl, r, ctx.fid) for lbl in labels]
        pairs, gen, ok = [], [], prior is not None
        for lbl, rad, fid in allitems if ok else []:
            be = base.edges_named(lbl) if "(" not in lbl else []
            if not be:
                ok = False
                break
            for e in be:
                pairs.append((e, rad))
                gen.append((e, base.id, f"{fid}({_plain(lbl)})", f"{fid}({base.legacy_edge_label(e)})"))
        mk = _make_fillet(base.shape, pairs) if ok else None
        if mk is not None:
            for lbl, rad, fid in allitems:
                be = base.edges_named(lbl)
                gen += _chain_gen(mk, be, [lbl] * len(be), base.id, fid, base)
        if mk is None:
            shown = ", ".join(labels[:6]) + ("…" if len(labels) > 6 else "")
            raise RuntimeError(f"fillet r={r} failed on {shown}: the radius is probably too large for an adjacent "
                               "face, or these edges meet a rounded corner that was made in a different way "
                               "(then try rounding all the edges in one fillet step).")
        shape, _ = _single_solid(mk.Shape())
        names = propagate_names(mk, list(base.face_names), shape, base.frame, base.id, gen)
    if not topo.is_valid(shape):
        raise RuntimeError(f"fillet r={r} produced a broken solid: the radius is too large for these edges "
                           "(it must be smaller than the faces it rounds)")
    shape, names = heal_slivers(shape, names, b.frame, b.id)
    ctx.put(b.evolve(shape=shape, face_names=names, rounds=(base, shape, record), touched_by=ctx.fid))


@_record("modify")
def _chamfer(ctx, body, edges, d, d2=None):
    """Bevel edges by distance d (or d along the first face and d2 along the second)."""
    b = ctx.body(body)
    es, skipped = _edges_tolerant(ctx, b, edges)
    for s in skipped:
        ctx.warn(f'edge "{s}" was already bevelled or rounded by an earlier step; skipped')
    if not es:
        ctx.warn("nothing left to chamfer")
        return
    efmap = topo.edge_face_map(b.shape)
    mk, ok = None, False
    for attempt in (0, 1):
        dd = float(d) if attempt == 0 else _shrink(d)
        dd2 = None if d2 is None else (float(d2) if attempt == 0 else _shrink(d2))
        mk = BRepFilletAPI_MakeChamfer(b.shape)
        for e in es:
            if dd2 is None:
                mk.Add(dd, e)
            else:
                mk.Add(dd, dd2, e, efmap[e][0])
        try:
            mk.Build()
            ok = mk.IsDone() and topo.is_valid(mk.Shape())
        except Exception:
            ok = False
        if ok:
            break
    if not ok:
        raise RuntimeError(f"chamfer d={d} failed; the distance may be too large")
    gen = [(e, b.id, f"{ctx.fid}({_plain(b.edge_label(e, efmap))})", f"{ctx.fid}({b.legacy_edge_label(e, efmap)})")
           for e in es] + _corner_gen(es, b.id, ctx.fid)
    shape, _ = _single_solid(mk.Shape())
    if not topo.is_valid(shape):
        raise RuntimeError(f"chamfer d={d} produced a broken solid: the distance is too large for these edges")
    names = propagate_names(mk, list(b.face_names), shape, b.frame, b.id, gen)
    shape, names = heal_slivers(shape, names, b.frame, b.id)
    ctx.put(b.evolve(shape=shape, face_names=names, touched_by=ctx.fid))


class FixedDesign(Design):
    kind = "extrude"

    def __init__(self, frames: dict):
        self.frames = frames

    def names(self):
        return ["origin"] + list(self.frames)

    def get(self, name, params):
        if name == "origin":
            return Frame.world()
        if name in self.frames:
            return self.frames[name]
        raise NameError_(f"no design anchor '{name}'")


@_record("modify")
def _extrude(ctx, face, distance, op="join", target=None, symmetric=False):
    """Extrude a face along its outward normal. Negative distance goes inward.
    op 'join' (default) adds to the body, 'cut' removes, 'new' makes a separate body named after this feature.
    A sketch or text (or one region, sketch1.face("...")) extrudes along its Z into `target`
    (default: the body it was drawn on; with none, a new body); a negative distance pushes it
    into that body and cuts (engraves); the sketch itself means its 'profile' (the outline with
    its holes). symmetric=True goes distance/2 each way.
    op='cut' goes into the body whichever way the face or sketch faces (the distance is how deep);
    a sketch on no body (an origin plane) cuts every solid it reaches, unless target= says which.
    New faces: '<feature>.end' (cap), '<feature>.start', '<feature>.side(<edge or sketch curve>)'."""
    from .refs import Handle
    if op not in ("join", "cut", "new"):
        raise ValueError("op must be 'join', 'cut' or 'new'")
    if distance == 0:
        raise ValueError("distance must not be zero")
    if isinstance(face, Handle):
        b = ctx.body(face, allow_removed=True)
        if b.kind != "profile":
            raise TypeError("extrude needs a face, e.g. plate.face('+Z'), or a sketch")
        faces = b.faces_named("profile") or topo.faces(b.shape)
        if not faces:
            raise ValueError(f"{b.id} has no closed region to extrude")
    elif isinstance(face, FaceRef):
        b, faces = face.resolve(ctx)
    else:
        raise TypeError("extrude needs a face, e.g. plate.face('+Z'), or a sketch")
    sheet = b.kind == "profile"
    curve_of = topo.ShapeDict()
    if sheet:
        for e, n in dict(b.params).get("edges", ()):
            curve_of[e] = n
        tgt = target if target is not None else dict(b.params).get("owner")
        if op == "join" and distance < 0 and tgt is not None:
            op = "cut"                   # pushed into the body under it: engrave, like a face pushed in
        if tgt is None and op == "join":
            op = "new"                   # nothing to join to: a body of its own
    efmap = topo.edge_face_map(b.shape)

    def make_prisms(d):
        out = []
        for f in faces:
            if sheet:
                n = np.asarray(b.frame.z, float)
            else:
                n = topo.plane_normal(f) if topo.surface_kind(f) == "plane" else None
            if n is None:
                raise ValueError("extrude currently needs a planar face")
            base = f
            if symmetric:
                from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
                from OCP.gp import gp_Trsf
                tr = gp_Trsf()
                tr.SetTranslation(gp_Vec(*(-n * d / 2)))
                base = BRepBuilderAPI_Transform(f, tr, True).Shape()
            mk = BRepPrimAPI_MakePrism(base, gp_Vec(*(n * d)))
            mk.Build()
            p = mk.Shape()
            nm = []
            last, first = mk.LastShape(), mk.FirstShape()
            for pf in topo.faces(p):
                if pf.IsSame(last):
                    nm.append((pf, FaceName(ctx.fid, "end")))
                elif pf.IsSame(first):
                    nm.append((pf, FaceName(ctx.fid, "start")))
            src_edges = topo.edges(base)
            for e0, e in zip(topo.edges(f), src_edges):
                lbl = curve_of.get(e0) if sheet else b.edge_label(e0, efmap)
                for g in mk.Generated(e):
                    for pf in topo.faces(p):
                        if pf.IsSame(g):
                            nm.append((pf, FaceName(ctx.fid, f"side({lbl or 'edge'})")))
            out.append((p, tuple(nm), f))
        return out, n

    def boolean_into(target, op_, prisms):
        """The target with the prisms joined or cut, and how much volume changed."""
        tools = [Body(id=f"{ctx.fid}#tool{i}", shape=p, frame=b.frame, face_names=nm, design=Design())
                 for i, (p, nm, _) in enumerate(prisms)]
        algo = _boolean(op_, target, tools, ctx.fid)
        _report_boolean(ctx, op_, algo)
        shape, nsol = _single_solid(algo.Shape())
        if nsol == 0:
            raise RuntimeError(f"extrude {op_} left no solid" if sheet else "extrude removed the whole body")
        inputs = list(target.face_names) + [fn for t in tools for fn in t.face_names]
        names = propagate_names(algo, inputs, shape, target.frame, target.id, own=len(target.face_names))
        if nsol == 1:
            shape, names = unify_faces(shape, names, target.frame, target.id)
        return target.evolve(shape=shape, face_names=names, touched_by=ctx.fid), nsol, abs(topo.volume(shape) - topo.volume(target.shape))

    def cut_either_way(targets):
        """A cut goes into the part whichever way the face or sketch faces (like Fusion): the
        distance as given, or the other way if that cuts nothing. [(new body, solids)] for the
        bodies it changed."""
        for sign in (1.0, -1.0):
            prisms, _ = make_prisms(sign * float(distance))
            done = []
            for t in targets:
                nb, nsol, dv = boolean_into(t, "cut", prisms)
                if dv > 1e-9 * max(1.0, abs(topo.volume(t.shape))):
                    done.append((nb, nsol))
            if done:
                if sign < 0:
                    ctx.info["cut_direction"] = "flipped into the part"
                return done
        return []

    d = float(distance)
    if sheet:
        if op == "cut":
            if tgt is not None:
                targets = [ctx.body(tgt)]
            else:
                # a sketch on an origin plane (no body under it): cut every solid it reaches
                from .export import FLAT_KINDS
                targets = [x for x in ctx.state.values() if x.role == "solid" and x.kind not in FLAT_KINDS]
            changed = 0
            for nb, nsol in cut_either_way(targets):
                if nsol > 1:
                    ctx.warn(f"{nb.id}: result has {nsol} separate solids")
                ctx.put(nb)
                changed += 1
            if not changed:
                raise ValueError("the cut doesn't reach " + (f"'{targets[0].id}'" if tgt is not None else "any body")
                                 + " either way: move the sketch, or give a longer distance")
            return
        prisms, n = make_prisms(d)
        fr0 = topo.face_area_centroid(faces[0])
        if op == "new":
            shape = prisms[0][0] if len(prisms) == 1 else _union_all([p for p, _, _ in prisms])
            names = [x for _, nm, _ in prisms for x in nm]
            start = Frame.make(fr0[1] - (n * d / 2 if symmetric else 0), b.frame.x, b.frame.z)
            design = FixedDesign({"start": Frame.make((0, 0, 0), (1, 0, 0), (0, 0, -1)),
                                  "end": Frame.make((0, 0, d))})
            ctx.put(Body(id=ctx.fid, shape=shape, frame=start, face_names=tuple(names), design=design,
                         kind="extrude", history=(ctx.fid,)))
            return
        nb, nsol, _ = boolean_into(ctx.body(tgt), op, prisms)
        if nsol > 1:
            ctx.warn(f"result has {nsol} separate solids")
        ctx.put(nb)
        return
    if op == "new":
        prisms, n = make_prisms(d)
        fr0 = topo.face_area_centroid(faces[0])
        n0 = topo.plane_normal(faces[0])
        start = Frame.make(fr0[1], b.anchor("origin").x, n0)
        shape = prisms[0][0] if len(prisms) == 1 else topo.compound([p for p, _, _ in prisms])
        names = [x for _, nm, _ in prisms for x in nm]
        design = FixedDesign({"start": Frame.make((0, 0, 0), (1, 0, 0), (0, 0, -1)) if distance > 0 else Frame.world(),
                              "end": Frame.make((0, 0, distance)) if distance > 0 else Frame.make((0, 0, distance), (1, 0, 0), (0, 0, -1))})
        nb = Body(id=ctx.fid, shape=shape, frame=start, face_names=tuple(names), design=design, kind="extrude",
                  history=(ctx.fid,))
        ctx.put(nb)
        return
    if op == "cut":
        done = cut_either_way([b])
        if not done:
            raise ValueError("the cut removes nothing either way")
        nb = done[0][0]
    else:
        prisms, _ = make_prisms(d)
        nb, nsol, _ = boolean_into(b, "cut" if distance < 0 else "join", prisms)
    ctx.put(nb)


def _union_all(shapes):
    if len(shapes) == 1:
        return shapes[0]
    fu = BRepAlgoAPI_Fuse()
    a, t = List_TopoDS_Shape(), List_TopoDS_Shape()
    a.Append(shapes[0])
    for x in shapes[1:]:
        t.Append(x)
    fu.SetArguments(a)
    fu.SetTools(t)
    fu.SetFuzzyValue(FUZZY)
    fu.SetNonDestructive(True)
    fu.Build()
    return _single_solid(fu.Shape())[0] if fu.IsDone() else topo.compound(shapes)


@_record("create")
def _split(ctx, body, plane="XY"):
    """Split a body with a plane (an anchor's XY plane, or 'XY'/'XZ'/'YZ').
    The body keeps the material behind the plane (opposite its normal); the material in
    front becomes a new body named after this feature. Cut faces are named '<feature>.cut'."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Splitter
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.gp import gp_Ax3, gp_Dir, gp_Pln, gp_Pnt
    b = ctx.body(body)
    p = ctx.frame(plane)
    lo, hi = topo.bbox(b.shape)
    size = float(np.linalg.norm(hi - lo)) * 2 + 10
    pln = gp_Pln(gp_Ax3(gp_Pnt(*p.origin), gp_Dir(*p.z), gp_Dir(*p.x)))
    tool = BRepBuilderAPI_MakeFace(pln, -size, size, -size, size).Face()
    sp = BRepAlgoAPI_Splitter()
    args, tls = List_TopoDS_Shape(), List_TopoDS_Shape()
    args.Append(b.shape)
    tls.Append(tool)
    sp.SetArguments(args)
    sp.SetTools(tls)
    sp.SetNonDestructive(True)          # the body may be cached for other steps
    sp.Build()
    if not sp.IsDone():
        raise RuntimeError("split failed in the geometry kernel")
    res = sp.Shape()
    sols = topo.solids(res)
    back, front = [], []
    for s in sols:
        c = topo.center_of_mass(s)
        (front if float((c - p.origin) @ p.z) > 0 else back).append(s)
    if not back or not front:
        raise ValueError("the plane does not cut through the body")
    names = propagate_names(sp, list(b.face_names) + [(tool, FaceName(ctx.fid, "cut"))], res, b.frame, b.id,
                            own=len(b.face_names))

    def side(solids, owner):
        shape = solids[0] if len(solids) == 1 else topo.compound(solids)
        fs = topo.ShapeSet()
        for s in solids:
            for f in topo.faces(s):
                fs.add(f)
        mine = [(f, n) for f, n in names if f in fs]
        groups = {}
        for f, n in mine:
            groups.setdefault((n.origin, n.name), []).append(f)
        out = []
        for (origin, nm), faces_ in groups.items():
            if len(faces_) == 1:
                out.append((faces_[0], FaceName(origin, nm)))
            else:
                faces_.sort(key=lambda f: sort_key_local(b.frame, topo.face_area_centroid(f)[1]))
                out += [(f, FaceName(origin, nm, i)) for i, f in enumerate(faces_)]
        return shape, tuple(out)

    shape_b, names_b = side(back, b.id)
    shape_f, names_f = side(front, ctx.fid)
    ctx.put(b.evolve(shape=shape_b, face_names=names_b, touched_by=ctx.fid))
    ctx.put(Body(id=ctx.fid, shape=shape_f, frame=b.frame, face_names=names_f, design=b.design, kind=b.kind,
                 role=b.role, local_ops=b.local_ops, custom=b.custom, mirrored=b.mirrored, params=b.params,
                 history=(ctx.fid,)))


# ===================================================================== anchors / roles
@_record("modify")
def _set_anchor(ctx, body, name, at):
    """Define or redefine a named anchor on `body` from this step on.
    `at` is any anchor or point; use .offset(), .spin(), .flipped() on it to adjust."""
    if not isinstance(name, str) or not name:
        raise ValueError("anchor name must be a non-empty string")
    b = ctx.body(body)
    ctx.put(b.with_custom_anchor(name, ctx.frame(at), ctx.fid))


@_record("modify")
def _set_role(ctx, body, role):
    """'solid', 'reference' (ghost: snappable, never in booleans or exports unless named) or 'removed'."""
    if role not in ROLES:
        raise ValueError(f"role must be one of {', '.join(ROLES)}")
    b = ctx.body(body, allow_removed=True)
    ctx.put(b.evolve(role=role, touched_by=ctx.fid))


@_record("modify")
def _remove(ctx, body):
    """The body ends here. Earlier features are unaffected; its design anchors stay usable."""
    b = ctx.body(body)
    ctx.put(b.evolve(role="removed", touched_by=ctx.fid))


# public names
box, cylinder, cone, sphere, torus, coil, polygon, gear = _box, _cylinder, _cone, _sphere, _torus, _coil, _polygon, _gear
place, place_on_bed, rotate, copy = _place, _place_on_bed, _rotate, _copy     # (move is above: it can copy)
pattern_rect, pattern_circ, mirror, scale = _pattern_rect, _pattern_circ, _mirror, _scale
fillet, chamfer, extrude, split = _fillet, _chamfer, _extrude, _split
set_anchor, set_role, remove = _set_anchor, _set_role, _remove

# profile-based features live in features.py (they build on the helpers above)
from .features import draft, loft, profile, revolve, shell, sweep  # noqa: E402,F401  (public names)

from .sketch import sketch  # noqa: E402,F401  (constrained sketches)

from .holes import hole, thread  # noqa: E402,F401  (holes and threads)
from .text import text  # noqa: E402,F401  (lettering)
from .construct import axis, plane  # noqa: E402,F401  (construction planes and axes)
from .importer import import_file  # noqa: E402,F401  (STEP, STL, 3MF)
