"""openfusion inspect / render: what a script built, by name, and a picture of it, from the
command line (how a person or a language model writing a script checks its work)."""
import json
import pathlib
import struct

import pytest

from openfusion.cli import main

EX = pathlib.Path(__file__).parent.parent / "examples" / "plate_post.ofs"


def test_inspect_lists_faces_edges_and_points_by_the_names_a_script_uses(capsys):
    assert main(["inspect", str(EX), "--json", "--points", "--body", "plate"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["ok"] and [b["id"] for b in info["bodies"]] == ["plate"]
    plate = info["bodies"][0]
    assert plate["bbox"]["size"] == [80, 40, 36] and plate["valid"] and plate["solids"] == 1
    top = next(f for f in plate["faces"] if f["name"] == "+Z")
    assert top["kind"] == "plane" and top["normal"] == [0, 0, 1]
    refs = {p["ref"]: p["at"] for p in top["points"]}
    assert refs['plate.face("+Z").hole("pin.side")'] == [32, 12, 6]
    assert refs['plate.face("+Z").mid("fil2(+X+Z)")'] == [39, 0, 6]
    names = {e["name"] for e in plate["edges"]}
    assert "-X-Z" in names and "+Z|fil1(+Z|post.side)" in names
    hole = next(f for f in plate["faces"] if f["name"] == "pin.side")
    assert hole["radius"] == 2.5 and hole["axis"] == [0, 0, 1]


def test_inspect_says_where_a_reference_lands_or_why_it_does_not(capsys):
    main(["inspect", str(EX), "--no-faces", "--no-edges", "--at", 'post.anchor("+Z")',
          "--at", 'plate.face("+Z").corner("+X+Y")'])
    out = capsys.readouterr().out
    assert 'at post.anchor("+Z"): origin (0, 0, 36)' in out
    assert 'no corner named "+X+Y"' in out and '"fil2(+X+Z)|fil2(+Y+Z)"' in out
    assert "BODY plate" in out and "probe_at_" not in out


def test_render_writes_a_png_of_the_views_asked_for(tmp_path, capsys):
    out = tmp_path / "v.png"
    assert main(["render", str(EX), "-o", str(out), "--view", "iso", "--view", "top", "--size", "200",
                 "--face", "plate:+Z", "--edge", "plate:-X-Z", "--at", 'plate.face("+Z").hole("pin.side")']) == 0
    data = out.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", data[16:24])
    assert (w, h) == (402, 200)                        # two views side by side
    assert "Wrote" in capsys.readouterr().out


def test_render_names_what_it_cannot_find(tmp_path):
    with pytest.raises(SystemExit, match="plate has no face '\\+Q'"):
        main(["render", str(EX), "-o", str(tmp_path / "x.png"), "--face", "plate:+Q"])
    with pytest.raises(SystemExit, match="no body 'nope'"):
        main(["render", str(EX), "-o", str(tmp_path / "x.png"), "--edge", "nope:+X+Z"])
