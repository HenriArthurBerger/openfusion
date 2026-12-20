"""Every operation a script can call, in one table.

The package's public names, the app's script editing (which calls are steps, which make a
new body), the completeness tests and the operation reference the skill ships
(skills/openfusion-modeling/references/api.md) all read this table. Adding an operation is
its implementation plus one entry here (and a toolbar tool in the app if it should have one).

    python tools/api_reference.py      rewrite the skill's api.md from it
"""
from __future__ import annotations

import inspect
import pathlib
from dataclasses import dataclass

# (section, names, flags): new_body = always makes a new solid body (the app names it body1...);
# toolbar = False when the app has no toolbar tool for it
_TABLE = [
    ("primitives", "box cylinder cone sphere torus coil polygon gear", {"new_body": True}),
    ("profiles", "profile sketch text", {}),
    ("features", "extrude revolve loft sweep fillet chamfer shell draft hole thread", {}),
    ("booleans", "join cut intersect", {}),
    ("booleans", "combine", {"toolbar": False}),
    ("bodies", "copy mirror split import_file", {"new_body": True}),
    ("placement", "place move rotate scale place_on_bed", {}),
    ("patterns", "pattern_rect pattern_circ", {}),
    ("construction", "plane axis", {}),
    ("bookkeeping", "set_anchor", {}),
    ("bookkeeping", "set_role remove", {"toolbar": False}),
    ("checks", "expect clearance no_interference min_wall max_overhang", {"toolbar": False}),
]

SECTIONS = {
    "primitives": "Primitives",
    "shapes": "Shape library (shapes.*)",
    "profiles": "Profiles and sketches",
    "features": "Features",
    "booleans": "Booleans",
    "bodies": "New bodies from old",
    "placement": "Placement",
    "patterns": "Patterns",
    "construction": "Construction",
    "bookkeeping": "Bookkeeping",
    "checks": "Checks (fail the build when the model is wrong)",
}


@dataclass(frozen=True)
class Op:
    name: str            # the step's operation, as builds report it ("box", "star")
    section: str
    call: str            # what a script writes ("box", "shapes.star")
    fn: object           # the public function
    kind: str            # create | modify | group | check
    new_body: bool = False
    toolbar: bool = True

    @property
    def impl(self):
        return getattr(self.fn, "__wrapped__", self.fn)

    @property
    def creates(self) -> bool:
        """Makes a body or group of its own (the app lets you pick it as an input)."""
        return self.kind in ("create", "group")

    def params(self) -> list[str]:
        """Parameter names in positional order (without ctx)."""
        names = list(inspect.signature(self.impl).parameters)
        return names[1:] if names and names[0] == "ctx" else names

    def required(self) -> set[str]:
        return {n for n, p in inspect.signature(self.impl).parameters.items()
                if n != "ctx" and p.default is inspect.Parameter.empty
                and p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)}

    def doc(self) -> str:
        return inspect.cleandoc(self.impl.__doc__ or "")

    def signature(self) -> str:
        parts = []
        for n, p in inspect.signature(self.impl).parameters.items():
            if n == "ctx":
                continue
            parts.append(n if p.default is inspect.Parameter.empty else f"{n}={p.default!r}")
        return f"{self.call}({', '.join(parts)})"

    def schema(self) -> dict:
        """What an LLM needs to call it: parameters with their defaults, and the docstring."""
        ps = []
        for n, p in inspect.signature(self.impl).parameters.items():
            if n == "ctx":
                continue
            d = {"name": n, "required": p.default is inspect.Parameter.empty}
            if not d["required"]:
                d["default"] = p.default if isinstance(p.default, (int, float, str, bool, type(None))) else repr(p.default)
            ps.append(d)
        return {"name": self.name, "call": self.call, "kind": self.kind, "section": self.section,
                "new_body": self.new_body, "params": ps, "doc": self.doc()}


_OPS: dict[str, Op] | None = None


def ops() -> dict[str, Op]:
    """Every public operation by name, in reference order."""
    global _OPS
    if _OPS is None:
        from . import checks, ops as _ops, shapelib
        out = {}
        for section, names, flags in _TABLE:
            for n in names.split():
                fn = getattr(checks, n, None) if section == "checks" else getattr(_ops, n)
                out[n] = Op(n, section, n, fn, fn.kind, **flags)
        for n, fn in shapelib.catalog().items():
            if n in out:
                raise RuntimeError(f"shape '{n}' has the name of an operation")
            out[n] = Op(n, "shapes", f"shapes.{n}", fn, fn.kind, new_body=True, toolbar=False)
        _OPS = out
    return _OPS


def get(name: str) -> Op:
    try:
        return ops()[name]
    except KeyError:
        raise KeyError(f"unknown operation '{name}'") from None


def top_level() -> list[str]:
    """Operations a script calls by their bare name (the rest live in namespaces: shapes.*)."""
    return [n for n, o in ops().items() if o.call == n]


def by_call(call: str) -> Op | None:
    """The operation a call in a script means ("box", "shapes.star"), or None."""
    o = ops().get(call)
    if o is not None and o.call == call:
        return o
    if "." in call:
        o = ops().get(call.rsplit(".", 1)[1])
        if o is not None and o.call == call:
            return o
    return None


NAMESPACES = ("shapes",)


def reference() -> str:
    """The operation reference: every call with its parameters and what it does."""
    lines = ["# Operation reference",
             "",
             "Generated from the operations table (`python tools/api_reference.py`); "
             "every call a script can make, with its parameters and defaults.",
             ""]
    for sec, title in SECTIONS.items():
        group = [o for o in ops().values() if o.section == sec]
        if not group:
            continue
        lines += [f"## {title}", ""]
        for o in group:
            lines.append(f"### `{o.signature()}`")
            lines.append("")
            d = o.doc()
            if d:
                lines += [d, ""]
    lines += _query_reference()
    return "\n".join(lines).rstrip() + "\n"


def _query_reference() -> list[str]:
    """The query references (methods, not steps): body.faces(...), body.edges(...) and their narrowing."""
    from . import refs, selectors
    lines = ["## Picking faces and edges by rule (references, not steps)", "",
             inspect.cleandoc(selectors.__doc__ or "").split("\n\n", 1)[1], ""]

    def entry(prefix, fn):
        sig = inspect.signature(fn)
        parts = [n if p.default is inspect.Parameter.empty else f"{n}={p.default!r}"
                 for n, p in sig.parameters.items() if n != "self" and p.kind != p.KEYWORD_ONLY]
        kw = [f"{n}={p.default!r}" for n, p in sig.parameters.items() if p.kind == p.KEYWORD_ONLY]
        args = ", ".join(parts + (["*"] + kw if kw else []))
        lines.extend([f"### `{prefix}({args})`", "", inspect.cleandoc(fn.__doc__ or ""), ""])
    entry("body.faces", refs.Handle.faces)
    entry("body.edges", refs.Handle.edges)
    for name in ("filter", "max", "min", "largest", "smallest", "nearest", "one"):
        entry(f"faces.{name}", getattr(selectors.FaceQuery, name))
    for name in ("filter", "longest", "shortest"):
        entry(f"edges.{name}", getattr(selectors.EdgeQuery, name))
    lines += ["`a | b` keeps both, `a - b` takes b's away (faces with faces, edges with edges, of one body).", ""]
    return lines


REFERENCE_PATH = pathlib.Path(__file__).resolve().parents[1] / "skills" / "openfusion-modeling" / "references" / "api.md"
