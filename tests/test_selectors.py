"""Query references: faces and edges picked by what they are."""
import numpy as np
import pytest

from openfusion import Engine, topo
from openfusion.document import Ctx, Feature

PART = '''
from openfusion import *
params(h=10 * mm)
plate = box(length=60, width=40, height=5, origin="center_xy")
boss = cylinder(r=6, h=P.h, at=plate.anchor("+Z"))
join(plate, [boss])
'''


def names(ctx, ref):
    body, items = ref.resolve(ctx)
    if items and items[0].ShapeType() == 4:          # faces
        return sorted(body.label_of(f) for f in items)
    efmap = topo.edge_face_map(body.shape)
    return sorted(body.edge_label(e, efmap) for e in items)


def test_faces_by_type_direction_position_and_size():
    from openfusion.document import load_source
    src = PART
    doc = load_source(src, "<t>")
    r = Engine().evaluate(doc)
    ns = {}
    from openfusion import document
    with document.Document("<t>") as d:
        exec(compile(src, "<t>", "exec"), ns)
        d.assign_names(ns)
    plate = ns["plate"]
    ctx = Ctx(dict(r.bodies), frozenset(), {}, d.features[0])
    assert names(ctx, plate.faces(type="cylinder")) == ["boss.side"]
    assert names(ctx, plate.faces(facing="+Z")) == ["+Z", "boss.+Z"]
    assert names(ctx, plate.faces(facing="Z")) == ["+Z", "-Z", "boss.+Z"]
    assert names(ctx, plate.faces(facing="+Z").max("Z")) == ["boss.+Z"]
    assert names(ctx, plate.faces(facing="+Z").min("Z")) == ["+Z"]
    assert names(ctx, plate.faces().largest()) == ["+Z", "-Z"] or names(ctx, plate.faces().largest()) == ["-Z"]
    assert names(ctx, plate.faces(type="plane").smallest()) == ["boss.+Z"]
    assert names(ctx, plate.faces(named="boss.*")) == ["boss.+Z", "boss.side"]
    assert names(ctx, plate.faces(facing=(1, 0, 0))) == ["+X"]
    assert names(ctx, plate.faces(type=["cylinder", "plane"], facing="-X")) == ["-X"]
    assert names(ctx, plate.faces(facing="+Z").one().anchor().owner().faces(facing="-Z")) == ["-Z"]
    # combining: | adds, - takes away
    assert names(ctx, plate.faces(facing="+X") | plate.face("-X")) == ["+X", "-X"]
    assert names(ctx, plate.faces(type="plane") - plate.faces(facing="Z")) == ["+X", "+Y", "-X", "-Y"]
    # a named face narrowed (any face reference can be)
    assert names(ctx, plate.face("+Z").filter(type="plane")) == ["+Z"]
    assert names(ctx, plate.face("+X").largest()) == ["+X"] and names(ctx, plate.face("+X").smallest()) == ["+X"]
    assert names(ctx, plate.face("+X").max("Z")) == ["+X"] and names(ctx, plate.face("+X").min("Z")) == ["+X"]
    assert names(ctx, plate.face("+X").one()) == ["+X"]
    assert names(ctx, plate.face("+X") - plate.face("-X")) == ["+X"]
    assert names(ctx, (plate.face("+X") | plate.face("-X")) - plate.face("+X")) == ["-X"]
    assert names(ctx, plate.faces(facing="Z").nearest(ns["boss"].anchor("+Z"))) == ["boss.+Z"]
    assert names(ctx, plate.face("-Z").nearest(ns["boss"].anchor("+Z"))) == ["-Z"]
    # edges: by type, direction, convexity, name, position, length
    assert names(ctx, plate.edges(type="circle")) == ["+Z|boss.side", "boss.+Z|boss.side"]
    assert len(names(ctx, plate.edges(along="Z"))) == 4                 # (not the boss's seam)
    assert names(ctx, plate.edges(convex=False)) == ["+Z|boss.side"]
    assert len(names(ctx, plate.edges(convex=True))) == 13
    assert names(ctx, plate.edges(named="boss.*")) == ["boss.+Z|boss.side"]
    assert names(ctx, plate.edges(type="circle").max("Z")) == ["boss.+Z|boss.side"]
    assert names(ctx, plate.edges(type="circle").min("Z")) == ["+Z|boss.side"]
    assert len(names(ctx, plate.edges(type="line").longest())) == 4
    assert len(names(ctx, plate.edges(type="line").shortest())) == 4
    assert names(ctx, plate.edges("+Z", kind="inner").filter(type="circle")) == ["+Z|boss.side"]
    assert names(ctx, plate.edges("+X").longest().max("Z")) == ["+X+Z"]
    assert names(ctx, plate.edges().filter(along="X").min("Z").max("Y")) == ["+Y-Z"]
    assert names(ctx, plate.edge("+X+Z").one()) == ["+X+Z"]
    assert names(ctx, plate.edge("+X+Z").filter(type="line")) == ["+X+Z"]
    assert names(ctx, plate.edges("+X").min("Z") | plate.edge("+X+Z")) == ["+X+Z", "+X-Z"]
    assert names(ctx, plate.edges("+X") - plate.edges("+X").min("Z").one()) == ["+X+Y", "+X+Z", "+X-Y"]
    assert names(ctx, plate.edges(type="circle").nearest(ns["boss"].anchor("+Z"))) == ["boss.+Z|boss.side"]
    assert names(ctx, plate.edges("+X").filter(type="line").longest()) == ["+X+Z", "+X-Z"]
    assert names(ctx, plate.edges("+X").filter(type="line").shortest().max("Y")) == ["+X+Y"]
    assert names(ctx, plate.edge("+X+Z").longest()) == ["+X+Z"] and names(ctx, plate.edge("+X+Z").shortest()) == ["+X+Z"]
    assert names(ctx, plate.edge("+X+Z").max("Z")) == ["+X+Z"] and names(ctx, plate.edge("+X+Z").min("Z")) == ["+X+Z"]
    assert names(ctx, plate.edge("+X+Z").nearest(ns["boss"].anchor("+Z"))) == ["+X+Z"]
    assert names(ctx, (plate.edge("+X+Z") | plate.edge("+X-Z")) - plate.edge("+X+Z")) == ["+X-Z"]


def test_queries_drive_operations_and_follow_parameters():
    src = PART + '''
hole(plate.faces(type="plane", facing="+Z").max("Z").anchor(), d=4)
fillet(plate, edges=plate.edges(along="Z"), r=2)
chamfer(plate, edges=plate.edges(convex=False), d=1)
top = extrude(plate.faces(facing="+Z").min("Z").one(), 1)
'''
    r = Engine().run_source(src)
    assert r.ok, r.report()
    # the hole went into the boss's top, whatever its height
    for h in (10, 25):
        r = Engine().run_source(src, overrides={"h": h})
        assert r.ok, r.report()
        lo, hi = topo.bbox(r.body("plate").shape)
        assert abs(hi[2] - (5 + h)) < 1e-6


def test_directions_are_the_bodys_own_unless_world():
    src = '''
from openfusion import *
b = box(length=10, width=20, height=30)
rotate(b, 90, axis="X")
fillet(b, edges=b.edges(along="Z"), r=1)
'''
    r = Engine().run_source(src)
    assert r.ok, r.report()
    # local Z edges are 30 long: rounding them leaves 30-long fillet faces
    fil = [f for f, n in r.body("b").face_names if n.name.startswith("fillet1(")]
    assert len(fil) == 4
    world_src = src.replace('along="Z"', 'along="Z", frame="world"')
    assert Engine().run_source(world_src).ok
    wf = [f for f, n in Engine().run_source(world_src).body("b").face_names if n.name.startswith("fillet1(")]
    lens = sorted(round(float(np.ptp([topo.bbox(f)[1] - topo.bbox(f)[0]])), 3) for f in wf)
    assert len(wf) == 4 and lens != sorted(round(float(np.ptp([topo.bbox(f)[1] - topo.bbox(f)[0]])), 3) for f in fil)


def test_a_query_that_finds_nothing_fails_and_lists_what_there_is():
    r = Engine().run_source(PART + 'fillet(plate, edges=plate.edges(type="curve"), r=1)\n')
    msg = r.results[-1].message
    assert r.results[-1].status == "error" and 'plate.edges(type="curve") matched no edge' in msg
    assert "+Z|boss.side (circle r=6)" in msg and "line along Z" in msg
    # an anchor on a query is strict: no quiet fallback to the body's origin
    r = Engine().run_source(PART + 'c = cylinder(r=1, h=2, at=plate.faces(type="sphere").anchor())\n')
    assert r.results[-1].status == "error" and 'plate.faces(type="sphere") matched no face' in r.results[-1].message
    r = Engine().run_source(PART + 'c = cylinder(r=1, h=2, at=plate.faces(type="sphere").corner(0))\n')
    assert r.results[-1].status == "error" and "no fallback" in r.results[-1].message
    r = Engine().run_source(PART + 'extrude(plate.faces(facing="Z").one(), 2)\n')
    assert "expected exactly one face, found 3" in r.results[-1].message
    r = Engine().run_source(PART + 'other = box(length=1, width=1, height=1)\n'
                            'fillet(plate, edges=plate.edges(along="Z") | other.edges(), r=1)\n')
    assert "a query combines edges of one body" in r.results[-1].message


@pytest.mark.parametrize("call, words", [
    ('plate.faces(type="round")', "type: one of plane"),
    ('plate.faces(facing="up")', "facing: use '+X'"),
    ('plate.faces(facing=(0, 0, 0))', "facing: use '+X'"),
    ('plate.faces(frame="mine")', "frame must be"),
    ('plate.faces(named=3)', "named: a face or edge name"),
    ('plate.faces(facing="Z", angle=95)', "angle: the tolerance"),
    ('plate.edges(convex="yes")', "convex: True"),
    ('plate.faces().max("W")', "max: use"),
    ('plate.faces().min("Z", frame="x")', "frame must be"),
    ('plate.faces().filter(along="Z")', "unexpected keyword"),
    ('plate.edges().filter(facing="Z")', "unexpected keyword"),
])
def test_mistakes_fail_on_their_own_line(call, words):
    r = Engine().run_source(PART + f"x = {call}\n")
    assert r.script_error and words in r.script_error, r.script_error


def test_query_text_and_signatures():
    from openfusion import document
    with document.Document("<t>") as d:
        ns = {}
        exec(compile(PART, "<t>", "exec"), ns)
        d.assign_names(ns)
    p = ns["plate"]
    assert repr(p.faces(type="plane", facing="+Z").max("Z").one()) == 'plate.faces(facing="+Z", type="plane").max("Z").one()'
    assert repr(p.edges("+Z", kind="outer", along="X")) == 'plate.edges("+Z", kind="outer", along="X")'
    assert repr(p.edges(convex=True) - p.faces().min("Z").edges()) == '(plate.edges(convex=True) - plate.faces().min("Z").edges("all"))'
    assert repr(p.faces().max((0, 0, 1), frame="world")) == 'plate.faces().max((0.0, 0.0, 1.0), frame="world")'
    assert repr(p.face("+Z").largest()) == 'plate.face("+Z").largest()'
    assert repr(p.faces().nearest(p.anchor("+Z"))) == 'plate.faces().nearest(plate.anchor("+Z"))'
    assert repr(p.edges().filter(type=("line", "circle"))) == "plate.edges(type=('line', 'circle'))"
    assert p.faces(type="plane").sig() == p.faces(type="plane").sig() != p.faces(type="cylinder").sig()
    assert p.edges(along="Z").sig() != p.edges(along="X").sig()
    # a query without filters is the plain reference it always was
    assert type(p.edges()).__name__ == "AllEdgesRef" and type(p.edges("+Z")).__name__ == "FaceEdgesRef"
    # cached like any step
    eng = Engine()
    src = PART + 'fillet(plate, edges=plate.edges(along="Z"), r=2)\n'
    eng.run_source(src)
    assert eng.run_source(src).results[-1].cached
