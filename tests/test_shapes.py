"""The shape library: every shape builds from its main size alone, names every face, and its
anchors, sizes and errors behave."""
import math

import numpy as np
import pytest

from openfusion import Engine, shapes, topo
from openfusion.shapelib import _SHAPES

ALL = sorted(_SHAPES)


def build(call):
    r = Engine().run_source(f"from openfusion import *\ns = {call}\n")
    return r, r.bodies.get("s")


@pytest.mark.parametrize("name", ALL)
def test_every_shape_from_its_main_size(name):
    import inspect
    main = next(iter(inspect.signature(_SHAPES[name]).parameters))
    r, b = build(f"shapes.{name}({main}=20)")
    assert r.ok, r.report()
    assert len(topo.solids(b.shape)) == 1 and topo.is_valid(b.shape)
    labels = b.face_labels()
    assert "face" not in labels, f"{name}: a face without a name: {labels}"
    params = dict(b.params)
    assert params[main] == 20 and len(params) >= 2          # the sizes worked out are recorded too
    for a in b.anchor_names():
        b.anchor(a)                                          # every anchor it lists resolves
    # the docstring names every face and anchor it has (an LLM reads it to use them)
    doc = _SHAPES[name].__doc__
    import re
    for lab in set(labels):
        assert lab in doc or re.sub(r"\d+", "{i}", lab) in doc, f"{name}: face {lab} isn't in its docstring"


@pytest.mark.parametrize("call, volume", [
    ("shapes.tube(d=20, length=50, wall=2)", math.pi * (10 ** 2 - 8 ** 2) * 50),
    ("shapes.capsule(d=10, length=30)", math.pi * 25 * 20 + 4 / 3 * math.pi * 125),
    ("shapes.dome(d=20)", 2 / 3 * math.pi * 1000),
    ("shapes.pyramid(base=20, h=30)", 20 * 20 * 30 / 3),
    ("shapes.pyramid(base=20, h=30, top=0.5)", 30 / 3 * (400 + 100 + 200)),
    ("shapes.rounded_rect(length=40, width=20, h=5, r=0)", 4000),
    ("shapes.rounded_rect(length=40, width=20, h=5, r=4)", (800 - (4 - math.pi) * 16) * 5),
    ("shapes.slot(length=40, w=10, h=2)", (30 * 10 + math.pi * 25) * 2),
    ("shapes.wedge(length=30, width=10, h=6)", 30 * 6 / 2 * 10),
    ("shapes.angle(leg=20, length=100, t=2)", (20 * 2 + 18 * 2) * 100),
    ("shapes.channel(width=20, height=10, length=100, t=2)", (20 * 2 + 2 * 8 * 2) * 100),
    ("shapes.i_beam(height=20, width=12, length=100, t=2, web=1.5)", (2 * 12 * 2 + 16 * 1.5) * 100),
    ("shapes.cross(size=30, arm=10, h=2)", (30 * 10 * 2 - 100) * 2),
])
def test_sizes(call, volume):
    r, b = build(call)
    assert r.ok, r.report()
    assert abs(topo.volume(b.shape) - volume) < 1e-6 * volume + 1e-6, (call, topo.volume(b.shape), volume)


def test_faces_are_where_their_names_say():
    def normal(b, name):
        return topo.face_outward_normal(b.faces_named(name)[0])
    _, p = build("shapes.pyramid(base=20, h=10)")
    assert normal(p, "s0")[0] > 0.5 and abs(normal(p, "s0")[1]) < 1e-9
    assert normal(p, "s1")[1] > 0.5
    _, w = build("shapes.wedge(length=30, h=6)")
    n = normal(w, "slope")
    assert n[2] > 0 and n[0] < 0 and abs(n[1]) < 1e-9
    assert normal(w, "+X")[0] > 0.99 and normal(w, "-Y")[1] < -0.99
    _, s = build("shapes.star(d=40)")
    tip = s.anchor("tip0").origin
    assert abs(tip[0] - 20) < 1e-9 and abs(tip[1]) < 1e-9
    _, k = build("shapes.keyhole(d=8)")
    assert abs(k.anchor("end").origin[1] + 8) < 1e-9 and k.anchor("end").origin[2] == 4
    _, t = build("shapes.tube(d=20)")
    assert topo.surface_kind(t.faces_named("inner")[0]) == "cylinder"
    _, bt = build("shapes.bottle(h=100)")
    lo, hi = topo.bbox(bt.shape)
    assert abs(hi[2] - 100) < 1e-9 and abs(bt.anchor("neck").origin[2] - 85) < 1e-9


def test_placement_spin_and_negative_height():
    r = Engine().run_source('from openfusion import *\n'
                            'plate = box(length=40, width=40, height=10, origin="center_xy")\n'
                            'k = shapes.keyhole(d=8, h=-3, at=plate.anchor("+Z"))\n'
                            'cut(plate, [k])\n'
                            's = shapes.star(d=20, spin=90, at=plate.anchor("+Z").offset(x=50))\n')
    assert r.ok, r.report()
    lo, hi = topo.bbox(r.body("k").shape)
    assert abs(lo[2] - 7) < 1e-9 and abs(hi[2] - 10) < 1e-9          # grew down into the plate
    assert abs(topo.volume(r.body("plate").shape) - (16000 - topo.volume(r.body("k").shape))) < 1e-6
    tip = r.body("s").anchor("tip0").origin
    assert abs(tip[0] - 50) < 1e-6 and abs(tip[1] - 10) < 1e-6      # tip 0 turned to +Y
    r = Engine().run_source("from openfusion import *\ns = shapes.star(40, -3)\n")
    assert r.ok and abs(topo.bbox(r.body("s").shape)[0][2] + 3) < 1e-9


def test_mirrored_shapes_swap_their_numbered_names():
    # a star is symmetric about XZ: its mirror image lands on it, and every tip, valley and side
    # must keep the name of the one it lands on (tip 1 at 72° comes from tip 4 at -72°)
    r = Engine().run_source("from openfusion import *\ns = shapes.star(d=40, points=5)\nm = mirror(s, plane='XZ')\n")
    assert r.ok, r.report()
    s, m = r.body("s"), r.body("m")
    for i in range(5):
        for a in (f"tip{i}", f"valley{i}"):
            assert np.allclose(m.anchor(a).origin, s.anchor(a).origin), a
        for side in (f"tip{i}_a", f"tip{i}_b"):
            assert np.allclose(topo.face_area_centroid(m.faces_named(side)[0])[1],
                               topo.face_area_centroid(s.faces_named(side)[0])[1]), side
    r = Engine().run_source("from openfusion import *\np = shapes.pyramid(base=20, sides=6)\nm = mirror(p, plane='XZ')\n")
    p, m = r.body("p"), r.body("m")
    for i in range(6):
        assert np.allclose(m.anchor(f"s{i}").origin, p.anchor(f"s{i}").origin)
        assert np.allclose(topo.face_area_centroid(m.faces_named(f"s{i}")[0])[1],
                           topo.face_area_centroid(p.faces_named(f"s{i}")[0])[1])


@pytest.mark.parametrize("call, words", [
    ("shapes.star(d=0)", "d must be more than 0"),
    ("shapes.star(d=10, points=2)", "points must be a whole number"),
    ("shapes.star(d=10, inner=1.2)", "inner is the valleys' radius"),
    ("shapes.slot(length=10, w=12)", "w (12) must be less than length"),
    ("shapes.rounded_rect(length=10, width=10, r=5)", "for fully round ends use shapes.slot"),
    ("shapes.keyhole(d=8, slot_w=9)", "must be less than the head's diameter"),
    ("shapes.keyhole(d=8, slot_len=1)", "must reach past the head's edge"),
    ("shapes.cross(size=10, arm=12)", "arm (12) must be less than size"),
    ("shapes.angle(leg=10, t=11)", "must be less than the legs"),
    ("shapes.channel(width=10, t=6)", "less than half the width"),
    ("shapes.i_beam(height=10, t=6)", "less than half the height"),
    ("shapes.i_beam(height=10, width=5, web=6)", "web (6) must be less than the width"),
    ("shapes.tube(d=10, wall=6)", "less than the radius"),
    ("shapes.capsule(d=10, length=5)", "must be at least d"),
    ("shapes.dome(d=10, h=6)", "at most half the diameter"),
    ("shapes.bottle(h=10, d=4, neck_d=5)", "neck_d (5) must be less than d"),
    ("shapes.bottle(h=10, neck_h=6, shoulder=5)", "must be less than h"),
    ("shapes.pyramid(base=10, sides=2)", "sides must be a whole number"),
    ("shapes.pyramid(base=10, top=1)", "top is a fraction"),
])
def test_impossible_sizes_say_why(call, words):
    r, _ = build(call)
    res = r.results[-1]
    assert res.status == "error" and words in res.message, (call, res.message)


def test_the_namespace():
    assert set(dir(shapes)) == set(ALL)
    assert "star" in repr(shapes)
    with pytest.raises(AttributeError, match="Did you mean shapes.star"):
        shapes.starr
    with pytest.raises(AttributeError):
        shapes.__wrapped__
    # every shape is in the operations table, under shapes.*
    from openfusion import registry
    assert {o.name for o in registry.ops().values() if o.section == "shapes"} == set(ALL)


def test_inspect_lists_the_sizes_a_shape_chose():
    from openfusion.modelinfo import format_text, inspect_model
    r, _ = build("shapes.bottle(h=120)")
    info = inspect_model(r)
    assert info["bodies"][0]["sizes"]["d"] == pytest.approx(42)
    assert "sizes: h=120, d=42, neck_d=14.7, neck_h=18, shoulder=16.8" in format_text(info)
