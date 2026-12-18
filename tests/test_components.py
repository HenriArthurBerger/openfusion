"""Components: a function that builds a part, called as often as needed, its bodies named after
the call and placed as a unit. And split pieces named by what split them, so names can be
written down from the script without building it."""
import numpy as np
import pytest

from openfusion import Engine, topo
from openfusion.modelinfo import body_expr

ENGINE = Engine()

THRUSTER = '''from openfusion import *

def thruster(r=4, length=12):
    bell = cone(r1=r, r2=0.6 * r, h=length)
    ring = torus(R=r * 0.8, r=0.8, at=bell.anchor("+Z").offset(z=-1))
    join(bell, tools=[ring])
    return bell

hull = box(length=60, width=30, height=12, origin="center")
'''


def run(src):
    r = ENGINE.run_source(src)
    assert r.ok, r.report()
    return r


def at(r, bid, anchor="origin"):
    return [round(float(v), 6) + 0 for v in r.bodies[bid].anchor(anchor).origin]


def test_a_components_steps_are_named_after_it_and_its_variables():
    r = run(THRUSTER + 'engine_l = component(thruster, r=4, at=hull.anchor("-X").offset(x=8))\n'
                       'engine_r = component(thruster, r=4, at=hull.anchor("-X").offset(x=-8))\n'
                       'spare = component(thruster, name="spare_engine")\n'
                       'component(thruster)\ncomponent(thruster)\n')
    names = [x.name for x in r.results]
    assert names[:6] == ["hull", "engine_l/bell", "engine_l/ring", "engine_l/join1", "engine_l/at", "engine_r/bell"]
    assert {"spare_engine/bell", "thruster1/bell", "thruster2/bell"} <= set(names)
    assert "spare/bell" not in names and "spare_engine/at" not in names        # (no at=: nothing to place)
    # placed: the component's origin on the anchor (-X face anchor: x runs along world -Y)
    assert at(r, "engine_l/bell") == [-30, -8, 0] and at(r, "engine_r/bell") == [-30, 8, 0]
    assert at(r, "spare_engine/bell") == [0, 0, 0]
    # the consumed ring went along: its design anchors are where the part is
    assert at(r, "engine_l/ring", "center")[0] == pytest.approx(-30 - 11)
    assert body_expr(r, "engine_l/bell") == "engine_l.bell"


def test_parts_are_reached_through_the_component_and_join_the_model():
    r = run(THRUSTER + 'engine_l = component(thruster, r=4, at=hull.anchor("-X").offset(x=8))\n'
                       'engine_r = component(thruster, r=4, at=hull.anchor("-X").offset(x=-8))\n'
                       'twin = join(hull, tools=[engine_l.bell, engine_r["bell"]])\n'
                       'nozzle_tip = sphere(r=1, at=engine_l.bell.anchor("+Z"))\n')
    labels = r.bodies["hull"].face_labels()
    assert "engine_l/bell.side[engine_l/bell.-Z]" in labels and "engine_r/bell.+Z" in labels
    # a component part's faces and edges work like any body's, from the body that absorbed them
    hull = r.bodies["hull"]
    assert hull.faces_named("engine_l/bell.+Z") and hull.edges_named("engine_l/bell.+Z|engine_l/bell.side[engine_l/bell.+Z]")
    assert at(r, "nozzle_tip") == [-42, -8, 0]
    assert len(topo.solids(hull.shape)) == 1


def test_components_nest_and_turn_with_spin():
    src = THRUSTER + '''
def pod(gap=10):
    left = component(thruster, r=3, at=world.point(0, gap / 2, 0))
    right = component(thruster, r=3, at=world.point(0, -gap / 2, 0))
    frame = box(length=4, width=gap + 8, height=4, origin="center")
    return frame

pods = component(pod, gap=12, at=hull.anchor("+Z"), spin=90)
'''
    r = run(src)
    names = {x.name for x in r.results}
    assert {"pods/left/bell", "pods/right/bell", "pods/frame", "pods/left/at", "pods/at"} <= names
    # pod's left engine sat at y=+6; turned 90 about the hull's +Z, it is at x=-6 on top of the hull
    assert at(r, "pods/left/bell") == [-6, 0, 6]
    assert body_expr(r, "pods/left/bell") == "pods.left.bell"


def test_a_component_may_only_change_what_it_made():
    r = ENGINE.run_source(THRUSTER + '''
def bad(target):
    hole_ = cylinder(r=1, h=50)
    cut(target, tools=[hole_])
    return hole_

b = component(bad, hull)
''')
    assert r.script_error and "changes a body it didn't make" in r.script_error


def test_component_names_hold_when_parameters_change():
    src = ('from openfusion import *\nparams({"r": 4})\n' + THRUSTER.split("\n", 1)[1]
           .replace("thruster(r=4", "thruster(r=P.r") +
           'e = component(thruster, r=P.r, at=hull.anchor("-X"))\nj = join(hull, tools=[e.bell])\n'
           'tip = sphere(r=0.5, at=hull.face("e/bell.+Z").anchor())\n')
    for r_ in (3, 4, 5.5):
        r = Engine().run_source(src, {"r": r_})
        assert r.ok, (r_, r.report())
        assert {x.name for x in r.results} >= {"e/bell", "e/ring", "e/join1", "e/at", "tip"}


def test_a_missing_part_says_which_parts_there_are():
    r = ENGINE.run_source(THRUSTER + 'e = component(thruster)\nx = e.nozzle\n')
    assert "has no part 'nozzle'" in r.script_error and "bell" in r.script_error


# ------------------------------------------------------- pieces named by what split them
def test_piece_names_can_be_written_down_from_the_script():
    r = run('from openfusion import *\n'
            'plate = box(length=80, width=40, height=6, origin="center_xy")\n'
            'a = box(length=4, width=60, height=10, origin="center", at=plate.anchor("+Z").offset(x=-20))\n'
            'b = box(length=4, width=60, height=10, origin="center", at=plate.anchor("+Z").offset(x=20))\n'
            'c = cut(plate, tools=[a, b])\n'
            'ring = cylinder(r=3, h=10, at=plate.anchor("+Z").offset(z=-5))\n'
            'd = cut(plate, tools=[ring])\n')
    labels = set(r.bodies["plate"].face_labels())
    # the top in three: left of slot a, between a and b (with the ring's hole in it), right of b
    assert {"+Z[a.-X]", "+Z[a.+X,b.-X]", "+Z[b.+X]"} <= labels, labels
    p = r.bodies["plate"]
    assert p.faces_named("+Z[a.+X]") == p.faces_named("+Z[a.+X,b.-X]")      # one bordering face is enough
    assert len(p.faces_named("+Z")) == 3


def test_a_piece_keeps_its_name_when_the_order_of_pieces_changes():
    # positions swap with a parameter; numbers by position would swap, names by splitter don't
    src = ('from openfusion import *\nparams({"xa": -20, "xb": 20})\n'
           'plate = box(length=80, width=40, height=6, origin="center_xy")\n'
           'a = box(length=4, width=60, height=10, origin="center", at=plate.anchor("+Z").offset(x=P.xa))\n'
           'b = box(length=8, width=60, height=10, origin="center", at=plate.anchor("+Z").offset(x=P.xb))\n'
           'c = cut(plate, tools=[a, b])\n'
           'mark = sphere(r=0.5, at=plate.face("+Z[a.-X]").anchor())\n')
    r1 = Engine().run_source(src, {"xa": -20, "xb": 20})
    r2 = Engine().run_source(src, {"xa": 20, "xb": -20})
    assert r1.ok and r2.ok
    # the piece beside a's -X wall: left of a in both
    x1, x2 = at(r1, "mark")[0], at(r2, "mark")[0]
    assert x1 < -22 and -16 < x2 < 18


# ------------------------------------------------------- names you can write before building
def test_profile_edges_and_what_is_built_from_them_have_names():
    r = run('from openfusion import *\n'
            'p = profile(points=[(0, 0), (10, 0), (8, 5), (2, 5)])\n'
            'e = extrude(p, 4)\n'
            'q = profile(rect=(10, 6), origin="center")\n'
            's0 = profile(rect=(30, 14), origin="center", at=world.anchor("YZ"))\n'
            's1 = profile(rect=(20, 10), origin="center", at=world.anchor("YZ").offset(z=30))\n'
            's2 = profile(rect=(6, 4), origin="center", at=world.anchor("YZ").offset(z=50))\n'
            'hull = loft(sections=[s0, s1, s2], ruled=True)\n'
            'tip = loft(sections=[s1, s2])\n')
    # a polygon's edge i runs from point i to the next; a rectangle's are its sides
    assert sorted(r.bodies["e"].face_labels()) == ["end", "side(e0)", "side(e1)", "side(e2)", "side(e3)", "start"]
    # (the step's variable is the solid it made, not the profile it was made from)
    assert r.bodies["e"].kind != "profile"
    hull = r.bodies["hull"]
    assert {"side(-Y)#0", "side(+X)#0", "side(+Y)#1", "side(-X)#1", "start", "end"} <= set(hull.face_labels())
    # a ruled loft between straight-sided sections has true flat sides: points and sketches work on them
    assert all(topo.surface_kind(f) == "plane" for f in topo.faces(hull.shape))
    assert {"side(-Y)", "side(+Y)", "side(+X)", "side(-X)"} <= set(r.bodies["tip"].face_labels())


def test_an_extrude_of_a_profile_is_its_own_body_and_can_be_patterned_and_placed():
    r = run('from openfusion import *\n'
            'def fin(h=5):\n'
            '    blade = extrude(profile(points=[(0, 0), (4, 0), (0, h)]), 1)\n'
            '    return blade\n'
            'base = box(length=40, width=10, height=4)\n'
            'f = component(fin, at=base.anchor("+Z").offset(x=-15))\n'
            'fs = pattern_rect(f.blade, x=(4, 10), frame="world")\n'
            'j = join(base, tools=[fs])\n')
    b = r.bodies["base"]
    assert len(topo.solids(b.shape)) == 1
    assert topo.bbox(b.shape)[1][2] == pytest.approx(5)        # the flat fins lie on the top, 1 thick
    assert topo.volume(b.shape) == pytest.approx(40 * 10 * 4 + 4 * 0.5 * 4 * 5 * 1)   # four fins
    assert r.bodies["f/blade"].role == "removed"


def test_level_turns_an_anchors_x_toward_a_world_axis():
    r = run('from openfusion import *\n'
            'w = loft(sections=[profile(rect=(20, 10), origin="center", at=world.anchor("YZ")),\n'
            '                   profile(rect=(10, 4), origin="center", at=world.anchor("YZ").offset(z=40))], ruled=True)\n'
            'a = sphere(r=0.1, at=w.face("side(+Y)").anchor().level().offset(x=5))\n'
            'b = sphere(r=0.1, at=w.face("side(+Y)").anchor().offset(x=5))\n')
    pa, pb = r.bodies["a"].anchor("origin").origin, r.bodies["b"].anchor("origin").origin
    centre = r.bodies["w"].faces_named("side(+Y)")
    c = topo.face_area_centroid(centre[0])[1]
    assert pa[0] - c[0] == pytest.approx(5 * np.cos(np.arctan(3 / 40)), abs=1e-6)     # 5 along the slope, toward +X
    assert abs(pb[0] - c[0]) < 1e-6                                                 # (the face's own X is across it)


def test_inspect_lists_loose_pieces():
    from openfusion.modelinfo import format_text, inspect_model
    r = ENGINE.run_source('from openfusion import *\na = box(length=10, width=10, height=10)\n'
                          'b = box(length=2, width=2, height=2, at=world.point(20, 0, 0))\n'
                          'j = join(a, tools=[b])\n')
    info = inspect_model(r, bodies=["a"], faces=False, edges=False)
    assert info["bodies"][0]["solids"] == 2 and info["bodies"][0]["pieces"][1]["volume"] == 8
    assert "piece 1: volume 8  box (20, 0, 0) to (22, 2, 2)" in format_text(info)
