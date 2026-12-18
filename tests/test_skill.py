"""The modeling skill (skills/openfusion-modeling): a valid Agent Skill, its pages and examples
all there, and what it says about the API true: its scripts build, its frame tables match the
engine, every call it lists exists."""
import pathlib
import re

import numpy as np
import pytest

import openfusion
from openfusion import Engine

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "openfusion-modeling"
TEXT = (SKILL / "SKILL.md").read_text()
ALL = "\n".join(p.read_text() for p in [SKILL / "SKILL.md", *sorted((SKILL / "references").glob("*.md"))])


def frontmatter():
    head = TEXT.split("---")[1]
    return dict(re.findall(r"^(\w+): (.*)$", head, re.M))


def test_it_is_a_valid_agent_skill():
    fm = frontmatter()
    assert fm["name"] == SKILL.name and re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", fm["name"]) and len(fm["name"]) <= 64
    assert 0 < len(fm["description"]) <= 1024 and "<" not in fm["description"]
    assert len(fm.get("compatibility", "")) <= 500
    assert len(TEXT.splitlines()) < 500                 # (the spec's advice: details go in references/)


def test_every_page_and_example_it_points_to_is_there():
    for ref in set(re.findall(r"`((?:references|examples)/[\w.-]+)`", ALL)):
        assert (SKILL / ref).is_file(), ref
    for ex in re.findall(r"`(\w+\.ofs)`", TEXT):
        assert (SKILL / "examples" / ex).is_file(), ex


def test_the_skills_examples_are_the_repositorys():
    for p in (SKILL / "examples").glob("*.ofs"):
        assert p.read_text() == (ROOT / "examples" / p.name).read_text(), f"skills/.../examples/{p.name} is out of date"


def test_every_call_it_lists_exists():
    calls = re.search(r"Main calls.*?\n\n", TEXT, re.S).group(0)
    names = {n for group in re.findall(r"`([\w/]+)[(`]", calls) for n in group.split("/")}
    assert len(names) > 25 and {"join", "cut", "revolve"} <= names
    missing = [n for n in names if not hasattr(openfusion, n)]
    assert not missing, missing


def blocks(text):
    return re.findall(r"```python\n(.*?)```", text, re.S)


def run(src):
    r = Engine().run_source(src)
    assert r.ok, r.report()
    return r


def test_its_scripts_build():
    b = blocks(TEXT)
    run(b[0])                                                            # the script
    hull = 'from openfusion import *\nhull = box(length=80, width=30, height=20, origin="center")\n'
    r = run(hull + b[1])                                                 # the component
    assert "main/collar.side" in " ".join(r.bodies["hull"].face_labels())
    big = (SKILL / "references" / "big-models.md").read_text()
    r = run(hull + blocks(big)[0])
    assert len(openfusion.topo.solids(r.bodies["hull"].shape)) == 1


@pytest.mark.parametrize("anchor,x,y,z", [
    ("+Z", "+X", "+Y", "+Z"), ("-Z", "+X", "-Y", "-Z"), ("+X", "+Y", "+Z", "+X"),
    ("-X", "-Y", "+Z", "-X"), ("+Y", "-X", "+Z", "+Y"), ("-Y", "+X", "+Z", "-Y")])
def test_the_frame_table_is_the_engines(anchor, x, y, z):
    row = re.search(rf'^\| `"{re.escape(anchor)}"` \| ([^|]+)\| ([^|]+)\| ([^|]+)\|', TEXT, re.M)
    assert row and [c.strip().strip("*").split()[0] for c in row.groups()] == [x, y, z]
    r = run('from openfusion import *\nb = box(length=10, width=10, height=10)\n')
    fr = r.bodies["b"].anchor(anchor)
    axis = {"+X": [1, 0, 0], "-X": [-1, 0, 0], "+Y": [0, 1, 0], "-Y": [0, -1, 0], "+Z": [0, 0, 1], "-Z": [0, 0, -1]}
    for got, want in ((fr.x, x), (fr.y, y), (fr.z, z)):
        assert np.allclose(got, axis[want]), (anchor, want, got)
