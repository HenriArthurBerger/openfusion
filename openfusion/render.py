"""Pictures of a model without a browser or a GPU: a small software renderer.

    png = render_png(result, views=("iso", "front", "top", "right"), size=480,
                     highlight_faces=[("plate", "+Z")], highlight_edges=[("plate", "+X+Z")])

Each view is an orthographic picture with flat shading, the model's edges drawn on top
where they are visible, a label and an axis triad (X red, Y green, Z blue). Several views
are tiled into one PNG. Used by `openfusion render`, so that someone (or a language model)
writing a script can look at what it built.
"""
from __future__ import annotations

import struct
import zlib

import numpy as np

from . import topo
from .export import FLAT_KINDS, edge_polyline, mesh_faces

# camera direction (from the model towards the eye) and the screen's up direction
VIEWS = {
    "iso": ((1, -1, 1), (0, 0, 1)),
    "iso_back": ((-1, 1, 1), (0, 0, 1)),
    "iso_below": ((1, -1, -1), (0, 0, 1)),
    "front": ((0, -1, 0), (0, 0, 1)),
    "back": ((0, 1, 0), (0, 0, 1)),
    "right": ((1, 0, 0), (0, 0, 1)),
    "left": ((-1, 0, 0), (0, 0, 1)),
    "top": ((0, 0, 1), (0, 1, 0)),
    "bottom": ((0, 0, -1), (0, -1, 0)),
}

PALETTE = [(0.80, 0.72, 0.58), (0.55, 0.66, 0.80), (0.62, 0.78, 0.60), (0.82, 0.60, 0.60),
           (0.72, 0.62, 0.82), (0.80, 0.78, 0.52), (0.55, 0.76, 0.76), (0.85, 0.66, 0.48)]
HIGHLIGHT = (1.0, 0.45, 0.05)
BG = (0.94, 0.95, 0.96)
EDGE = (0.13, 0.14, 0.16)

# 5x7 bitmap font for the labels (rows top to bottom, 5 bits each)
_FONT = {
    "A": "01110 10001 10001 11111 10001 10001 10001", "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110", "D": "11110 10001 10001 10001 10001 10001 11110",
    "E": "11111 10000 10000 11110 10000 10000 11111", "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01111", "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110", "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001", "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001", "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110", "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101", "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110", "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110", "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 10101 01010", "X": "10001 10001 01010 00100 01010 10001 10001",
    "Y": "10001 10001 01010 00100 00100 00100 00100", "Z": "11111 00001 00010 00100 01000 10000 11111",
    "0": "01110 10001 10011 10101 11001 10001 01110", "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111", "3": "11110 00001 00001 01110 00001 00001 11110",
    "4": "00010 00110 01010 10010 11111 00010 00010", "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110", "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110", "9": "01110 10001 10001 01111 00001 00010 01100",
    "_": "00000 00000 00000 00000 00000 00000 11111", "-": "00000 00000 00000 11111 00000 00000 00000",
    "+": "00000 00100 00100 11111 00100 00100 00000", ".": "00000 00000 00000 00000 00000 01100 01100",
    ":": "00000 01100 01100 00000 01100 01100 00000", " ": "00000 00000 00000 00000 00000 00000 00000",
    "(": "00010 00100 01000 01000 01000 00100 00010", ")": "01000 00100 00010 00010 00010 00100 01000",
    "#": "01010 01010 11111 01010 11111 01010 01010", "|": "00100 00100 00100 00100 00100 00100 00100",
    "/": "00001 00010 00010 00100 01000 01000 10000", "=": "00000 00000 11111 00000 11111 00000 00000",
}


def _camera(view):
    if isinstance(view, str):
        if view not in VIEWS:
            raise ValueError(f"unknown view '{view}' (use {', '.join(VIEWS)})")
        d, up = VIEWS[view]
    else:
        d, up = view
    d = np.asarray(d, float)
    d /= np.linalg.norm(d)
    up = np.asarray(up, float)
    right = np.cross(up, d)
    if np.linalg.norm(right) < 1e-9:
        right = np.cross((0, 1, 0), d)
    right /= np.linalg.norm(right)
    up = np.cross(d, right)
    return right, up, d


class _Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.rgb = np.empty((h, w, 3))
        self.rgb[:] = BG
        self.z = np.full((h, w), -np.inf)

    def triangle(self, p, color):
        """p: 3x3 screen points (x, y pixels, z depth: bigger is nearer)."""
        x0, y0 = np.floor(p[:, :2].min(0)).astype(int)
        x1, y1 = np.ceil(p[:, :2].max(0)).astype(int)
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, self.w - 1), min(y1, self.h - 1)
        if x0 > x1 or y0 > y1:
            return
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = p
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            return
        ys, xs = np.mgrid[y0:y1 + 1, x0:x1 + 1]
        px, py = xs + 0.5, ys + 0.5
        l1 = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / den
        l2 = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / den
        l3 = 1 - l1 - l2
        inside = (l1 >= -1e-9) & (l2 >= -1e-9) & (l3 >= -1e-9)
        if not inside.any():
            return
        z = l1 * az + l2 * bz + l3 * cz
        zb = self.z[y0:y1 + 1, x0:x1 + 1]
        win = inside & (z > zb)
        zb[win] = z[win]
        self.rgb[y0:y1 + 1, x0:x1 + 1][win] = color

    def line(self, a, b, color, width=1, bias=0.0):
        """A segment between screen points, drawn where it is not behind a surface."""
        n = int(max(abs(b[0] - a[0]), abs(b[1] - a[1]))) + 1
        t = np.linspace(0, 1, n)
        pts = a[None, :] * (1 - t[:, None]) + b[None, :] * t[:, None]
        for dx in range(width):
            for dy in range(width):
                x = (pts[:, 0] + dx - width // 2).astype(int)
                y = (pts[:, 1] + dy - width // 2).astype(int)
                ok = (x >= 0) & (x < self.w) & (y >= 0) & (y < self.h)
                x, y, z = x[ok], y[ok], pts[ok, 2]
                vis = z + bias >= self.z[y, x]
                self.rgb[y[vis], x[vis]] = color

    def text(self, x, y, s, color=(0.2, 0.22, 0.25), scale=2):
        for ch in s.upper():
            g = _FONT.get(ch, _FONT[" "]).split()
            for r, row in enumerate(g):
                for c, bit in enumerate(row):
                    if bit == "1":
                        self.rgb[y + r * scale:y + (r + 1) * scale, x + c * scale:x + (c + 1) * scale] = color
            x += 6 * scale


def _solids(result, bodies=None):
    out = []
    for b in result.bodies.values():
        if b.shape is None or b.kind in FLAT_KINDS:
            continue
        if bodies:
            if b.id in bodies:          # (named: drawn even if consumed by a boolean or a ghost)
                out.append(b)
        elif b.role == "solid":
            out.append(b)
    return out


def _mesh(bodies, highlight_faces):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy
    tris, cols = [], []
    hl = {}
    for bid, label in highlight_faces or []:
        hl.setdefault(bid, set()).add(label)
    for i, b in enumerate(bodies):
        base = PALETTE[i % len(PALETTE)]
        marked = []
        for label in hl.get(b.id, ()):
            marked += b.faces_named(label)
        shape = BRepBuilderAPI_Copy(b.shape, True, False).Shape()
        # (faces of the copy, matched back to the body's faces by position)
        for f, pos, _, t in mesh_faces(shape, tol=_view_tol(b.shape)):
            color = base
            if marked:
                c = topo.face_area_centroid(f)[1]
                if any(np.linalg.norm(topo.face_area_centroid(m)[1] - c) < 1e-6 for m in marked):
                    color = HIGHLIGHT
            for a, bb, cc in t:
                tris.append((pos[a], pos[bb], pos[cc]))
                cols.append(color)
    return np.array(tris).reshape(-1, 3, 3), np.array(cols).reshape(-1, 3)


def _view_tol(shape):
    lo, hi = topo.bbox(shape)
    return max(0.02, float(np.linalg.norm(np.asarray(hi) - np.asarray(lo))) / 400)


def _edges(bodies, highlight_edges):
    lines, marks = [], []
    hl = {}
    for bid, label in highlight_edges or []:
        hl.setdefault(bid, []).append(label)
    for b in bodies:
        tol = _view_tol(b.shape) * 0.5
        chosen = []
        for label in hl.get(b.id, ()):
            chosen += b.edges_named(label)
        for e in topo.edges(b.shape):
            try:
                pl = np.array(edge_polyline(e, tol))
            except Exception:
                continue
            if len(pl) < 2:
                continue
            (marks if any(e.IsSame(c) for c in chosen) else lines).append(pl)
    return lines, marks


def render_views(result, views=("iso", "front", "top", "right"), size=480, bodies=None,
                 highlight_faces=None, highlight_edges=None, points=None, edges=True):
    """A list of HxWx3 float images, one per view."""
    solids = _solids(result, bodies)
    if not solids:
        raise ValueError("nothing to draw: no solid bodies" + (f" named {', '.join(bodies)}" if bodies else ""))
    tris, cols = _mesh(solids, highlight_faces)
    lines, marks = _edges(solids, highlight_edges) if edges else ([], [])
    pts = [np.asarray(p, float) for p in (points or [])]
    allpts = tris.reshape(-1, 3)
    images = []
    for view in views:
        right, up, d = _camera(view)
        proj = np.stack([allpts @ right, allpts @ up], 1)
        lo, hi = proj.min(0), proj.max(0)
        span = max(float((hi - lo).max()), 1e-6)
        margin = 0.08 * size
        scale = (size - 2 * margin) / span
        centre = (lo + hi) / 2

        def to_screen(p):
            p = np.atleast_2d(p)
            x = (p @ right - centre[0]) * scale + size / 2
            y = size / 2 - (p @ up - centre[1]) * scale
            return np.stack([x, y, p @ d], 1)
        cv = _Canvas(size, size)
        light = d * 0.6 + up * 0.5 + right * 0.3
        light /= np.linalg.norm(light)
        n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
        ln = np.linalg.norm(n, axis=1)
        ok = ln > 1e-12
        n[ok] /= ln[ok, None]
        facing = n @ d
        shade = 0.35 + 0.65 * np.clip(np.abs(n @ light), 0, 1)
        shade = np.where(facing < 0, shade * 0.75, shade)       # (inside faces seen through a gap: darker)
        scr = to_screen(tris.reshape(-1, 3)).reshape(-1, 3, 3)
        for k in range(len(tris)):
            if ok[k]:
                cv.triangle(scr[k], np.asarray(cols[k]) * shade[k])
        bias = span * 2e-3
        for pl in lines:
            s = to_screen(pl)
            for a, b in zip(s[:-1], s[1:]):
                cv.line(a, b, EDGE, 1, bias)
        for pl in marks:
            s = to_screen(pl)
            for a, b in zip(s[:-1], s[1:]):
                cv.line(a, b, HIGHLIGHT, 3, bias * 4)
        for p in pts:
            s = to_screen(p)[0]
            r = 5
            ys, xs = np.mgrid[-r:r + 1, -r:r + 1]
            m = xs ** 2 + ys ** 2 <= r * r
            X, Y = (xs[m] + int(s[0])), (ys[m] + int(s[1]))
            good = (X >= 0) & (X < size) & (Y >= 0) & (Y < size)
            cv.rgb[Y[good], X[good]] = (0.85, 0.1, 0.1)
        # axis triad, bottom left
        o = np.array([34.0, size - 34.0])
        for axis, color in ((0, (0.85, 0.2, 0.2)), (1, (0.2, 0.65, 0.2)), (2, (0.2, 0.35, 0.9))):
            v = np.zeros(3)
            v[axis] = 1
            e2 = np.array([v @ right, -(v @ up)]) * 24
            if np.linalg.norm(e2) > 2:
                cv.line(np.array([o[0], o[1], 1e9]), np.array([o[0] + e2[0], o[1] + e2[1], 1e9]), color, 2)
                cv.text(int(o[0] + e2[0] * 1.25) - 4, int(o[1] + e2[1] * 1.25) - 6, "XYZ"[axis], color, 2)
        cv.text(8, 8, view if isinstance(view, str) else "view")
        images.append(cv.rgb)
    return images


def tile(images, cols=None):
    n = len(images)
    cols = cols or (1 if n == 1 else 2 if n <= 4 else 3)
    rows = -(-n // cols)
    h, w = images[0].shape[:2]
    out = np.empty((rows * h + (rows - 1) * 2, cols * w + (cols - 1) * 2, 3))
    out[:] = (0.75, 0.77, 0.80)
    for i, im in enumerate(images):
        r, c = divmod(i, cols)
        out[r * (h + 2):r * (h + 2) + h, c * (w + 2):c * (w + 2) + w] = im
    return out


def png_bytes(img) -> bytes:
    a = (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)
    h, w = a.shape[:2]
    raw = b"".join(b"\x00" + a[y].tobytes() for y in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def render_png(result, views=("iso", "front", "top", "right"), size=480, **kw) -> bytes:
    return png_bytes(tile(render_views(result, views, size, **kw)))
