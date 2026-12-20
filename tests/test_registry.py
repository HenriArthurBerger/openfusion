"""The operations table: one entry per operation, and everything that lists operations reads it."""
import openfusion
from openfusion import Engine, registry, scriptedit
from openfusion.scriptedit import Script, auto_names, default_base, describe, insert_feature, set_args


def test_the_table_is_the_public_api():
    tops = registry.top_level()
    assert set(tops) <= set(openfusion.__all__)
    for n in tops:
        assert getattr(openfusion, n) is registry.get(n).fn
    assert "shapes" in openfusion.__all__
    # library shapes live under shapes.*, not at the top
    star = registry.get("star")
    assert star.call == "shapes.star" and "star" not in tops and star.new_body and not star.toolbar
    assert registry.by_call("shapes.star") is star and registry.by_call("star") is None
    assert registry.by_call("box").name == "box" and registry.by_call("shapes.box") is None
    assert registry.by_call("nothing") is None


def test_flags_and_kinds():
    ops = registry.ops()
    assert ops["box"].kind == "create" and ops["box"].new_body and ops["box"].creates
    assert ops["fillet"].kind == "modify" and not ops["fillet"].creates
    assert ops["pattern_rect"].kind == "group" and ops["pattern_rect"].creates
    assert ops["expect"].kind == "check" and ops["expect"].section == "checks" and not ops["expect"].toolbar
    assert ops["move"].kind == "modify"
    assert scriptedit.NEW_BODY == {n for n, o in ops.items() if o.new_body}
    assert scriptedit.CREATES == {n for n, o in ops.items() if o.creates}


def test_schema_and_reference():
    s = registry.get("box").schema()
    assert s["call"] == "box" and s["kind"] == "create"
    by = {p["name"]: p for p in s["params"]}
    assert by["length"]["required"] and by["origin"]["default"] == "corner"
    assert registry.get("star").signature().startswith("shapes.star(d, h=None, points=5")
    ref = registry.reference()
    for o in registry.ops().values():
        assert f"`{o.signature()}`" in ref
    try:
        registry.get("nope")
    except KeyError as e:
        assert "unknown operation" in str(e)
    else:
        raise AssertionError


def test_the_skill_reference_is_current():
    # python tools/api_reference.py regenerates it
    assert registry.REFERENCE_PATH.read_text(encoding="utf-8") == registry.reference()


def test_shapes_and_checks_stay_in_the_gui_subset():
    src = ('from openfusion import *\n'
           'plate = box(length=40, width=30, height=4)\n'
           's = shapes.star(d=20, at=plate.anchor("+Z"))\n'
           'expect(plate, solids=1)\n')
    sc = Script(src)
    assert sc.gui_ok
    assert [st.op for st in sc.features()] == ["box", "star", "expect"]
    assert auto_names(sc) == ["plate", "s", "expect1"]
    d = describe(src)
    assert d["gui"] and d["features"][1]["creates"] and not d["features"][2]["creates"]
    # the app adds a library shape: it's written as shapes.<name>, named body<n>
    out, name = insert_feature(src, "slot", {"length": "30", "at": 'plate.anchor("+Z")'})
    assert f"{name} = shapes.slot(length=30, at=plate.anchor(\"+Z\"))" in out
    assert default_base("slot") == "body" and default_base("expect") == "expect"
    out2 = set_args(out, "s", {"points": "6"})
    assert "shapes.star(d=20, at=plate.anchor(\"+Z\"), points=6)" in out2
    r = Engine().run_source(out2)
    assert r.ok, r.report()
    # a shape call inside another call is code, not a step of its own
    assert not Script("from openfusion import *\nx = join(box(length=1, width=1, height=1), [shapes.star(d=3)])\n").gui_ok
    # an attribute call that isn't a library shape isn't a step
    assert not Script("from openfusion import *\nx = shapes.nothing(1)\n").gui_ok
