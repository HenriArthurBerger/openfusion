"""Every step leaves sound solids, and says so at once if the kernel couldn't.

The tester's bracket: a boss joined onto a bar (join7) came out of the face merge as a broken
solid, which looked fine until a 0.2 mm cut (cut13) on it made floating disks and a cone."""
from OCP.BRep import BRep_Builder
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeSolid
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.TopoDS import TopoDS_Shell

from openfusion import Engine, topo
from openfusion.document import Ctx

BRACKET = '''from openfusion import *

body1 = box(length=200, width=7.6, height=25, at=world.anchor("XY").offset(x=20))
fillet1 = fillet(body=body1, edges=[body1.edge("+Y-Z")], r=6.6)
body2 = box(length=12, width=150, height=15, at=world.anchor("XY").offset(x=70, y=-20))
body3 = box(length=12, width=150, height=15, at=world.anchor("XY").offset(x=85, y=-20))
move1 = move(body=body3, to=body1.face("-Y").mid("-Z"), point=body3.face("-Y").corner("-X-Z"))
move2 = move(body=body2, to=world.point(120, 0, 0), point=body2.face("-Y").corner("+X-Z"))
move3 = move(body=[body2, body3], dy=-15)
move4 = move(body=body2, rz=-25, pivot=body2.face("+Z").corner("+X+Y"))
move5 = move(body=body3, rz=25, pivot=body3.face("+Z").corner("-X+Y"))
move6 = move(body=[body2, body3], dy=-5, frame="world")
body4 = cylinder(r=10, h=-15, at=body3.face("+Z").corner("-X+Y"))
move7 = move(body=body1, dy=8, dz=4, rx=-15, pivot=body1.face("+X").corner("-Y-Z"))
extrude1 = extrude(face=body3.face("-Z"), distance=2, op="new")
extrude2 = extrude(face=body2.face("-Z"), distance=2, op="new")
extrude3 = extrude(face=body4.face("+Z"), distance=2, op="new")
join1 = join(target=body3, tools=[extrude1])
join2 = join(target=body4, tools=[extrude3])
join3 = join(target=body2, tools=[extrude2])
cut1 = cut(target=body3, tools=[body2, body1], keep_tools=True)
cut2 = cut(target=body2, tools=[body1], keep_tools=True)
move8 = move(body=body1, dy=20, rx=10, frame="world")
extrude4 = extrude(face=body2.face("-Y"), distance=4)
fillet2 = fillet(body=body2, edges=[body2.edge("+X|extrude4.end")], r=4)
fillet3 = fillet(body=body3, edges=[body3.edge("-X-Y")], r=4)
fillet4 = fillet(body=body3, edges=[body3.edge("+Z#0|body1.-Y")], r=2)
fillet5 = fillet(body=body2, edges=[body2.edge("+Z#1|body1.-Y")], r=2)
cut3 = cut(target=body2, tools=[body1], keep_tools=True)
cut4 = cut(target=body3, tools=[body1])
fillet6 = fillet(body=body3, edges=[body3.edge("+Z#1|body1.-Y#1")], r=2)
fillet7 = fillet(body=body2, edges=[body2.edge("+Z#2|body1.-Y#1")], r=2)
extrude5 = extrude(face=body2.face("+Y"), distance=12)
extrude6 = extrude(face=body3.face("+Y"), distance=12)
join4 = join(target=body2, tools=[body4], keep_tools=True)
join5 = join(target=body4, tools=[body3])
body5 = cylinder(r=6, h=-20, at=body2.face("body4.-Z").arc("body4.side#0"))
cut5 = cut(target=body2, tools=[body5], keep_tools=True)
cut6 = cut(target=body4, tools=[body5])
body6 = cylinder(r=10, h=-8.5, at=body2.face("body4.-Z").hole("body5.side"))
cut7 = cut(target=body2, tools=[body6])
body7 = cylinder(r=10, h=-8.5, at=body4.face("extrude1.end").hole("body5.side"))
cut8 = cut(target=body4, tools=[body7])
move9 = move(body=[body4, body2], dz=-4.5)
body8 = box(length=67.5, width=10, height=37.5, at=world.point(120, 150, 0), spin=270)
cut9 = cut(target=body2, tools=[body8], keep_tools=True)
move10 = move(body=body8, dy=-10)
cut10 = cut(target=body4, tools=[body8])
body9 = cylinder(r=10, h=-8.5, at=body4.face("body3.+Z#2").arc("body5.side#0"))
join6 = join(target=body4, tools=[body9])
body10 = cylinder(r=10, h=-8.5, at=body2.face("extrude3.end").arc("body5.side"))
join7 = join(target=body2, tools=[body10])
body11 = cylinder(r=5, h=-25, at=body4.face("body9.-Z").arc("side"))
cut11 = cut(target=body4, tools=[body11])
body12 = cylinder(r=5, h=-10, at=body2.face("body10.-Z").arc("body10.side#0"), spin=-153.435)
cut12 = cut(target=body2, tools=[body12])
body13 = cylinder(r=10, h=-.2, at=body2.face("body6.+Z").anchor(), spin=-45)
cut13 = cut(target=body2, tools=[body13])
'''


def test_the_bracket_stays_sound_at_every_step():
    lines = BRACKET.strip().splitlines()
    e = Engine()
    for upto in (lines.index(next(l for l in lines if l.startswith("join7"))) + 1, len(lines)):
        r = e.run_source("\n".join(lines[:upto]) + "\n")
        assert r.ok, r.report()
        assert not any(x.status != "ok" for x in r.results), r.report()
        for name, b in r.bodies.items():
            assert topo.is_valid(b.shape), (lines[upto - 1], name)
    before = e.run_source("\n".join(lines[:-1]) + "\n").bodies["body2"]
    after = r.bodies["body2"]
    removed = topo.volume(before.shape) - topo.volume(after.shape)
    # the 0.2 mm disk (r 10) less the part of it over the hole and past the boss's edge
    assert 30 < removed < 3.1416 * 100 * 0.2, removed
    assert len(topo.solids(after.shape)) == 1


def _open_box():
    fs = topo.faces(BRepPrimAPI_MakeBox(10, 10, 10).Shape())
    sh, bb = TopoDS_Shell(), BRep_Builder()
    bb.MakeShell(sh)
    for f in fs[:5]:                                    # a lid missing: not a closed solid
        bb.Add(sh, f)
    return BRepBuilderAPI_MakeSolid(sh).Solid()


def test_a_step_that_breaks_a_solid_says_so():
    r = Engine().run_source("from openfusion import *\nb = box(length=10, width=10, height=10)\n")
    good = r.bodies["b"]
    ctx = Ctx({"b": good}, frozenset(), {}, None)
    ctx.put(good.evolve(shape=_open_box()))
    assert len(ctx.warnings) == 1 and "b came out of this step as a broken solid" in ctx.warnings[0]
    # already broken coming in: not blamed on this step again
    ctx2 = Ctx({"b": good.evolve(shape=_open_box())}, frozenset(), {}, None)
    ctx2.put(good.evolve(shape=_open_box()))
    assert ctx2.warnings == []


# ------------------------------------------------------------- booleans the kernel gets wrong
import pathlib                                                   # noqa: E402

import pytest                                                    # noqa: E402

from openfusion import ops                                       # noqa: E402

PIN = (pathlib.Path(__file__).parent / "data" / "pin_cut.ofs").read_text()


@pytest.mark.limit(180)
def test_a_pin_exactly_filling_its_hole_still_cuts(monkeypatch):
    # The tester's clip: the mirrored pin's shaft is the hole's own cylinder (same axis, r 5),
    # and its chamfered head reaches past it. The kernel's cut silently removed 0.02 mm³ instead
    # of the head's 43; the check sees points of the head still inside the part and redoes it.
    r = Engine().run_source(PIN)
    assert r.ok, r.report()
    res = next(x for x in r.results if x.name == "cut19")
    assert res.status == "ok" and res.info.get("boolean_tolerance") == 1e-2
    before = Engine().run_source(PIN.replace("cut19 = cut(", "# cut19 = cut(")).bodies["body4"]
    removed = topo.volume(before.shape) - topo.volume(r.bodies["body4"].shape)
    assert 42.5 < removed < 43.0, removed
    assert topo.is_valid(r.bodies["body4"].shape)
    # without the retries the same cut is caught and reported, not passed off as done
    monkeypatch.setattr(ops, "FUZZY_LADDER", (ops.FUZZY,))
    r2 = Engine().run_source(PIN)
    res2 = next(x for x in r2.results if x.name == "cut19")
    assert res2.status == "warning" and "couldn't do this cut correctly" in " ".join(res2.warnings)


def _solid(src, name):
    r = Engine().run_source("from openfusion import *\n" + src)
    assert r.ok, r.report()
    return r.bodies[name].shape


def test_coincident_curved_faces_are_spotted_and_planes_are_not():
    plate = _solid('p = box(length=40, width=40, height=10, at=world.point(-20, -20, 0))\n'
                   'd = cylinder(r=5, h=10)\nc = cut(target=p, tools=[d])\n', "p")
    snug = _solid('pin = cylinder(r=5, h=14, at=world.point(0, 0, -2))\n', "pin")
    loose = _solid('pin = cylinder(r=4.9, h=14, at=world.point(0, 0, -2))\n', "pin")
    beside = _solid('b = box(length=10, width=10, height=10, at=world.point(20, -5, 0))\n', "b")  # flush with a side
    assert ops.coincident_faces(plate, [snug])
    assert not ops.coincident_faces(plate, [loose])
    assert not ops.coincident_faces(plate, [beside])


def test_the_boolean_check_counts_points_a_result_has_wrong():
    block = _solid('b = box(length=20, width=20, height=20)\n', "b")
    tool = _solid('t = box(length=10, width=10, height=40, at=world.point(5, 5, -10))\n', "t")
    good = BRepAlgoAPI_Cut(block, tool).Shape()
    w, n = ops.boolean_mismatches("cut", block, [tool], good)
    assert w == 0 and n > 50
    w, n = ops.boolean_mismatches("cut", block, [tool], block)              # "cut" that removed nothing
    assert w == n and n > 50
    w, n = ops.boolean_mismatches("join", block, [tool], block)
    assert w > 50
    w, n = ops.boolean_mismatches("intersect", block, [tool], BRepAlgoAPI_Common(block, tool).Shape())
    assert w == 0 and n > 50
