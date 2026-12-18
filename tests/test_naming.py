"""How faces and edges are named, checked on a real part: every face and every edge of every
body has a name of its own, and a name made under one size still finds its face under another."""
import collections
import pathlib

import pytest

from openfusion import Engine, topo

PIN = (pathlib.Path(__file__).parent / "data" / "pin_cut.ofs").read_text()


ENGINE = Engine()           # (one engine: steps already built come from its cache)


def run(src):
    r = ENGINE.run_source(src)
    assert r.ok, r.report()
    return r


@pytest.mark.limit(120)
def test_every_face_and_edge_of_the_testers_clip_has_its_own_name():
    # 116 steps of moves, joins, cuts, mirrors and fillets, built in the app
    r = run(PIN)
    for bid, b in r.bodies.items():
        if b.shape is None or b.kind == "profile":
            continue
        labels = b.face_labels()
        dup = [l for l, n in collections.Counter(labels).items() if n > 1]
        assert not dup, (bid, dup)
        assert not [l for l in labels if l.startswith("new") or ".new" in l], (bid, labels)
        efmap = topo.edge_face_map(b.shape)
        edges = [(e, b.edge_label(e, efmap)) for e, _ in efmap.items()]
        names = collections.Counter(l for _, l in edges)
        dup = [l for l, n in names.items() if n > 1 and not l.startswith("seam(")]
        assert not dup, (bid, dup)
        # each name finds its edge and only it; the name without ~k finds all of them
        for e, l in edges:
            if l.startswith("seam("):
                continue
            found = b.edges_named(l)
            assert len(found) == 1 and found[0].IsSame(e), (bid, l, len(found))
            if "~" in l:
                assert len(b.edges_named(l.rsplit("~", 1)[0])) == sum(1 for x in names if x.rsplit("~", 1)[0] == l.rsplit("~", 1)[0])


@pytest.mark.limit(120)
def test_a_mirror_joined_back_onto_its_source_gets_pieces_not_twins():
    # (the clip's pin: body24 is body22 mirrored, then joined with body22; both had a face that
    # came from body23's chamfer, and both used to be labelled "body23.chamfer1(rim-Z)")
    r = run(PIN)
    labels = [l for l in r.bodies["body24"].face_labels() if "chamfer1" in l]
    # each piece named by the face it borders that the other doesn't; the old numbers still work
    assert sorted(labels) == ["body23.chamfer1(rim-Z)[body22.side]", "body23.chamfer1(rim-Z)[side]"]
    b = r.bodies["body24"]
    assert len(b.faces_named("body23.chamfer1(rim-Z)#0")) == len(b.faces_named("body23.chamfer1(rim-Z)#1")) == 1


def test_rounding_several_edges_names_the_corners_and_the_chains():
    r = run('from openfusion import *\nb = box(length=30, width=20, height=10)\n'
            'f1 = fillet(body=b, edges=[b.edge("+X+Z"), b.edge("+Y+Z"), b.edge("+X+Y")], r=2)\n'
            'f2 = fillet(body=b, edges=[b.edge("-X-Y")], r=1)\n')
    labels = r.bodies["b"].face_labels()
    assert "f1(corner)" in labels                               # where the three roundings meet
    assert not [l for l in labels if "new" in l], labels
    # a fillet follows the smooth chain from the picked edge: those faces are its pieces
    r = run('from openfusion import *\nb = box(length=30, width=20, height=10)\n'
            'f1 = fillet(body=b, edges=[b.edge("+X+Y")], r=3)\n'
            'f2 = fillet(body=b, edges=[b.edge("+X+Z")], r=1)\n')
    labels = r.bodies["b"].face_labels()
    assert not [l for l in labels if "new" in l], labels
    assert any(l.startswith("f2(+X+Z)") for l in labels) and len([l for l in labels if l.startswith("f2(")]) >= 2


@pytest.mark.limit(120)
def test_an_edge_picked_out_of_several_between_the_same_faces():
    r = run(PIN)
    b = r.bodies["body24"]
    both = b.edges_named("body22.side|body23.chamfer1(rim-Z)[body22.side]")
    one, two = b.edges_named("body22.side|body23.chamfer1(rim-Z)[body22.side]~1"), b.edges_named("body22.side|body23.chamfer1(rim-Z)[body22.side]~2")
    assert len(both) == 2 and len(one) == len(two) == 1 and not one[0].IsSame(two[0])
    assert b.edges_named("body22.side|body23.chamfer1(rim-Z)[body22.side]~3") == []
    # in a step: ~1 rounds one, the plain name both
    r1 = ENGINE.run_source(PIN + 'fx = fillet(body=body24, edges=[body24.edge("body22.side|body23.chamfer1(rim-Z)[body22.side]~1")], r=0.3)\n')
    assert r1.ok, r1.report()
    r3 = ENGINE.run_source(PIN + 'fx = fillet(body=body24, edges=[body24.edge("body22.side|body23.chamfer1(rim-Z)[body22.side]~3")], r=0.3)\n')
    res = next(x for x in r3.results if x.name == "fx")
    assert res.status == "error" and "there are 2 edges between those faces now" in res.message


def test_first_piece_and_whole_face_name_the_same_face():
    # whether a cut splits a face depends on sizes: "#0" must still find it when it doesn't
    src = ('from openfusion import *\nplate = box(length=40, width=30, height=10)\n'
           'drill = cylinder(r=4, h=10, at=world.point(20, 15, 0))\ncut1 = cut(target=plate, tools=[drill])\n')
    r = run(src + 'pin = cylinder(r=1, h=3, at=plate.face("+Z#0").hole("drill.side#0"))\n')
    assert r.bodies["plate"].faces_named("+Z#0") == r.bodies["plate"].faces_named("+Z")
    assert topo.bbox(r.bodies["pin"].shape)[0][0] == pytest.approx(19)


def test_anchor_modifiers_apply_in_the_order_written():
    src = ('from openfusion import *\nb = box(length=10, width=10, height=10)\n'
           'p = sphere(r=0.1, at=b.anchor("-Z").flipped().offset(x=2, y=3, z=1))\n'     # floor, Z up: 1 into the box
           'q = sphere(r=0.1, at=b.anchor("-Z").offset(x=2, y=3, z=1).flipped())\n'     # 1 below, y as the -Z face's
           'r = sphere(r=0.1, at=b.anchor("+Z").offset(z=1).offset(z=1).spin(90).spin(-90))\n')
    res = run(src)
    o = lambda n: [round(float(v), 6) + 0 for v in res.bodies[n].anchor("origin").origin]
    assert o("p") == [7, 8, 1]
    assert o("q") == [7, 2, -1]
    assert o("r") == [5, 5, 12]
