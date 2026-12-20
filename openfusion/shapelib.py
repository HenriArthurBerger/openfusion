"""The shape library: ready-made parametric shapes, sized by one main dimension.

    s = shapes.star(d=40)                  # the rest follows from d: h, points=5, inner=0.5
    b = shapes.bottle(h=180, d=60)         # give more sizes to pin them down
    k = shapes.keyhole(d=8, at=plate.face("+Z").anchor(), h=-3)   # into a face, to cut

Every shape sits centred on its anchor (`at=`, default the world origin), its base on that
plane, growing up local Z (a negative h grows it the other way, into a face); `spin=` turns
it about Z. The sizes it was built with, the ones worked out as well as the ones given, are
in the body's parameters (`openfusion inspect` lists them). Faces are named after the parts
of the shape ("tip0_a", "neck", "slope") and each shape has design anchors for its features.

Adding a shape is one function here: it takes the sizes, checks them, and returns a Spec:
labelled outlines and how to make a solid of them (extrude, revolve or loft) plus anchors.
The builder at the bottom turns that into a named body; the registry makes it
`shapes.<name>` in scripts, the app and the operation reference.
"""
from __future__ import annotations

import difflib
import inspect
import math
from dataclasses import dataclass, field

import numpy as np

from OCP.TopAbs import TopAbs_FACE

from .body import Design, FaceName, NameError_, _iter_list
from .geom import Frame

# ===================================================================== outlines
# A loop is a closed list of segments, each ("line", label, p, q), ("arc", label, p, mid, q)
# (a circular arc from p through mid to q) or ("circle", label, centre, r) on its own.


class Loop:
    """A closed outline drawn segment by segment: Loop(start).line("a", p).arc("b", mid, q).close("c")."""

    def __init__(self, start):
        self.start = self.at = (float(start[0]), float(start[1]))
        self.segs = []

    def line(self, label, p):
        p = (float(p[0]), float(p[1]))
        if math.dist(p, self.at) > 1e-9:
            self.segs.append(("line", label, self.at, p))
        self.at = p
        return self

    def arc(self, label, mid, p):
        p, mid = (float(p[0]), float(p[1])), (float(mid[0]), float(mid[1]))
        self.segs.append(("arc", label, self.at, mid, p))
        self.at = p
        return self

    def close(self, label):
        return self.line(label, self.start)

    @staticmethod
    def circle(label, centre, r):
        lp = Loop(centre)
        lp.segs = [("circle", label, (float(centre[0]), float(centre[1])), float(r))]
        return lp

    @staticmethod
    def polygon(labels, pts):
        lp = Loop(pts[0])
        for lab, p in zip(labels, list(pts[1:]) + [pts[0]]):
            lp.line(lab, p)
        return lp


@dataclass
class Spec:
    """What a shape is: built by `build`, with its outlines, anchors and the sizes used.
      extrude: loops[0] is the outline, the rest holes, on the plane `plane` ("XY": up Z from
               z=0; "XZ": the outline's y is Z, extruded across Y centred on the origin), height h
      revolve: loops[0] in the (radius, z) half plane, turned once round Z; segments lying on the
               axis make no face
      loft:    sections [(z, Loop or None)] bottom to top, ruled; None with apex=(x, y, z) ends
               it at a point. Every loop has the same number of segments, matched in order."""
    build: str
    loops: list = field(default_factory=list)
    h: float = 0.0
    plane: str = "XY"
    sections: list = field(default_factory=list)
    apex: tuple | None = None
    caps: tuple = ("-Z", "+Z")
    anchors: dict = field(default_factory=dict)       # name -> (origin, x, z)
    values: dict = field(default_factory=dict)
    mirror: dict = field(default_factory=dict)        # names that swap in a mirrored copy


def need(cond, msg):
    if not cond:
        raise ValueError(msg)


def positive(**kw):
    for k, v in kw.items():
        need(v is not None and v > 0, f"{k} must be more than 0 (got {v})")


def _std_anchors(h, extra=None):
    """center, +Z (top, normal up) and -Z (bottom, normal down) of a shape h tall."""
    a = {"center": ((0, 0, h / 2), (1, 0, 0), (0, 0, 1)),
         "+Z": ((0, 0, h), (1, 0, 0), (0, 0, 1)),
         "-Z": ((0, 0, 0), (1, 0, 0), (0, 0, -1))}
    a.update(extra or {})
    return a


def _side(p, n, z):
    """An anchor on a side wall: at (p, z), Z along the outward normal n (in XY), Y up."""
    n = np.array([n[0], n[1], 0.0]) / math.hypot(n[0], n[1])
    return ((p[0], p[1], z), tuple(np.cross((0, 0, 1), n)), tuple(n))


# ===================================================================== catalogue
_SHAPES: dict = {}


def shape(fn):
    """Make a Spec function a library shape: shapes.<name>(...) in scripts."""
    _SHAPES[fn.__name__] = fn
    return fn


# ------------------------------------------------------------------ outlines (extruded)
@shape
def star(d, h=None, points=5, inner=0.5):
    """A star: `points` tips on a circle of diameter d (tip 0 on +X), the valleys at inner × the
    tips' radius. h: thickness (default d / 10). Faces: tip{i}_a and tip{i}_b (the sides before
    and after tip i, counterclockwise), +Z, -Z. Anchors: tip{i}, valley{i} (mid-height), center, +Z, -Z."""
    positive(d=d)
    h = d / 10 if h is None else h
    positive(h=h)
    need(int(points) == points and points >= 3, "points must be a whole number, 3 or more")
    need(0.05 <= inner < 1, "inner is the valleys' radius over the tips': between 0.05 and 1")
    n, R = int(points), d / 2
    r = R * inner
    tip = lambda i: (R * math.cos(2 * math.pi * i / n), R * math.sin(2 * math.pi * i / n))
    val = lambda i: (r * math.cos(2 * math.pi * (i + 0.5) / n), r * math.sin(2 * math.pi * (i + 0.5) / n))
    lp = Loop(val(n - 1))
    for i in range(n):
        lp.line(f"tip{i}_a", tip(i)).line(f"tip{i}_b", val(i))
    anchors = {}
    for i in range(n):
        t, v = tip(i), val(i)
        anchors[f"tip{i}"] = _side(t, t, h / 2)
        anchors[f"valley{i}"] = _side(v, v, h / 2)
    mirror = {}
    for i in range(n):
        mirror[f"tip{i}_a"] = f"tip{(n - i) % n}_b"
        mirror[f"tip{i}_b"] = f"tip{(n - i) % n}_a"
        mirror[f"tip{i}"] = f"tip{(n - i) % n}"
        mirror[f"valley{i}"] = f"valley{(n - i - 1) % n}"
    return Spec("extrude", [lp], h=h, anchors=_std_anchors(h, anchors), mirror=mirror,
                values=dict(d=d, h=h, points=n, inner=inner))


@shape
def slot(length, w=None, h=None):
    """A slot (stadium): `length` end to end along X, w wide (default length × 0.3), round ends;
    h thick (default w / 2). Faces: +Y, -Y (the flat sides), end+X, end-X, +Z, -Z.
    Anchors: end+X, end-X (the ends' centres, on +Z), +Y, -Y (mid-height), center, +Z, -Z."""
    positive(length=length)
    w = length * 0.3 if w is None else w
    h = w / 2 if h is None else h
    positive(w=w, h=h)
    need(w < length, f"w ({w}) must be less than length ({length}); a round end needs room")
    c, r = length / 2 - w / 2, w / 2
    lp = (Loop((-c, -r)).line("-Y", (c, -r)).arc("end+X", (c + r, 0), (c, r))
          .line("+Y", (-c, r)).arc("end-X", (-c - r, 0), (-c, -r)))
    a = {"end+X": ((c, 0, h), (1, 0, 0), (0, 0, 1)), "end-X": ((-c, 0, h), (1, 0, 0), (0, 0, 1)),
         "+Y": _side((0, r), (0, 1), h / 2), "-Y": _side((0, -r), (0, -1), h / 2)}
    return Spec("extrude", [lp], h=h, anchors=_std_anchors(h, a), values=dict(length=length, w=w, h=h))


@shape
def rounded_rect(length, width=None, h=None, r=None):
    """A plate with rounded corners: length along X, width along Y (default length × 0.6), h thick
    (default the smaller side / 5), corner radius r (default the smaller side × 0.15; 0 for sharp).
    Faces: +X -X +Y -Y, the corners +X+Y +X-Y -X+Y -X-Y, +Z, -Z.
    Anchors: +X -X +Y -Y (mid-height), the corners' centres +X+Y... (on +Z), center, +Z, -Z."""
    positive(length=length)
    width = length * 0.6 if width is None else width
    positive(width=width)
    small = min(length, width)
    h = small / 5 if h is None else h
    r = small * 0.15 if r is None else r
    positive(h=h)
    need(0 <= r < small / 2, f"r must be at least 0 and less than half the smaller side ({small / 2}); "
                             "for fully round ends use shapes.slot")
    x, y = length / 2, width / 2
    k = r * (1 - math.sqrt(0.5))
    if r > 0:
        lp = (Loop((-x + r, -y)).line("-Y", (x - r, -y)).arc("+X-Y", (x - k, -y + k), (x, -y + r))
              .line("+X", (x, y - r)).arc("+X+Y", (x - k, y - k), (x - r, y))
              .line("+Y", (-x + r, y)).arc("-X+Y", (-x + k, y - k), (-x, y - r))
              .line("-X", (-x, -y + r)).arc("-X-Y", (-x + k, -y + k), (-x + r, -y)))
    else:
        lp = Loop.polygon(["-Y", "+X", "+Y", "-X"], [(-x, -y), (x, -y), (x, y), (-x, y)])
    a = {"+X": _side((x, 0), (1, 0), h / 2), "-X": _side((-x, 0), (-1, 0), h / 2),
         "+Y": _side((0, y), (0, 1), h / 2), "-Y": _side((0, -y), (0, -1), h / 2)}
    for sx in (1, -1):
        for sy in (1, -1):
            a[f"{'+' if sx > 0 else '-'}X{'+' if sy > 0 else '-'}Y"] = \
                ((sx * (x - r), sy * (y - r), h), (1, 0, 0), (0, 0, 1))
    return Spec("extrude", [lp], h=h, anchors=_std_anchors(h, a), values=dict(length=length, width=width, h=h, r=r))


@shape
def keyhole(d, h=None, slot_w=None, slot_len=None):
    """A keyhole: a round head of diameter d centred on the anchor, and a slot slot_w wide (default
    d / 2) running slot_len (default d) down -Y from the head's centre to its round end. h: depth
    (default d / 2); a keyhole hanger is cut into a part: h=-3 at a face's anchor. Faces: head,
    +X and -X (the slot's sides), end, +Z, -Z. Anchors: head (its centre, on +Z), end (the slot
    end's centre, on +Z), center, +Z, -Z."""
    positive(d=d)
    slot_w = d / 2 if slot_w is None else slot_w
    slot_len = d if slot_len is None else slot_len
    h = d / 2 if h is None else h
    positive(slot_w=slot_w, slot_len=slot_len, h=h)
    need(slot_w < d, f"slot_w ({slot_w}) must be less than the head's diameter ({d})")
    R, s = d / 2, slot_w / 2
    need(slot_len > math.sqrt(R * R - s * s), "slot_len must reach past the head's edge")
    yj = -math.sqrt(R * R - s * s)
    lp = (Loop((s, yj)).arc("head", (0, R), (-s, yj)).line("-X", (-s, -slot_len))
          .arc("end", (0, -slot_len - s), (s, -slot_len)).close("+X"))
    a = {"head": ((0, 0, h), (1, 0, 0), (0, 0, 1)), "end": ((0, -slot_len, h), (1, 0, 0), (0, 0, 1))}
    return Spec("extrude", [lp], h=h, anchors=_std_anchors(h, a), values=dict(d=d, h=h, slot_w=slot_w, slot_len=slot_len))


@shape
def cross(size, arm=None, h=None):
    """A plus sign: `size` across, arms arm wide (default size / 3), h thick (default size / 10).
    Faces: +X -X +Y -Y (the arms' ends); the arms' sides +X_side+Y, +X_side-Y, -X_side+Y,
    -X_side-Y, +Y_side+X, +Y_side-X, -Y_side+X, -Y_side-X; +Z, -Z. Anchors: +X -X +Y -Y (the ends, mid-height), center, +Z, -Z."""
    positive(size=size)
    arm = size / 3 if arm is None else arm
    h = size / 10 if h is None else h
    positive(arm=arm, h=h)
    need(arm < size, f"arm ({arm}) must be less than size ({size})")
    L, a = size / 2, arm / 2
    pts = [(L, -a), (L, a), (a, a), (a, L), (-a, L), (-a, a), (-L, a), (-L, -a), (-a, -a), (-a, -L), (a, -L), (a, -a)]
    labels = ["+X", "+X_side+Y", "+Y_side+X", "+Y", "+Y_side-X", "-X_side+Y", "-X", "-X_side-Y",
              "-Y_side-X", "-Y", "-Y_side+X", "+X_side-Y"]
    an = {"+X": _side((L, 0), (1, 0), h / 2), "-X": _side((-L, 0), (-1, 0), h / 2),
          "+Y": _side((0, L), (0, 1), h / 2), "-Y": _side((0, -L), (0, -1), h / 2)}
    return Spec("extrude", [Loop.polygon(labels, pts)], h=h, anchors=_std_anchors(h, an), values=dict(size=size, arm=arm, h=h))


# ------------------------------------------------------------------ structural sections
@shape
def angle(leg, length=None, t=None, leg2=None):
    """An L-shaped angle section, extruded `length` up Z (default leg × 4): one leg along +X, the
    other (leg2, default leg) along +Y, both t thick (default leg / 8), the outside corner on the
    anchor. Faces: -Y and -X (the outsides), inner_x and inner_y (the insides of the X and Y legs),
    +X and +Y (the legs' ends), +Z, -Z. Anchors: corner (the outside corner, mid-length; Z along
    the length), center, +Z, -Z."""
    positive(leg=leg)
    leg2 = leg if leg2 is None else leg2
    length = leg * 4 if length is None else length
    t = leg / 8 if t is None else t
    positive(leg2=leg2, length=length, t=t)
    need(t < min(leg, leg2), f"t ({t}) must be less than the legs ({min(leg, leg2)})")
    lp = Loop.polygon(["-Y", "+X", "inner_x", "inner_y", "+Y", "-X"],
                      [(0, 0), (leg, 0), (leg, t), (t, t), (t, leg2), (0, leg2)])
    a = _std_anchors(length, {"corner": ((0, 0, length / 2), (1, 0, 0), (0, 0, 1))})
    a["center"] = ((leg / 2, leg2 / 2, length / 2), (1, 0, 0), (0, 0, 1))
    return Spec("extrude", [lp], h=length, anchors=a, values=dict(leg=leg, length=length, t=t, leg2=leg2))


@shape
def channel(width, height=None, length=None, t=None):
    """A U-channel, extruded `length` up Z (default width × 4): width across X, flanges height
    tall along +Y (default width / 2), walls t thick (default width / 10), opening toward +Y,
    centred on X with the web's outside on the anchor. Faces: -Y (the web's outside), inner (its
    inside), -X and +X (the flanges' outsides), inner-X and inner+X (their insides), tip-X and
    tip+X (the flanges' ends), +Z, -Z. Anchors: center, +Z, -Z, web (the web's outside, mid-length)."""
    positive(width=width)
    height = width / 2 if height is None else height
    length = width * 4 if length is None else length
    t = width / 10 if t is None else t
    positive(height=height, length=length, t=t)
    need(2 * t < width and t < height, f"t ({t}) must be less than half the width and less than the height")
    x = width / 2
    lp = Loop.polygon(["-Y", "+X", "tip+X", "inner+X", "inner", "inner-X", "tip-X", "-X"],
                      [(-x, 0), (x, 0), (x, height), (x - t, height), (x - t, t), (-x + t, t), (-x + t, height), (-x, height)])
    a = _std_anchors(length, {"web": _side((0, 0), (0, -1), length / 2)})
    return Spec("extrude", [lp], h=length, anchors=a, values=dict(width=width, height=height, length=length, t=t))


@shape
def i_beam(height, width=None, length=None, t=None, web=None):
    """An I-beam section, extruded `length` up Z (default height × 4), centred on the anchor:
    height along Y, flanges width across X (default height × 0.6) and t thick (default height /
    10), the web `web` thick (default t × 0.7). Faces: +Y and -Y (the flanges' outsides), +Y+X,
    +Y-X, -Y+X, -Y-X (the flanges' edges), under+Y+X, under+Y-X, over-Y+X, over-Y-X (the
    flanges' insides), +X and -X (the web's sides), +Z, -Z. Anchors: +Y, -Y (mid-length), center, +Z, -Z."""
    positive(height=height)
    width = height * 0.6 if width is None else width
    length = height * 4 if length is None else length
    t = height / 10 if t is None else t
    web = t * 0.7 if web is None else web
    positive(width=width, length=length, t=t, web=web)
    need(2 * t < height, f"t ({t}) must be less than half the height")
    need(web < width, f"web ({web}) must be less than the width ({width})")
    x, y, w = width / 2, height / 2, web / 2
    pts = [(-x, -y), (x, -y), (x, -y + t), (w, -y + t), (w, y - t), (x, y - t), (x, y), (-x, y), (-x, y - t),
           (-w, y - t), (-w, -y + t), (-x, -y + t)]
    labels = ["-Y", "-Y+X", "over-Y+X", "+X", "under+Y+X", "+Y+X", "+Y", "+Y-X", "under+Y-X", "-X", "over-Y-X", "-Y-X"]
    a = _std_anchors(length, {"+Y": _side((0, y), (0, 1), length / 2), "-Y": _side((0, -y), (0, -1), length / 2)})
    return Spec("extrude", [Loop.polygon(labels, pts)], h=length, anchors=a,
                values=dict(height=height, width=width, length=length, t=t, web=web))


@shape
def tube(d, length=None, wall=None):
    """A round tube up Z: outside diameter d, `length` long (default d × 3), wall thick (default
    d / 10). Faces: outer, inner, +Z, -Z. Anchors: center, +Z, -Z, outer (on the outside,
    mid-length, on +X)."""
    positive(d=d)
    length = d * 3 if length is None else length
    wall = d / 10 if wall is None else wall
    positive(length=length, wall=wall)
    need(wall < d / 2, f"wall ({wall}) must be less than the radius ({d / 2})")
    a = _std_anchors(length, {"outer": _side((d / 2, 0), (1, 0), length / 2)})
    return Spec("extrude", [Loop.circle("outer", (0, 0), d / 2), Loop.circle("inner", (0, 0), d / 2 - wall)],
                h=length, anchors=a, values=dict(d=d, length=length, wall=wall))


# ------------------------------------------------------------------ revolved
@shape
def capsule(d, length=None):
    """A capsule (pill) up Z: diameter d, `length` from end to end (default d × 2, at least d),
    round ends. Faces: side, cap+Z, cap-Z. Anchors: center, +Z and -Z (the tips), side (on +X,
    mid-length)."""
    positive(d=d)
    length = d * 2 if length is None else length
    need(length >= d, f"length ({length}) must be at least d ({d})")
    R = d / 2
    k = R * math.sqrt(0.5)
    lp = Loop((0, 0)).arc("cap-Z", (k, R - k), (R, R))
    lp.line("side", (R, length - R)).arc("cap+Z", (k, length - R + k), (0, length)).close("axis")
    a = _std_anchors(length, {"side": _side((R, 0), (1, 0), length / 2)})
    return Spec("revolve", [lp], anchors=a, values=dict(d=d, length=length))


@shape
def dome(d, h=None):
    """A dome: a round base of diameter d, rising h (default d / 2, a half sphere; less for a
    flatter cap). Faces: surface, -Z. Anchors: center (on the base), +Z (the top), -Z."""
    positive(d=d)
    h = d / 2 if h is None else h
    positive(h=h)
    need(h <= d / 2 + 1e-9, f"h ({h}) can be at most half the diameter ({d / 2}): a dome is part of a sphere")
    r = d / 2
    Rs = (r * r + h * h) / (2 * h)
    zc = h - Rs
    a_top, a_base = math.pi / 2, math.atan2(-zc, r)
    am = (a_top + a_base) / 2
    lp = Loop((0, 0)).line("-Z", (r, 0)).arc("surface", (Rs * math.cos(am), zc + Rs * math.sin(am)), (0, h)).close("axis")
    a = _std_anchors(h)
    a["center"] = ((0, 0, 0), (1, 0, 0), (0, 0, 1))
    return Spec("revolve", [lp], anchors=a, values=dict(d=d, h=h))


@shape
def bottle(h, d=None, neck_d=None, neck_h=None, shoulder=None):
    """A solid bottle up Z (shell it to hollow it): h tall, body diameter d (default h × 0.35),
    a neck neck_d across (default d × 0.35) and neck_h tall (default h × 0.15), joined by a
    conical shoulder `shoulder` tall (default d × 0.4). Faces: -Z (the bottom), body, shoulder,
    neck, +Z (the mouth). Anchors: center, +Z (the mouth's centre), -Z, neck (where the neck
    starts, on the axis), shoulder (where the shoulder starts, on the axis)."""
    positive(h=h)
    d = h * 0.35 if d is None else d
    neck_d = d * 0.35 if neck_d is None else neck_d
    neck_h = h * 0.15 if neck_h is None else neck_h
    shoulder = d * 0.4 if shoulder is None else shoulder
    positive(d=d, neck_d=neck_d, neck_h=neck_h, shoulder=shoulder)
    need(neck_d < d, f"neck_d ({neck_d}) must be less than d ({d})")
    zs = h - neck_h - shoulder
    need(zs > 0, f"neck_h + shoulder ({neck_h + shoulder}) must be less than h ({h})")
    lp = (Loop((0, 0)).line("-Z", (d / 2, 0)).line("body", (d / 2, zs)).line("shoulder", (neck_d / 2, zs + shoulder))
          .line("neck", (neck_d / 2, h)).line("+Z", (0, h)).close("axis"))
    a = _std_anchors(h, {"neck": ((0, 0, zs + shoulder), (1, 0, 0), (0, 0, 1)),
                         "shoulder": ((0, 0, zs), (1, 0, 0), (0, 0, 1))})
    return Spec("revolve", [lp], anchors=a, values=dict(h=h, d=d, neck_d=neck_d, neck_h=neck_h, shoulder=shoulder))


# ------------------------------------------------------------------ tapered
@shape
def pyramid(base, h=None, sides=4, top=0.0):
    """A pyramid on a regular base: `sides` sides, base across the flats (for 4 sides, the base's
    side), h tall (default base × 0.65). top: the top's size as a fraction of the base (0 for a
    point; 0.5 for a frustum half the size). Side s0 faces +X, numbered counterclockwise.
    Faces: s{i}, -Z (and +Z when top > 0). Anchors: center, +Z (the top), -Z, s{i} (each side's
    middle, normal out)."""
    positive(base=base)
    h = base * 0.65 if h is None else h
    positive(h=h)
    need(int(sides) == sides and sides >= 3, "sides must be a whole number, 3 or more")
    need(0 <= top < 1, "top is a fraction of the base: at least 0 and less than 1")
    n = int(sides)
    R = base / 2 / math.cos(math.pi / n)
    ang = [2 * math.pi * (i - 0.5) / n for i in range(n)]
    ring = lambda s: [(s * R * math.cos(a), s * R * math.sin(a)) for a in ang]
    labels = [f"s{i}" for i in range(n)]
    secs = [(0.0, Loop.polygon(labels, ring(1.0)))]
    secs.append((h, Loop.polygon(labels, ring(top))) if top > 0 else (h, None))
    a = _std_anchors(h)
    ap = base / 2
    for i in range(n):
        th = 2 * math.pi * i / n
        rad = (ap * (1 + top) / 2) * np.array([math.cos(th), math.sin(th)])
        slope = math.atan2(ap * (1 - top), h)
        nrm = (math.cos(th) * math.cos(slope), math.sin(th) * math.cos(slope), math.sin(slope))
        a[f"s{i}"] = ((rad[0], rad[1], h / 2), (-math.sin(th), math.cos(th), 0), nrm)
    mirror = {f"s{i}": f"s{(n - i) % n}" for i in range(n)}
    return Spec("loft", sections=secs, apex=None if top > 0 else (0, 0, h), caps=("-Z", "+Z"),
                anchors=a, mirror=mirror, values=dict(base=base, h=h, sides=n, top=top))


@shape
def wedge(length, width=None, h=None):
    """A wedge (a ramp or door stop): `length` along X, rising from nothing at -X to h (default
    length × 0.3) at +X, width across Y (default length / 2), centred on the anchor. Faces: -Z,
    +X (the tall end), slope, -Y, +Y. Anchors: center, -Z, +X (the tall end's middle), slope (the
    slope's middle, normal out)."""
    positive(length=length)
    width = length / 2 if width is None else width
    h = length * 0.3 if h is None else h
    positive(width=width, h=h)
    x = length / 2
    lp = Loop.polygon(["-Z", "+X", "slope"], [(-x, 0), (x, 0), (x, h)])
    s = math.hypot(length, h)
    a = {"center": ((0, 0, h / 3), (1, 0, 0), (0, 0, 1)), "-Z": ((0, 0, 0), (1, 0, 0), (0, 0, -1)),
         "+X": ((x, 0, h / 2), (0, 1, 0), (1, 0, 0)),
         "slope": ((0, 0, h / 2), (length / s, 0, h / s), (-h / s, 0, length / s))}
    return Spec("extrude", [lp], h=width, plane="XZ", caps=("-Y", "+Y"), anchors=a,
                values=dict(length=length, width=width, h=h))


# ===================================================================== building
class ShapeDesign(Design):
    """Design anchors of a library shape, in its own frame."""

    def __init__(self, kind, anchors, mirror):
        self.kind = kind
        self.frames = {n: Frame.make(*v) for n, v in anchors.items()}
        self.swap = dict(mirror)

    def names(self):
        return ["origin"] + list(self.frames)

    def get(self, name, params):
        if name == "origin":
            return Frame.world()
        if name in self.frames:
            return self.frames[name]
        raise NameError_(f"{self.kind} has no anchor '{name}'")

    def mirror_name(self, name):
        if name in self.swap:
            return self.swap[name]
        return super().mirror_name(name)


def _to3(spec, p):
    """A point of an outline in the shape's frame."""
    if spec.build == "revolve" or spec.plane == "XZ":
        return (float(p[0]), 0.0, float(p[1]))
    return (float(p[0]), float(p[1]), 0.0)


def _edges(spec, loop, z=0.0):
    """[(edge, label)] of a loop, lifted to height z (lofts)."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.GC import GC_MakeArcOfCircle
    from OCP.gp import gp_Ax2, gp_Circ, gp_Dir, gp_Pnt
    P = lambda q: gp_Pnt(*np.add(_to3(spec, q), (0, 0, z)))
    out = []
    for seg in loop.segs:
        kind, label = seg[0], seg[1]
        if kind == "line":
            e = BRepBuilderAPI_MakeEdge(P(seg[2]), P(seg[3])).Edge()
        elif kind == "arc":
            mk = GC_MakeArcOfCircle(P(seg[2]), P(seg[3]), P(seg[4]))
            if not mk.IsDone():
                raise ValueError(f"segment '{label}': its three points are in a line")
            e = BRepBuilderAPI_MakeEdge(mk.Value()).Edge()
        else:
            c, r = seg[2], seg[3]
            normal = (0, -1, 0) if spec.plane == "XZ" else (0, 0, 1)
            e = BRepBuilderAPI_MakeEdge(gp_Circ(gp_Ax2(P(c), gp_Dir(*normal)), r)).Edge()
        out.append((e, label))
    return out


def _wire(pairs):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeWire
    mk = BRepBuilderAPI_MakeWire()
    for e, _ in pairs:
        mk.Add(e)
    if not mk.IsDone():
        raise ValueError("the outline doesn't close")
    return mk.Wire()


def _face(spec, loops):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.BRepLib import BRepLib
    pairs = [_edges(spec, lp) for lp in loops]
    mk = BRepBuilderAPI_MakeFace(_wire(pairs[0]), True)
    for ps in pairs[1:]:
        w = _wire(ps)
        mk.Add(w)
    if not mk.IsDone():
        raise ValueError("the outline doesn't make a flat face")
    face = mk.Face()
    from OCP.ShapeFix import ShapeFix_Face
    fix = ShapeFix_Face(face)
    fix.FixOrientation()          # holes run the other way round from the outline
    fix.Perform()
    face = fix.Face()
    BRepLib.BuildCurves3d_s(face)
    return face, [p for ps in pairs for p in ps]


def _seg_point(seg):
    """A point on a segment, away from its ends (where it meets its neighbours)."""
    if seg[0] == "line":
        return ((seg[2][0] + seg[3][0]) / 2, (seg[2][1] + seg[3][1]) / 2)
    if seg[0] == "arc":
        return seg[3]
    return (seg[2][0] + seg[3], seg[2][1])


def _name_faces(shape, marks, done, fid):
    """Name each face not named yet after the segment that made it: the face a point of that
    segment (marks: [(label, point)], away from the segment's ends) lies on."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.gp import gp_Pnt
    from . import topo
    lo, hi = topo.bbox(shape)
    tol = max(1e-7, float(np.linalg.norm(hi - lo)) * 1e-7)
    names = []
    free = [f for f in topo.faces(shape) if done.get(f) is None]
    for label, p in marks:
        if label == "axis":
            continue
        v = BRepBuilderAPI_MakeVertex(gp_Pnt(*map(float, p))).Vertex()
        for f in free:
            if done.get(f) is not None:
                continue
            flo, fhi = topo.bbox(f)
            if np.any(np.asarray(p) < flo - tol * 10) or np.any(np.asarray(p) > fhi + tol * 10):
                continue
            d = BRepExtrema_DistShapeShape(v, f)
            if d.IsDone() and d.Value() < tol * 10:
                done[f] = label
                names.append((f, FaceName(fid, label)))
    return names


def _marks(spec, loops, z=0.0, y=0.0):
    return [(seg[1], np.add(_to3(spec, _seg_point(seg)), (0, y, z))) for lp in loops for seg in lp.segs]


def build(fid, frame, role, kind, spec: Spec):
    """A named body from a shape's Spec, in the frame `frame`."""
    from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism, BRepPrimAPI_MakeRevol
    from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec
    from . import topo
    from .primitives import _finish
    done = topo.ShapeDict()
    names = []

    def caps(pairs):
        for g, cap in pairs:
            if g is None or g.IsNull():
                continue
            for f in topo.faces(g):
                if done.get(f) is None:
                    done[f] = cap
                    names.append((f, FaceName(fid, cap)))

    if spec.build == "extrude":
        face, _ = _face(spec, spec.loops)
        shift = 0.0
        if spec.plane == "XZ":           # across Y, centred on the origin
            from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
            t = gp_Trsf()
            shift = -spec.h / 2
            t.SetTranslation(gp_Vec(0, shift, 0))
            face = topo._face(BRepBuilderAPI_Transform(face, t, True).Shape())
        mk = BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, spec.h) if spec.plane == "XY" else gp_Vec(0, spec.h, 0))
        shape = mk.Shape()
        caps([(mk.FirstShape(), spec.caps[0]), (mk.LastShape(), spec.caps[1])])
        marks = _marks(spec, spec.loops, y=shift)
    elif spec.build == "revolve":
        face, _ = _face(spec, spec.loops)
        shape = BRepPrimAPI_MakeRevol(face, gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 2 * math.pi).Shape()
        marks = _marks(spec, spec.loops)
    elif spec.build == "loft":
        ts = BRepOffsetAPI_ThruSections(True, True, 1e-6)
        marks = None
        for z, lp in spec.sections:
            if lp is None:
                from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
                ts.AddVertex(BRepBuilderAPI_MakeVertex(gp_Pnt(*map(float, spec.apex))).Vertex())
                continue
            ts.AddWire(_wire(_edges(spec, lp, z)))
            marks = marks or _marks(spec, [lp], z=z)
        ts.CheckCompatibility(False)
        ts.Build()
        if not ts.IsDone():
            raise RuntimeError(f"{kind}: could not loft these sections")
        shape = ts.Shape()
        caps([(ts.FirstShape(), spec.caps[0]), (ts.LastShape(), spec.caps[1])])
    else:
        raise ValueError(f"unknown way to build a shape: {spec.build}")
    sols = topo.solids(shape)
    if len(sols) != 1 or not topo.is_valid(sols[0]):
        raise RuntimeError(f"shapes.{kind} with these sizes doesn't make a sound solid; "
                           f"sizes: {', '.join(f'{k}={v:g}' for k, v in spec.values.items())}")
    shape = sols[0]
    names = [(f, n) for f, n in names if any(f.IsSame(g) for g in topo.faces(shape))]
    names += _name_faces(shape, marks, done, fid)
    for f in topo.faces(shape):          # anything not swept from a segment (none, normally)
        if done.get(f) is None:
            names.append((f, FaceName(fid, "face")))
    return _finish(fid, shape, names, ShapeDesign(kind, spec.anchors, spec.mirror), kind, frame, role, spec.values)


# ===================================================================== in scripts
def _make_op(name, fn):
    from .ops import _creation_frame, _record, _role
    sig = inspect.signature(fn)
    extra = [inspect.Parameter(k, inspect.Parameter.KEYWORD_ONLY, default=v)
             for k, v in (("at", None), ("spin", 0.0), ("role", "solid"))]
    params = [inspect.Parameter("ctx", inspect.Parameter.POSITIONAL_OR_KEYWORD)] + list(sig.parameters.values()) + extra

    names = list(sig.parameters)
    hi = names.index("h") if "h" in names else None

    def impl(ctx, *args, at=None, spin=0.0, role="solid", **kw):
        # a negative h grows the shape the other way (its frame turned over), into a face
        args, flip = list(args), False
        if hi is not None and hi < len(args) and isinstance(args[hi], (int, float)) and args[hi] < 0:
            args[hi], flip = -args[hi], True
        elif isinstance(kw.get("h"), (int, float)) and kw["h"] < 0:
            kw, flip = {**kw, "h": -kw["h"]}, True
        spec = fn(*args, **kw)
        ctx.put(build(ctx.fid, _creation_frame(ctx, at, spin, -1.0 if flip else None), _role(role), name, spec))

    impl.__signature__ = sig.replace(parameters=params)
    impl.__name__ = "_" + name
    impl.__doc__ = fn.__doc__
    return _record("create")(impl)


_OPS: dict = {}


def catalog() -> dict:
    """Every library shape's script function, by name."""
    if not _OPS:
        for n, fn in _SHAPES.items():
            _OPS[n] = _make_op(n, fn)
    return _OPS


class _Shapes:
    """shapes.<name>(...): the shape library. dir(shapes) lists them."""

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        ops = catalog()
        if name in ops:
            return ops[name]
        close = difflib.get_close_matches(name, list(ops), n=3)
        hint = f" Did you mean {', '.join('shapes.' + c for c in close)}?" if close else ""
        raise AttributeError(f"there is no shapes.{name}.{hint} The library has: {', '.join(ops)}")

    def __dir__(self):
        return list(catalog())

    def __repr__(self):
        return f"<shape library: {', '.join(catalog())}>"


shapes = _Shapes()
