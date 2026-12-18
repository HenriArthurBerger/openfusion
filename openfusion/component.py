"""Components: a function that builds a part, called as often as needed, each call's bodies
named after the call and placed as a unit.

    def thruster(r=4, length=12):
        bell = cone(r1=r, r2=0.6 * r, h=length)
        ring = torus(R=r, r=0.6, at=bell.anchor("-Z"))
        join(bell, tools=[ring])
        return bell

    engine_l = component(thruster, at=hull.anchor("-X").offset(x=10), r=5)
    engine_r = component(thruster, at=hull.anchor("-X").offset(x=-10), r=5)
    join(hull, tools=[engine_l.bell, engine_r.bell])

Inside the function, steps are named exactly as at the top of a script, by their variables;
the component puts its own name in front: `engine_l/bell`, `engine_l/ring`, `engine_l/join1`.
The component's name is the variable it is assigned to (or name="...", or the function's
name and a number for unassigned calls, in the order they are made). Components can call
components (`ship/engine_l/bell`).

The function builds its part around the origin, as if it were the only thing in the world:
`at=` (an anchor) and `spin=` then move everything it made so that its origin lands on that
anchor. A component may only create and change its own bodies; joining it to the rest of the
model happens after, outside it, through its parts: `engine_l.bell`, `engine_l["ring"]`.
"""
from __future__ import annotations

import sys

import numpy as np

from .document import current_doc
from .refs import GroupHandle, Handle

_COUNTERS_KEY = "_component_counters"


class Scope:
    def __init__(self, fn_name, explicit=None, parent=None):
        self.fn_name, self.explicit, self.parent = fn_name, explicit, parent
        self.features = []          # every feature recorded while the function ran (nested too)
        self.locals = {}            # the function's variables when it returned
        self.children = []          # components called inside this one
        self.name = None            # resolved when the script has run
        self.component = None
        self.place_feature = None   # the step that puts it at at=


class Component:
    """What component() returns: the part's bodies by the names they had in the function."""

    def __init__(self, scope, result):
        object.__setattr__(self, "_scope", scope)
        object.__setattr__(self, "result", result)       # whatever the function returned

    def _parts(self):
        return {k: v for k, v in self._scope.locals.items()
                if isinstance(v, (Handle, GroupHandle, Component)) and not k.startswith("_")}

    def __getattr__(self, name):
        parts = self._parts()
        if name in parts:
            return parts[name]
        raise AttributeError(f"component {self._scope.name or self._scope.fn_name} has no part '{name}' "
                             f"(it has: {', '.join(parts) or 'none'})")

    def __getitem__(self, name):
        return self.__getattr__(name)

    def __setattr__(self, name, value):
        raise AttributeError("a component's parts are fixed when it is built")

    def __dir__(self):
        return list(self._parts())

    @property
    def parts(self):
        return self._parts()

    def __repr__(self):
        return f"<component {self._scope.name or self._scope.fn_name}: {', '.join(self._parts())}>"


def _scopes(doc):
    if not hasattr(doc, "_scopes"):
        doc._scopes = []          # open scopes, innermost last
        doc._all_scopes = []      # every component called, in order
    return doc


def component(fn, *args, at=None, spin=0.0, name=None, **kwargs):
    """Build fn(*args, **kwargs) as a named, placed part. See the module's docstring."""
    if not callable(fn):
        raise TypeError("component() takes the function that builds the part first")
    doc = _scopes(current_doc())
    parent = doc._scopes[-1] if doc._scopes else None
    scope = Scope(getattr(fn, "__name__", "part"), name, parent)
    if parent is not None:
        parent.children.append(scope)
    doc._scopes.append(scope)
    doc._all_scopes.append(scope)
    start = len(doc.features)
    code = getattr(fn, "__code__", None)
    captured = {}

    def tracer(frame, event, arg):
        # the function's variables at the moment it returns: they name its steps
        if event == "return" and code is not None and frame.f_code is code and "done" not in captured:
            captured["locals"] = dict(frame.f_locals)
            captured["done"] = True
        return None
    old = sys.getprofile()
    sys.setprofile(tracer)
    try:
        result = fn(*args, **kwargs)
    finally:
        sys.setprofile(old)
        doc._scopes.pop()
    scope.features = doc.features[start:]
    scope.locals = captured.get("locals", {})
    if isinstance(result, dict):        # a function may also hand back its parts as a dict
        for k, v in result.items():
            scope.locals.setdefault(k, v)
    mine = set(id(f) for f in scope.features)
    # a component may change only what it made
    for f in scope.features:
        if f.kind != "modify":
            continue
        for h in _targets(f):
            base = _base_feature(h)
            if base is not None and id(base) not in mine:
                raise ValueError(f"component {scope.fn_name}() changes a body it didn't make (a {f.op} step on a "
                                 "body from outside it). Build the component's own parts, place it, then "
                                 "join, cut or move it against the rest of the model outside the component.")
    comp = Component(scope, result)
    scope.component = comp
    # (modify steps too: an extrude of a profile makes a body of its own; the placement step
    # moves whatever bodies with those names exist when it runs)
    made = [f for f in scope.features if f.kind in ("create", "group", "modify")]
    if (at is not None or spin) and made:
        from .ops import _place_parts
        h = _place_parts(body=[_handle_of(f) for f in made], at=at, spin=spin)
        scope.place_feature = h._feature
    return comp


def _targets(f):
    """The handle(s) of the body a modify step changes (as Feature.touches finds it)."""
    t = f.args[0] if f.args else (f.kwargs.get("body") or f.kwargs.get("target")
                                  or f.kwargs.get("edges") or f.kwargs.get("face"))
    out = []
    for x in (t if isinstance(t, (list, tuple)) else [t]):
        for _ in range(4):
            if isinstance(x, (Handle, GroupHandle)) or x is None:
                break
            if hasattr(x, "handle"):
                x = x.handle
            elif hasattr(x, "owner") and callable(x.owner):
                try:
                    x = x.owner()
                except Exception:
                    x = None
            elif hasattr(x, "face_ref"):
                x = x.face_ref
            elif hasattr(x, "a"):
                x = x.a
            else:
                x = None
        if isinstance(x, Handle):
            out.append(x)
    return out


def _base_feature(h):
    bf = getattr(h, "_body_feature", None)
    while isinstance(bf, Handle):
        bf = bf._body_feature
    return bf


def _handle_of(f):
    if f.kind == "group":
        return GroupHandle(f, Handle(f))
    return Handle(f)


def name_components(doc, namespace: dict, taken: set):
    """After the script ran: name every component call, then every step inside it."""
    scopes = getattr(doc, "_all_scopes", [])
    if not scopes:
        return
    by_comp = {}
    for k, v in namespace.items():
        if isinstance(v, Component) and not k.startswith("_"):
            by_comp.setdefault(id(v._scope), k)
    counters = {}
    for sc in scopes:                 # (in call order: a parent is named before its children)
        if sc.explicit:
            local = sc.explicit
        elif sc.parent is None and id(sc) in by_comp:
            local = by_comp[id(sc)]
        elif sc.parent is not None:
            local = next((k for k, v in sc.parent.locals.items()
                          if isinstance(v, Component) and v._scope is sc and not k.startswith("_")), None)
        else:
            local = None
        if local is None:
            n = counters.get((id(sc.parent), sc.fn_name), 0) + 1
            counters[(id(sc.parent), sc.fn_name)] = n
            local = f"{sc.fn_name}{n}"
        sc.name = f"{sc.parent.name}/{local}" if sc.parent is not None else local
        if sc.name in taken:
            raise ValueError(f"two components are both called '{sc.name}'; give one another name")
        taken.add(sc.name)
    for sc in scopes:
        if sc.place_feature is not None:
            sc.place_feature.name = f"{sc.name}/at"
            taken.add(sc.place_feature.name)
    # steps: innermost scope first (a step belongs to the deepest component that made it)
    owner = {}
    for sc in scopes:
        for f in sc.features:
            owner[id(f)] = sc          # later (deeper) scopes overwrite their parents
    for sc in scopes:
        mine = [f for f in sc.features if owner.get(id(f)) is sc]
        names_of = {}
        for k, v in sc.locals.items():
            if k.startswith("_"):
                continue
            feat = getattr(v, "_feature", None)
            if feat is not None and id(feat) not in names_of:
                names_of[id(feat)] = k
        counts = {}
        for f in mine:
            if f.name is not None:
                continue
            local = names_of.get(id(f))
            if local is None:
                n = counts.get(f.op, 0)
                while True:
                    n += 1
                    if f"{f.op}{n}" not in names_of.values():
                        break
                counts[f.op] = n
                local = f"{f.op}{n}"
            f.name = f"{sc.name}/{local}"
            taken.add(f.name)
    # the step that places each component: "<component>/at"
    for sc in scopes:
        if sc.place_feature is not None:
            sc.place_feature.name = f"{sc.name}/at"
            taken.add(sc.place_feature.name)


def expr_of(body_id: str, steps=()) -> str:
    """How a body is written in a script: 'engine_l/bell' -> 'engine_l.bell', a pattern's
    copy 'holes_2' -> 'holes[2]' (when 'holes' is a step)."""
    import re
    steps = set(steps)
    m = re.match(r"^(.+)_(\d+)$", body_id)
    if body_id not in steps and m and m.group(1) in steps:
        return expr_of(m.group(1), ()) + f"[{m.group(2)}]"
    return body_id.replace("/", ".")
