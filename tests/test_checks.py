"""Checks: steps that read the model, change nothing, and fail when it isn't what was meant."""
import pytest

from openfusion import Engine

CASE = '''
from openfusion import *
case = box(length=80, width=50, height=30, origin="center_xy")
shell(case, 2, faces=[case.face("+Z")])
lid = box(length=75.6, width=45.6, height=3, origin="center_xy", at=case.anchor("+Z").offset(z=-3))
'''


def run(lines):
    return Engine().run_source(CASE + lines)


def result(r, name):
    return next(x for x in r.results if x.name == name)


def test_expect_passes_and_says_what_it_measured():
    r = run('ok = expect(case, solids=1, size=(80, 50, 30), volume=(10000, None), area=(1000, 50000), fits_in=(250, 210, 220))\n')
    assert r.ok, r.report()
    res = r.results[-1]
    assert res.op == "expect" and res.status == "ok"
    assert "1 solid" in res.message and "size 80 × 50 × 30" in res.message and "volume" in res.message
    assert "ok" not in r.bodies                         # a check makes no body (and returns None)


@pytest.mark.parametrize("call, words", [
    ("expect(case, size=(81, None, None))", "X size is 80 mm, expected 81"),
    ("expect(case, solids=2)", "it is 1 solid, expected 2"),
    ("expect(case, fits_in=(70, None, None))", "more than the 70 it must fit in"),
    ("expect(case, volume=1000)", "expected 1000 mm³ (±1%)"),
    ("expect(case, volume=(None, 100))", "expected … to 100 mm³"),
    ("expect(case, area=(1e6, None))", "expected 1000000 to … mm²"),
    ("clearance(lid, case, min=0.3)", "the gap is 0.2 mm"),
    ("clearance(lid, case, max=0.1)", "more than 0.1"),
    ("clearance(case, box(length=5, width=5, height=5, origin='center'), min=0)", "they overlap"),
    ("no_interference([case, lid, box(length=5, width=5, height=5, origin='center')])", "share"),
    ("min_wall(case, 2.5)", "thinnest wall is 2 mm"),
])
def test_failures_say_what_was_found(call, words):
    r = run(call + "\n")
    res = r.results[-1]
    assert res.status == "error", r.report()
    assert words in res.message, res.message
    assert not r.ok
    # a failed check leaves every body as it was, so later steps still build
    r2 = run(call + "\nfillet(case, edges=case.edges(along='Z').max('X'), r=1)\n")
    assert r2.results[-1].status == "ok", r2.report()


def test_passing_checks():
    r = run("clearance(lid, case, min=0.2, max=0.25)\n"
            "no_interference([lid, case])\n"
            "min_wall(case, 1.8)\n"
            "max_overhang(case, 45)\n")
    assert r.ok, r.report()
    msgs = [x.message for x in r.results[-4:]]
    assert "gap 0.2 mm" in msgs[0] and "1 pairs apart" in msgs[1]
    assert "spots checked" in msgs[2] and msgs[3].endswith("no overhang")
    # min=None allows overlap: "they must touch or overlap"
    r = run("probe = box(length=5, width=5, height=5, origin='center')\nclearance(probe, case, min=None, max=0)\n")
    assert r.ok and "they overlap by" in r.results[-1].message, r.report()
    r = run("probe = box(length=5, width=5, height=5, origin='center', at=world.point(0, 0, 100))\n"
            "clearance(probe, case, min=None, max=0)\n")
    assert r.results[-1].status == "error" and "more than 0" in r.results[-1].message


def test_warn_turns_a_failure_into_a_warning():
    r = run("expect(case, solids=3, warn=True)\n")
    assert r.results[-1].status == "warning" and r.ok
    assert "expected 3" in r.results[-1].warnings[0]


def test_overhang_and_thin_walls_name_the_faces():
    src = '''
from openfusion import *
base = box(length=20, width=20, height=5)
shelf = box(length=40, width=20, height=2, at=base.anchor("+Z").offset(x=10))
join(base, [shelf])
fin = box(length=0.6, width=20, height=10, at=base.anchor("+Z").offset(x=-9))
join(base, [fin])
'''
    r = Engine().run_source(src + "max_overhang(base, 45)\n")
    msg = r.results[-1].message
    assert r.results[-1].status == "error" and "overhangs more than 45°" in msg and "shelf.-Z" in msg
    ok = Engine().run_source(src + "max_overhang(base, 45, max_area=1e6)\n").results[-1]
    assert ok.status == "ok" and ok.message.startswith("max_overhang(base, 45°): overhang ")
    thin = Engine().run_source(src + "min_wall(base, 1.0)\n").results[-1]
    assert thin.status == "error" and "thinnest wall is 0.6 mm" in thin.message and "fin." in thin.message
    # a little thin area is allowed
    some = Engine().run_source(src + "min_wall(base, 1.0, allow=1e6)\n").results[-1]
    assert some.status == "ok" and "within allow=" in some.message


def test_bad_check_arguments():
    for call, words in [("clearance(lid, case, min=None)", "give min= or max="),
                        ("no_interference([case])", "two or more"),
                        ("min_wall(case, 0)", "must be positive"),
                        ("max_overhang(case, 95)", "between 0 and 90"),
                        ("expect(case, size=(1, 2))", "three values"),
                        ("expect(case, fits_in=(1, 2))", "three values"),
                        ("expect(case, volume=(1, 2, 3))", "number or (low, high)")]:
        res = run(call + "\n").results[-1]
        assert res.status == "error" and words in res.message, (call, res.message)
    prof = Engine().run_source("from openfusion import *\np = profile(rect=(4, 4))\nmin_wall(p, 1)\n").results[-1]
    assert prof.status == "error" and "not a solid" in prof.message


def test_checks_are_cached_like_any_step():
    eng = Engine()
    src = CASE + "expect(case, solids=1)\n"
    eng.run_source(src)
    again = eng.run_source(src)
    assert again.results[-1].cached and again.results[-1].message.startswith("expect(case)")
