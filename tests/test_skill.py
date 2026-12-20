"""The modeling skill (skills/openfusion-modeling): a valid Agent Skill whose pages are all
there and all reachable, and whose claims about the API are true: every complete script in it
builds, every call in every snippet (complete or not) uses real parameters, and its frame
table is the engine's."""
import ast
import pathlib
import re

import numpy as np
import pytest

import openfusion
from openfusion import Engine, registry

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "openfusion-modeling"
TEXT = (SKILL / "SKILL.md").read_text()
PAGES = {p.name: p.read_text() for p in sorted((SKILL / "references").glob("*.md"))}
ALL = {"SKILL.md": TEXT, **PAGES}


def frontmatter():
    head = TEXT.split("---")[1]
    return dict(re.findall(r"^(\w+): (.*)$", head, re.M))


def test_it_is_a_valid_agent_skill():
    fm = frontmatter()
    assert fm["name"] == SKILL.name and re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", fm["name"]) and len(fm["name"]) <= 64
    assert 0 < len(fm["description"]) <= 1024 and "<" not in fm["description"]
    assert len(fm.get("compatibility", "")) <= 500
    assert len(TEXT.splitlines()) < 500                 # (the spec's advice: details go in references/)


def test_every_page_it_points_to_is_there_and_every_page_is_reachable():
    for name, text in ALL.items():
        for ref in re.findall(r"`references/([\w.-]+\.md)`", text) + re.findall(r"`([\w-]+\.md)`", text):
            assert ref in PAGES or ref == "SKILL.md", f"{name} points to {ref}, which isn't there"
    routed = set(re.findall(r"`references/([\w.-]+\.md)`", TEXT))
    assert routed == set(PAGES), f"pages SKILL.md never sends anyone to: {set(PAGES) - routed}"
    # the MCP guide's topic list in SKILL.md is the real set of pages
    topics = re.search(r"openfusion_guide\(topic=\.\.\.\)`:\n(.*?)\n\n", TEXT, re.S).group(1)
    assert set(re.findall(r"`([\w-]+)`", topics)) == {p.removesuffix(".md") for p in PAGES}
    assert not (SKILL / "examples").exists()             # techniques in the pages, no template models


def test_the_api_at_a_glance_is_real():
    glance = re.search(r"## The API at a glance(.*?)\n## ", TEXT, re.S).group(1)
    for name in re.findall(r"`(?:shapes\.)?([a-z_]+)`", glance):
        if name in ("params", "component", "shapes", "world"):
            continue
        assert registry.by_call(name) or registry.by_call(f"shapes.{name}") or hasattr(openfusion, name), name


def blocks():
    for name, text in ALL.items():
        for m in re.finditer(r"```python\n(.*?)```", text, re.S):
            yield f"{name}:{text[:m.start()].count(chr(10)) + 1}", m.group(1)


COMPLETE = [(where, code) for where, code in blocks() if "from openfusion import *" in code]


def test_there_is_plenty_of_tested_code():
    assert len(COMPLETE) >= 40


@pytest.mark.parametrize("where, code", COMPLETE, ids=[w for w, _ in COMPLETE])
def test_every_complete_script_builds(where, code):
    r = Engine().run_source(code, path=where)
    assert r.ok, f"{where}\n{r.report()}"


def _calls(tree):
    """(operation, keyword names) for every call of an OpenFusion operation in a snippet."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        call = f.id if isinstance(f, ast.Name) else (
            f"{f.value.id}.{f.attr}" if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else None)
        op = registry.by_call(call) if call else None
        if op is not None:
            yield op, [k.arg for k in node.keywords if k.arg]


@pytest.mark.parametrize("where, code", list(blocks()), ids=[w for w, _ in blocks()])
def test_every_snippet_calls_real_parameters(where, code):
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        pytest.fail(f"{where}: not valid Python: {e}")
    for op, keywords in _calls(tree):
        params = set(op.params())
        bad = [k for k in keywords if k not in params]
        assert not bad, f"{where}: {op.call}() has no parameter {bad} (it has {sorted(params)})"


@pytest.mark.parametrize("anchor,x,y,z", [
    ("+Z", "+X", "+Y", "+Z"), ("-Z", "+X", "-Y", "-Z"), ("+X", "+Y", "+Z", "+X"),
    ("-X", "-Y", "+Z", "-X"), ("+Y", "-X", "+Z", "+Y"), ("-Y", "+X", "+Z", "-Y")])
def test_the_frame_table_is_the_engines(anchor, x, y, z):
    row = re.search(rf'^\| `"{re.escape(anchor)}"` \| [^|]+\| ([^|]+)\| ([^|]+)\| ([^|]+)\|', PAGES["placement.md"], re.M)
    assert row and [c.strip().strip("*").split()[0] for c in row.groups()] == [x, y, z]
    r = Engine().run_source('from openfusion import *\nb = box(length=10, width=10, height=10)\n')
    fr = r.bodies["b"].anchor(anchor)
    axis = {"+X": [1, 0, 0], "-X": [-1, 0, 0], "+Y": [0, 1, 0], "-Y": [0, -1, 0], "+Z": [0, 0, 1], "-Z": [0, 0, -1]}
    for got, want in ((fr.x, x), (fr.y, y), (fr.z, z)):
        assert np.allclose(got, axis[want]), (anchor, want, got)


def test_the_render_views_it_describes_are_the_engines():
    from openfusion.render import VIEWS
    assert VIEWS["front"][0] == (0, -1, 0) and VIEWS["right"][0] == (1, 0, 0) and VIEWS["top"][0] == (0, 0, 1)
    for v in re.findall(r"`--view (\w+)`", "\n".join(ALL.values())):
        assert v in VIEWS, v
