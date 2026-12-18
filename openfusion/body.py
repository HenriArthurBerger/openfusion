"""Bodies: a solid shape plus everything needed to name it.

A Body carries
  * its B-rep shape, in world coordinates
  * its local frame (right-handed, in world coordinates)
  * a name for every face (FaceName: which body named it, the name, an optional split index)
  * its design anchors: a Design object that computes anchor frames from the
    creating feature's parameters, in local coordinates
  * a chain of local operations (mirror, scale) applied after the design formulas
  * custom anchors set with set_anchor
  * a role: solid, reference or removed

Bodies are immutable: every operation returns a new Body. That makes the
per-feature cache trivially safe.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

import numpy as np

from . import topo
from .topo import _face
from OCP.TopAbs import TopAbs_FACE
from .geom import Frame

SIGN_FACE = re.compile(r"^[+-][XYZ]$")
SIGN_PAIR = re.compile(r"^([+-][XYZ])([+-][XYZ])$")
SIGN_TRIPLE = re.compile(r"^[+-]{3}$")
AXIS_ORDER = {"X": 0, "Y": 1, "Z": 2}

ROLES = ("solid", "reference", "removed")


class NameError_(LookupError):
    """A name could not be resolved on a body."""


ID = r"[A-Za-z_][\w/]*"          # a body id (components add "/": engine_l/bell)


@dataclass(frozen=True)
class FaceName:
    origin: str          # id of the body (or feature) that named the face
    name: str            # e.g. "+Z", "side", "fil1(+X+Z)"
    piece: int | None = None
    # How the face came to be a piece, split by split: each entry is the faces of whatever split
    # it that border this piece, as full labels ("slot.-X"), or (k,) when a split couldn't be told
    # apart that way and the pieces are numbered by position. "+Z[slot.-X]" is the piece of +Z
    # beside the slot's -X wall; cut again, "+Z[slot.-X][hole.side]".
    tags: tuple = ()
    alias: str | None = None     # an older spelling of `name` that still finds the face

    def __post_init__(self):
        # one face, one way to write its name: FaceName("body5", "body2.+Z") (how a copy or
        # mirror records a face it got from body2) is FaceName("body2", "+Z"), so a copy joined
        # back onto its source can't end up with two faces both labelled "body2.+Z"
        m = re.match(rf"^({ID})\.(.+)$", self.name)
        if m and m.group(1) != self.origin:
            object.__setattr__(self, "origin", m.group(1))
            object.__setattr__(self, "name", m.group(2))

    def base(self) -> str:
        """The face's name with its origin, before any split: what a split piece's tag records."""
        return f"{self.origin}.{self.name}"

    def label(self, owner: str) -> str:
        base = self.name if self.origin == owner else f"{self.origin}.{self.name}"
        if not self.tags:
            return base if self.piece is None else f"{base}#{self.piece}"
        return base + "".join(_render_tag(t, owner) for t in self.tags)

    def legacy_label(self, owner: str) -> str:
        """The label as it was written before pieces were named by what split them ("+Z#1")."""
        name = self.alias or self.name
        base = name if self.origin == owner else f"{self.origin}.{name}"
        return base if self.piece is None else f"{base}#{self.piece}"


def _render_tag(group, owner):
    if len(group) == 1 and isinstance(group[0], int):
        return f"#{group[0]}"
    pre = owner + "."
    return "[" + ",".join(t[len(pre):] if t.startswith(pre) else t for t in group) + "]"


def _split_tags(text: str):
    """'+Z[slot.-X][#1]' / '+Z#1' -> ('+Z', [('slot.-X',), (1,)]): the tag groups as written
    (relative labels) from the end of a face label; brackets nest, so a tag may itself be a
    piece ('+Z[cut.side[a.+X]]')."""
    groups = []
    while True:
        m = re.match(r"^(.*)#(\d+)$", text)
        if m and "[" not in m.group(2):
            text = m.group(1)
            groups.append((int(m.group(2)),))
            continue
        if text.endswith("]"):
            depth, i = 0, len(text) - 1
            while i >= 0:
                depth += (text[i] == "]") - (text[i] == "[")
                if depth == 0:
                    break
                i -= 1
            if i <= 0:
                break
            inner = text[i + 1:-1]
            parts, d, cur = [], 0, ""
            for c in inner:
                d += (c in "([") - (c in ")]")
                if c == "," and d == 0:
                    parts.append(cur)
                    cur = ""
                else:
                    cur += c
            parts.append(cur)
            groups.append(tuple(p.strip() for p in parts if p.strip()))
            text = text[:i]
            continue
        break
    return text, groups[::-1]


# ---------------------------------------------------------------- designs
class Design:
    """Design anchors for a body, in its local frame. Subclassed per primitive."""

    kind = "generic"

    def names(self) -> list[str]:
        return ["origin"]

    def get(self, name: str, params: dict) -> Frame:
        if name == "origin":
            return Frame.world()
        raise NameError_(f"no design anchor '{name}'")

    # Mirror support: a mirrored body is its source reflected in local Y
    # (see Body.mirrored_copy). Names that mention Y, or count around Z,
    # change; everything else keeps its name.
    def mirror_name(self, name: str) -> str:
        return generic_mirror_name(name)

    def mirror_params(self, name: str, params: dict) -> dict:
        p = dict(params)
        for k in ("angle", "theta", "lon"):
            if k in p:
                p[k] = -p[k]
        return p


def generic_mirror_name(name: str) -> str:
    if SIGN_TRIPLE.match(name):
        return name[0] + ("-" if name[1] == "+" else "+") + name[2]
    return re.sub(r"([+-])Y", lambda m: ("-" if m.group(1) == "+" else "+") + "Y", name)


@dataclass(frozen=True)
class LocalOp:
    """An affine map in local coordinates applied after the design formulas."""
    matrix: np.ndarray
    mirror: bool = False


# ---------------------------------------------------------------- body
@dataclass(frozen=True)
class Body:
    id: str
    shape: object
    frame: Frame
    face_names: tuple            # tuple of (TopoDS_Face, FaceName)
    design: Design
    kind: str = "generic"
    role: str = "solid"
    local_ops: tuple = ()
    custom: tuple = ()           # tuple of (name, Frame local)
    mirrored: bool = False
    params: tuple = ()           # creation parameters, for display
    history: tuple = ()          # feature names that touched this body
    # Consecutive fillets on this body: (body before the first one, the shape they produced,
    # ((edge label, radius, feature), ...)). Lets a later fillet that OCCT cannot add on top
    # be rebuilt as one combined fillet. Valid only while `shape` is still that shape.
    rounds: object = None

    # -- copies ------------------------------------------------------------
    def evolve(self, **kw) -> "Body":
        if "history" not in kw and "touched_by" in kw:
            kw["history"] = self.history + (kw.pop("touched_by"),)
        kw.pop("touched_by", None)
        return replace(self, **kw)

    # -- faces -------------------------------------------------------------
    def label_of(self, face) -> str | None:
        for f, n in self.face_names:
            if f.IsSame(face):
                return n.label(self.id)
        return None

    def legacy_label_of(self, face) -> str | None:
        for f, n in self.face_names:
            if f.IsSame(face):
                return n.legacy_label(self.id)
        return None

    def parse_face(self, text: str) -> tuple[str, str, int | None]:
        origin, name, piece, _ = self.parse_face_full(text)
        return origin, name, piece

    def parse_face_full(self, text: str):
        """A face label -> (origin, name, legacy piece number or None, tag groups). Tag groups
        are absolute ('plate.-X'); a numbered group is (k,)."""
        base, groups = _split_tags(text)
        origins = {n.origin for _, n in self.face_names}
        origin, name = self.id, base
        if "." in base:
            head, tail = base.split(".", 1)
            if head in origins and head != self.id:
                origin, name = head, tail
        piece = None
        tags = []
        for g in groups:
            if len(g) == 1 and isinstance(g[0], int):
                tags.append(g)
                piece = g[0]
            else:
                tags.append(tuple(self._absolute(t, origins) for t in g))
        return origin, name, piece, tuple(tags)

    def _absolute(self, label: str, origins=None) -> str:
        """A label as seen from this body -> with its origin always written ('+X' -> 'plate.+X')."""
        m = re.match(rf"^({ID})\.(.+)$", label)
        if m and m.group(1) != self.id:
            return label
        return label if label.startswith(self.id + ".") else f"{self.id}.{label}"

    def find_faces(self, origin: str, name: str, piece: int | None = None, tags=None) -> list:
        """Faces with that name. A name finds every piece of a split face; the more of its split
        history you write, the fewer pieces match: tags written must match the face's first
        splits in order, each group naming some of the faces that bordered it at that split;
        "#k" matches the piece number (also the old numbering, kept for older scripts)."""
        if not tags and piece is not None:
            tags = ((piece,),)

        def named(n):
            return n.origin == origin and (n.name == name or n.alias == name)

        def tagged(n):
            if not tags:
                return True
            if len(tags) == 1 and len(tags[0]) == 1 and isinstance(tags[0][0], int):
                k = tags[0][0]      # "#k" alone: the piece number, however the face is tagged
                return n.piece == k or (len(n.tags) == 1 and n.tags[0] == (k,))
            if len(tags) > len(n.tags):
                return False
            for q, g in zip(tags, n.tags):
                if len(q) == 1 and isinstance(q[0], int):
                    if g != q:
                        return False
                elif not set(q) <= set(x for x in g if isinstance(x, str)):
                    return False
            return True
        out = [f for f, n in self.face_names if n.origin == origin and n.name == name and tagged(n)]
        if not out:          # (an older spelling of the name)
            out = [f for f, n in self.face_names if n.origin == origin and n.alias == name and tagged(n)]
        if not out and piece == 0 and len(tags or ()) <= 1:
            # "#0" is the first piece of a split face; if a change of size means the face is no
            # longer split, it is the whole face (and vice versa: a plain name finds every piece)
            out = [f for f, n in self.face_names if named(n) and n.piece is None and not n.tags]
        return out

    def faces_named(self, text: str) -> list:
        # a face's full label is that face alone; a shorter name (fewer tags, or a subset of a
        # split's bordering faces) finds every piece it fits
        if "[" in text:
            exact = [f for f, n in self.face_names if n.label(self.id) == text]
            if exact:
                return exact
        origin, name, piece, tags = self.parse_face_full(text)
        return self.find_faces(origin, name, piece, tags)

    def face_labels(self) -> list[str]:
        return [n.label(self.id) for _, n in self.face_names]

    # -- edges -------------------------------------------------------------
    def curves(self) -> list:
        """A sketch's curves, whole: [(name, edge, construction)] (empty for other bodies)."""
        return list(dict(self.params).get("curves", ())) if self.kind == "profile" else []

    def edge_label(self, edge, efmap=None) -> str:
        if self.kind == "profile":
            # a sketch's edges are named after its curves (also the pieces of a curve that
            # bound a region)
            for n, e, _ in self.curves():
                if edge.IsSame(e):
                    return n
            for e, n in dict(self.params).get("edges", ()):
                if edge.IsSame(e):
                    return n
        lbl = self._edge_labels(efmap).get(edge)
        if lbl is None:          # (an edge not of this shape: name it from its faces anyway)
            efmap = efmap or topo.edge_face_map(self.shape)
            lbl = edge_label_from_faces([self.label_of(f) or "?" for f in efmap.get(edge, [])])
        return lbl

    def legacy_edge_label(self, edge, efmap=None) -> str:
        """An edge's name as older versions wrote it (split faces as "#k"), for aliases."""
        efmap = efmap or topo.edge_face_map(self.shape)
        lab = []
        for g in efmap.get(edge, []):
            n = next((n for f, n in self.face_names if f.IsSame(g)), None)
            lab.append(n.legacy_label(self.id) if n is not None else "?")
        return edge_label_from_faces(lab)

    def _edge_labels(self, efmap=None):
        """Every edge's name: the two faces it joins ('+X+Z', 'rim+Z', 'a|b'). Where two faces
        meet along more than one edge (a cylinder crossing a face twice), each gets ~1, ~2...
        in order of position (local X, then Y, then Z); the plain name means all of them."""
        cache = self.__dict__.get("_edge_label_cache")
        if cache is not None and cache[0] is self.shape:
            return cache[1]
        efmap = efmap or topo.edge_face_map(self.shape)
        lab = {}
        for f, n in self.face_names:
            lab.setdefault(hash(f), []).append((f, n.label(self.id)))

        def label_of(f):
            for g, l in lab.get(hash(f), ()):
                if g.IsSame(f):
                    return l
            return "?"
        groups = {}
        for e, fs in efmap.items():
            groups.setdefault(edge_label_from_faces([label_of(f) for f in fs]), []).append(e)
        out = topo.ShapeDict()
        for name, es in groups.items():
            if len(es) == 1 or name.startswith("seam("):
                for e in es:
                    out[e] = name
                continue
            es = sorted(es, key=lambda e: sort_key_local(self.frame, topo.edge_midpoint(e)))
            for k, e in enumerate(es, 1):
                out[e] = f"{name}~{k}"
        object.__setattr__(self, "_edge_label_cache", (self.shape, out))
        return out

    def edges_between(self, faces_a: list, faces_b: list) -> list:
        efmap = topo.edge_face_map(self.shape)
        out = []
        for e, fs in efmap.items():
            in_a = any(any(f.IsSame(a) for a in faces_a) for f in fs)
            in_b = any(any(f.IsSame(b) for b in faces_b) for f in fs)
            if in_a and in_b:
                same = faces_a is faces_b or (len(fs) == 1)
                if not same or len(fs) == 1:
                    out.append(e)
        return out

    def edges_named(self, text: str) -> list:
        """'+X+Z', 'rim+Z', 'a|b' -> edges shared by the two named faces; on a sketch, a curve's name."""
        mine = [e for n, e, _ in self.curves() if n == text]
        if mine:
            return mine
        m = re.match(r"^(.*)~(\d+)$", text)
        if m:                     # one of several edges between the same two faces
            k = int(m.group(2))
            es = [e for e, l in self._edge_labels().items() if l == text]
            if es:
                return es
            if k == 1:            # (no longer several: ~1 is the one there is)
                return self.edges_named(m.group(1))
            return []
        a, b = split_edge_name(text)
        fa, fb = self.faces_named(a), self.faces_named(b)
        if not fa or not fb:
            return []
        return self.edges_between(fa, fb)

    def vertex_named(self, text: str):
        """'+++' style vertex name -> world point (boxes)."""
        if not SIGN_TRIPLE.match(text):
            return None
        names = [s + ax for s, ax in zip(text, "XYZ")]
        sets = [self.faces_named(n) for n in names]
        if not all(sets):
            return None
        for v in topo.vertices(self.shape):
            ok = True
            for fs in sets:
                if not any(any(v.IsSame(w) for w in topo.vertices(f)) for f in fs):
                    ok = False
                    break
            if ok:
                from OCP.BRep import BRep_Tool
                return topo.to_np(BRep_Tool.Pnt_s(v))
        return None

    # -- anchors -----------------------------------------------------------
    def anchor_local(self, name: str, params: dict | None = None) -> Frame:
        params = dict(params or {})
        for n, fr in reversed(self.custom):
            if n == name and not params:
                return fr
        # walk local ops backwards to find the design-time name
        query, qparams = name, params
        for op in reversed(self.local_ops):
            if op.mirror:
                query = self.design.mirror_name(query)
                qparams = self.design.mirror_params(query, qparams)
        fr = self.design.get(query, qparams)
        for op in self.local_ops:
            fr = fr.transformed(op.matrix)
        return fr

    def anchor(self, name: str, **params) -> Frame:
        return self.frame.frame_to_world(self.anchor_local(name, params))

    def anchor_names(self) -> list[str]:
        names = list(self.design.names())
        out = []
        for n in names:
            m = n
            for op in self.local_ops:
                if op.mirror:
                    m = self.design.mirror_name(m)
            out.append(m)
        for n, _ in self.custom:
            if n not in out:
                out.append(n)
        return out

    def has_anchor(self, name: str) -> bool:
        try:
            self.anchor_local(name)
            return True
        except NameError_:
            return False

    def with_custom_anchor(self, name: str, world: Frame, feature: str) -> "Body":
        local = self.frame.frame_to_local(world)
        return self.evolve(custom=self.custom + ((name, local),), touched_by=feature)

    # -- transforms ----------------------------------------------------------
    def moved(self, m: np.ndarray, feature: str) -> "Body":
        """Rigid motion in world coordinates."""
        shape, builder = topo.transform_shape(self.shape, m)
        return self.evolve(shape=shape, frame=self.frame.transformed(m),
                           face_names=remap_faces(self.face_names, builder, shape),
                           touched_by=feature)

    def scaled_local(self, a_local: np.ndarray, feature: str) -> "Body":
        """Affine in local coordinates (scale). Frame stays put."""
        f = self.frame.matrix()
        world = f @ a_local @ np.linalg.inv(f)
        shape, builder = topo.transform_shape(self.shape, world)
        custom = tuple((n, fr.transformed(a_local)) for n, fr in self.custom)
        return self.evolve(shape=shape, face_names=remap_faces(self.face_names, builder, shape),
                           local_ops=self.local_ops + (LocalOp(a_local),), custom=custom,
                           touched_by=feature)

    def mirrored_copy(self, new_id: str, plane: Frame, feature: str) -> "Body":
        from .geom import reflection
        m = reflection(plane)
        shape, builder = topo.transform_shape(self.shape, m)
        r = m[:3, :3]
        new_frame = Frame.make(m[:3, :3] @ self.frame.origin + m[:3, 3], r @ self.frame.x, r @ self.frame.z)
        flip = np.diag([1.0, -1.0, 1.0, 1.0])
        names = []
        for f, n in remap_faces(self.face_names, builder, shape):
            tags = _retag(n.tags, self.id, new_id, generic_mirror_name, self.design.mirror_name)
            if n.origin == self.id:
                nn = FaceName(new_id, self.design.mirror_name(n.name), n.piece, tags)
            else:
                nn = FaceName(new_id, generic_mirror_name(f"{n.origin}.{n.name}"), n.piece, tags)
            names.append((f, nn))
        custom = tuple((n, fr.transformed(flip)) for n, fr in self.custom)
        return Body(id=new_id, shape=shape, frame=new_frame, face_names=tuple(names),
                    design=self.design, kind=self.kind, role=self.role,
                    local_ops=self.local_ops + (LocalOp(flip, mirror=True),), custom=custom,
                    mirrored=not self.mirrored, params=self.params, history=(feature,))

    def renamed_copy(self, new_id: str, feature: str) -> "Body":
        names = []
        for f, n in self.face_names:
            tags = _retag(n.tags, self.id, new_id)
            if n.origin == self.id:
                names.append((f, FaceName(new_id, n.name, n.piece, tags, n.alias)))
            else:
                names.append((f, FaceName(new_id, f"{n.origin}.{n.name}", n.piece, tags, n.alias)))
        return replace(self, id=new_id, face_names=tuple(names), history=(feature,))


# ---------------------------------------------------------------- naming helpers
def _retag(tags, old_id, new_id, rename=None, rename_own=None):
    """A copy's tags: its own faces' labels move to the copy's id (and are mirrored for a
    mirror); other bodies' labels stay."""
    out = []
    for g in tags:
        if len(g) == 1 and isinstance(g[0], int):
            out.append(g)
            continue
        h = []
        for t in g:
            if t.startswith(old_id + "."):
                rest = t[len(old_id) + 1:]
                f = rename_own or rename
                t = f"{new_id}.{f(rest) if f else rest}"
            elif rename:
                t = rename(t)
            h.append(t)
        out.append(tuple(sorted(h)))
    return tuple(out)



def edge_label_from_faces(labels: list[str]) -> str:
    if len(labels) == 1:
        return f"seam({labels[0]})"
    if len(labels) != 2:
        return "|".join(sorted(labels))
    a, b = labels
    if SIGN_FACE.match(a) and SIGN_FACE.match(b):
        a, b = sorted([a, b], key=lambda s: AXIS_ORDER[s[1]])
        return a + b
    s = {a, b}
    for z in ("+Z", "-Z"):
        if s == {"side", z}:
            return "rim" + z
    return "|".join(sorted(labels))


def split_edge_name(text: str) -> tuple[str, str]:
    m = SIGN_PAIR.match(text)
    if m:
        return m.group(1), m.group(2)
    m = re.match(r"^rim([+-]Z)$", text)
    if m:
        return "side", m.group(1)
    # split at the "|" outside brackets: face names can hold one ("fillet2(+X|-Y)|+Z")
    depth = 0
    for i, c in enumerate(text):
        depth += (c == "(") - (c == ")")
        if c == "|" and depth == 0:
            return text[:i], text[i + 1:]
    raise NameError_(f"cannot parse edge name '{text}' (use '+X+Z', 'rim+Z' or 'faceA|faceB')")


def remap_faces(face_names, builder, new_shape) -> tuple:
    """Carry names through a transform builder (one face -> one face). Faces are
    taken from the new shape itself so their orientation is the one in context."""
    present = topo.ShapeDict()
    for f in topo.faces(new_shape):
        present[f] = True
    out = []
    for f, n in face_names:
        img = None
        try:
            img = builder.ModifiedShape(f)
        except Exception:
            lst = builder.Modified(f)
            if lst.Size() > 0:
                img = lst.First()
        if img is not None and not img.IsNull():
            c = present.canonical(img)
            if c is not None:
                out.append((c, n))
    return tuple(out)


def sort_key_local(frame: Frame, point) -> tuple:
    p = frame.to_local(point)
    return tuple(round(float(c), 6) for c in p)


def propagate_names(algo, inputs: list[tuple], result_shape, frame: Frame, owner: str,
                    generated: list[tuple] | None = None, own: int | None = None) -> tuple:
    """Assign names to the faces of `result_shape` from an OCCT algorithm's history.

    inputs:    list of (face, FaceName) from all input bodies
    generated: list of (input_subshape, origin, name) whose generated faces get that name
    own:       how many of `inputs` (from the start) are the changed body's own faces; the rest
               (a boolean's tools) and the generated faces are what can split a face
    A split face's pieces are named by the splitting faces that border each one ("+Z[slot.-X]");
    where that doesn't tell them apart, by position along local X, then Y, then Z ("+Z#1").
    Every piece also keeps its number by position, so older scripts' "#k" still find it.
    Unnamed faces get '<owner>.new#i'.
    """
    # which side each name came from: the changed body's own faces, or the tools and the faces
    # this step made. A piece of an own face is told apart by the tool faces it borders, and a
    # piece of a tool face (a cutter's wall split by the body's faces) by the own faces.
    own_side, tool_side = set(), set()
    if own is not None:
        own_side |= {n.base() for _, n in inputs[:own]}
        tool_side |= {n.base() for _, n in inputs[own:]}
    tool_side |= {f"{item[1]}.{item[2]}" for item in (generated or [])}
    splitters = own_side | tool_side
    result_faces = topo.faces(result_shape)
    present = topo.ShapeDict()
    for f in result_faces:
        present[f] = None
    groups: dict[FaceName, list] = {}

    def claim(face, fname: FaceName):
        face = present.canonical(face)
        if face is not None and present.get(face) is None:
            present[face] = fname
            groups.setdefault(fname, []).append(face)

    for f, n in inputs:
        if algo.IsDeleted(f):
            continue
        mods = algo.Modified(f)
        if mods.Size() == 0:
            claim(f, n)
        else:
            for img in list(_iter_list(mods)):
                if img.ShapeType() == TopAbs_FACE:
                    claim(_face(img), n)
    for item in (generated or []):
        sub, origin, name = item[:3]
        alias = item[3] if len(item) > 3 and item[3] != name else None
        try:
            gen = algo.Generated(sub)
        except Exception:
            continue
        for img in _iter_list(gen):
            if img.ShapeType() == TopAbs_FACE:
                claim(_face(img), FaceName(origin, name, alias=alias))

    # A face that comes through whole keeps its name, piece number included, so a reference
    # to "+Z#1" keeps meaning the same face however later steps change the others. A face
    # split in two or more gets pieces in order along local X, then Y, then Z: the first keeps
    # its number (if it had one), the rest take the next numbers free for that name.
    out = []
    taken: dict[tuple, set] = {}
    split = []
    for fname, fs in groups.items():
        if len(fs) == 1:
            out.append((fs[0], fname))
            if fname.piece is not None:
                taken.setdefault((fname.origin, fname.name), set()).add(fname.piece)
        else:
            split.append((fname, fs))
    efmap = topo.edge_face_map(result_shape) if split else None

    def bordering(f, fname):
        """The splitting faces next to a piece: the full labels of the faces it now borders
        that came from the other side (the tools, for a piece of the body's own face)."""
        mine = fname.base()
        other = (own_side - tool_side) if mine in tool_side and mine not in own_side else tool_side - {mine}
        out_ = set()
        for e in topo.edges(f):
            for g in efmap.get(e, []):
                if g.IsSame(f):
                    continue
                ng = present.get(g)
                if ng is not None and ng.base() in other and ng.base() != mine:
                    out_.add(ng.base())
        return frozenset(out_)
    def neighbours(f, fname):
        out_ = set()
        for e in topo.edges(f):
            for g in efmap.get(e, []):
                if g.IsSame(f):
                    continue
                ng = present.get(g)
                if ng is not None and ng.base() != fname.base():
                    out_.add(ng.base())
        return frozenset(out_)
    for fname, fs in split:
        fs = sorted(fs, key=lambda f: sort_key_local(frame, topo.face_area_centroid(f)[1]))
        used = taken.setdefault((fname.origin, fname.name), set())
        numbered = []
        if fname.piece is not None and fname.piece not in used:
            used.add(fname.piece)
            numbered.append((fs[0], fname.piece))
            rest = fs[1:]
        else:
            rest = fs
        k = 0
        for f in rest:
            while k in used:
                k += 1
            used.add(k)
            numbered.append((f, k))
        sets = [bordering(f, fname) for f, _ in numbered] if efmap is not None else []
        tell_apart = bool(sets) and all(sets) and len(set(sets)) == len(sets)
        if not tell_apart and efmap is not None:
            # the splitting faces don't tell them apart (a ring round a cone borders both of the
            # cone's pieces): then the faces each piece borders that not every piece does
            # ("side[-Z]": the piece of the side that meets -Z)
            alln = [neighbours(f, fname) for f, _ in numbered]
            common = frozenset.intersection(*alln) if alln else frozenset()
            sets = [n - common for n in alln]
            tell_apart = all(sets) and len(set(sets)) == len(sets)
        for i, (f, k) in enumerate(numbered):
            if tell_apart:
                tags = fname.tags + (tuple(sorted(sets[i])),)
            elif fname.tags:
                tags = fname.tags + ((k,),)
            else:
                tags = ()            # (as before: "+Z#k")
            out.append((f, FaceName(fname.origin, fname.name, k, tags, fname.alias)))
    leftovers = [f for f, v in present.items() if v is None]
    leftovers.sort(key=lambda f: sort_key_local(frame, topo.face_area_centroid(f)[1]))
    used = taken.setdefault((owner, "new"), set())       # (new#0 from an earlier step keeps its number)
    k = 0
    for f in leftovers:
        while k in used:
            k += 1
        used.add(k)
        out.append((f, FaceName(owner, "new", k)))
    return tuple(out)


def _iter_list(lst):
    it = lst.cbegin() if hasattr(lst, "cbegin") else None
    try:
        for x in lst:
            yield x
        return
    except TypeError:
        pass
    from OCP.TopTools import TopTools_ListIteratorOfListOfShape  # pragma: no cover
    it = TopTools_ListIteratorOfListOfShape(lst)
    while it.More():
        yield it.Value()
        it.Next()


class _HistoryAdapter:
    """Give BRepTools_History the same interface as the boolean builders."""

    def __init__(self, hist):
        self.h = hist

    def IsDeleted(self, s):
        return self.h.IsRemoved(s)

    def Modified(self, s):
        return self.h.Modified(s)

    def Generated(self, s):
        return self.h.Generated(s)


# Faces narrower than this are slivers: what is left where two roundings meet exactly
# (a 1 mm wall rounded r=0.5 on both edges). Downstream steps (shell, a crossing fillet,
# lofts that start on such a face) choke on them, so they are removed and their
# neighbours joined, the way Fusion's tolerant modelling would never create them.
SLIVER = 1e-4


def heal_slivers(shape, names, frame: Frame, owner: str):
    """Remove sliver faces and the tiny edges around them, carrying names through."""
    if not any(topo.edge_length(e) < SLIVER for e in topo.edges(shape)):
        return shape, names
    from OCP.ShapeFix import ShapeFix_FixSmallFace
    try:
        fx = ShapeFix_FixSmallFace()
        fx.Init(shape)
        fx.SetPrecision(SLIVER)
        fx.SetMaxTolerance(10 * SLIVER)
        fx.Perform()
        new = fx.FixShape()
        sols = topo.solids(new)
        if len(sols) != 1 or not topo.is_valid(sols[0]):
            return shape, names
        new = sols[0]
        v0, v1 = topo.volume(shape), topo.volume(new)
        if abs(v1 - v0) > max(1e-4 * abs(v0), 1e-3) or len(topo.faces(new)) >= len(topo.faces(shape)):
            return shape, names
        hist = _HistoryAdapter(fx.Context().History())
    except Exception:
        return shape, names
    return new, propagate_names(hist, list(names), new, frame, owner)


def unify_faces(shape, names, frame: Frame, owner: str):
    """Merge coplanar / same-surface neighbours (as Fusion does after a join),
    carrying names through. When two named faces merge, the one listed first
    (the target body's own faces come first) keeps its name."""
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    # the kernel's merge sometimes gives up on arcs meeting lines ("curves not joined"), and
    # sometimes "succeeds" with a broken solid (a merged face whose outline crosses itself:
    # every later boolean on it then makes garbage). So: merge edges and faces, else faces
    # only, keeping a merge only if the solid is still sound; else keep the faces as they are
    from .topo import is_valid
    was_valid = is_valid(shape)
    for edges_too in (True, False):
        try:
            u = ShapeUpgrade_UnifySameDomain(shape, edges_too, True, False)
            u.Build()
            new = u.Shape()
        except Exception:
            continue
        if not was_valid or is_valid(new):
            break
    else:
        return shape, tuple(names)
    sols = topo.solids(new)
    if len(sols) == 1:
        new = sols[0]
    return new, propagate_names(_HistoryAdapter(u.History()), list(names), new, frame, owner)
