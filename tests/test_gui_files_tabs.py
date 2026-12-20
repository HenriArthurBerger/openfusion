"""Browsing for files and parts open in tabs: the server side of File › Open / New / Save a
copy as in the browser (the page's own file browser), and one Session per tab."""
import json
import os
import pathlib
import threading
import urllib.error
import urllib.request

import pytest

from openfusion import scriptedit as se
from openfusion.gui.server import Session, make_handler
from openfusion.gui.workspace import NEW_PART, Host, NoDialog, Workspace

PART = NEW_PART + "b = box(length=4, width=4, height=4)\n"


@pytest.fixture
def folder(tmp_path):
    """A folder with parts, other files, a hidden folder and a sub-folder."""
    d = tmp_path / "work"
    d.mkdir()
    (d / "alpha.ofs").write_text(PART)
    (d / "Beta.ofs").write_text(PART.replace("4", "6"))
    (d / "notes.txt").write_text("not a part")
    (d / "secret.key").write_text("PRIVATE")
    (d / ".hidden").mkdir()
    (d / ".hidden" / "h.ofs").write_text(PART)
    (d / "sub").mkdir()
    (d / "sub" / "inner.ofs").write_text(PART)
    return d


@pytest.fixture
def ws(folder, tmp_path):
    return Workspace(Session(str(folder / "alpha.ofs")), support_dir=tmp_path / "support", parts_dir=tmp_path / "Parts")


# ---------------------------------------------------------------- tabs
def test_each_tab_is_its_own_part(ws, folder):
    a = ws.session
    b = ws.open(str(folder / "Beta.ofs"))
    assert [t["name"] for t in ws.tabs()] == ["alpha", "Beta"] and ws.session is b and a is not b
    assert a.engine is not b.engine
    # an edit goes to the tab's own file, with its own undo history
    b.write(b.text + "c = box(length=1, width=1, height=1)\n", "add c")
    assert "c = box" in (folder / "Beta.ofs").read_text() and "c = box" not in (folder / "alpha.ofs").read_text()
    assert a.state()["undo"] is None and b.state()["undo"] == "add c"
    # switching shows the other tab; the page notices (the version's first part changes)
    v = ws.version()
    ws.switch(a.doc_id)
    assert ws.session is a and ws.version().split(":")[0] != v.split(":")[0]
    st = ws.state()
    assert st["doc"] == a.doc_id and st["file"] == a.path and [t["active"] for t in st["tabs"]] == [True, False]
    # opening a part that is open already goes to its tab (also through another spelling of the path)
    assert ws.open(str(folder / "sub" / ".." / "Beta.ofs")) is b and len(ws.docs) == 2


def test_new_tabs_open_next_to_the_current_one_and_closing_picks_a_neighbour(ws, folder):
    a = ws.session
    c = ws.open(str(folder / "sub" / "inner.ofs"))
    ws.switch(a.doc_id)
    b = ws.open(str(folder / "Beta.ofs"))
    assert [s.path for s in ws.docs] == [a.path, b.path, c.path]
    ws.close(b.doc_id)                       # the tab to its right takes over
    assert ws.session is c
    ws.close()                               # the last one: the one to its left
    assert ws.session is a
    ws.close(a.doc_id)
    st = ws.state()
    assert ws.session is None and st["start"] and st["tabs"] == []
    with pytest.raises(se.EditError, match="closed"):
        ws.doc(a.doc_id)


def test_unsaved_tabs_are_marked(ws, folder, monkeypatch):
    s = ws.session
    s.recovery_dir = str(folder / "rescue")
    real = pathlib.Path.write_text

    def refuse(self, *a, **k):
        if str(self).startswith(s.path):
            raise PermissionError(13, "Permission denied")
        return real(self, *a, **k)
    monkeypatch.setattr(pathlib.Path, "write_text", refuse)
    monkeypatch.setattr("builtins.open", lambda *a, **k: (_ for _ in ()).throw(PermissionError(13, "Permission denied")))
    s.write(s.text + "# x\n", "comment")
    monkeypatch.undo()
    tab = ws.tabs()[0]
    assert tab["unsaved"] and "Not saved" in tab["save_error"] and tab["recovery"].endswith("alpha.ofs")


def test_save_as_carries_the_tab_on_in_the_copy(ws, folder):
    s = ws.session
    s.write(s.text + "d = box(length=2, width=2, height=2)\n", "add d")
    out = ws.file_action("/api/file/save_as", {"folder": str(folder / "sub"), "name": "alpha v2"})
    assert out["saved"] == str(folder / "sub" / "alpha v2.ofs") and ws.session is s and s.path == out["saved"]
    assert s.state()["undo"] == "add d"                        # the history came along
    s.write(s.text + "e = box(length=2, width=2, height=2)\n", "add e")
    assert "e = box" in (folder / "sub" / "alpha v2.ofs").read_text()
    assert "e = box" not in (folder / "alpha.ofs").read_text()  # the original stays as it was
    # a copy, staying where you are
    ws.file_action("/api/file/save_as", {"folder": str(folder), "name": "alpha v3.ofs", "open": False})
    assert (folder / "alpha v3.ofs").exists() and s.path == str(folder / "sub" / "alpha v2.ofs")


def test_save_as_asks_before_replacing_and_never_over_an_open_tab(ws, folder):
    b = ws.open(str(folder / "Beta.ofs"))
    ws.switch(ws.docs[0].doc_id)
    with pytest.raises(se.EditError, match="already exists"):
        ws.file_action("/api/file/save_as", {"folder": str(folder / "sub"), "name": "inner"})
    with pytest.raises(se.EditError, match="open in another tab"):
        ws.file_action("/api/file/save_as", {"folder": str(folder), "name": "Beta", "overwrite": True})
    assert "6" in (folder / "Beta.ofs").read_text() and b.path == str(folder / "Beta.ofs")
    ws.file_action("/api/file/save_as", {"folder": str(folder / "sub"), "name": "inner", "overwrite": True, "open": False})
    assert (folder / "sub" / "inner.ofs").read_text() == (folder / "alpha.ofs").read_text()


def test_new_part_in_a_picked_folder(ws, folder):
    out = ws.file_action("/api/file/new", {"folder": str(folder / "sub"), "name": "fresh"})
    assert out["opened"] == str(folder / "sub" / "fresh.ofs") and (folder / "sub" / "fresh.ofs").read_text() == NEW_PART
    assert len(ws.docs) == 2 and ws.session.path == out["opened"]
    with pytest.raises(se.EditError, match="already exists"):
        ws.file_action("/api/file/new", {"folder": str(folder / "sub"), "name": "inner"})
    with pytest.raises(se.EditError, match="no such folder"):
        ws.file_action("/api/file/new", {"folder": str(folder / "nowhere"), "name": "x"})


def test_open_several_at_once(ws, folder):
    out = ws.file_action("/api/file/open", {"paths": [str(folder / "Beta.ofs"), str(folder / "sub" / "inner.ofs"), str(folder / "notes.txt")]})
    assert [pathlib.Path(p).name for p in out["all"]] == ["Beta.ofs", "inner.ofs"] and len(ws.docs) == 3
    assert ws.session.path == str(folder / "sub" / "inner.ofs")
    with pytest.raises(se.EditError, match=".ofs"):
        ws.file_action("/api/file/open", {"paths": [str(folder / "notes.txt")]})
    with pytest.raises(se.EditError):
        ws.file_action("/api/file/open", {"paths": "not a list"})


# ---------------------------------------------------------------- browsing, and what it must never do
def test_browse_lists_folders_and_parts_only(ws, folder):
    d = ws.file_action("/api/file/browse", {"path": str(folder)})
    assert d["path"] == str(folder) and d["parent"] == str(folder.parent)
    assert [x["name"] for x in d["dirs"]] == ["sub"]                        # no hidden folders
    assert [x["name"] for x in d["files"]] == ["alpha.ofs", "Beta.ofs"]     # parts only, sorted without case
    assert d["files"][0]["open"] and not d["files"][1]["open"]
    assert d["crumbs"][-1] == {"name": "work", "path": str(folder)} and d["crumbs"][0]["path"] == "/"
    flat = json.dumps(d)
    assert "notes.txt" not in flat and "secret.key" not in flat and "PRIVATE" not in flat and "not a part" not in flat
    assert all(set(f) == {"name", "path", "size", "modified", "open"} for f in d["files"])  # names, never contents
    hidden = ws.file_action("/api/file/browse", {"path": str(folder), "hidden": True})
    assert ".hidden" in [x["name"] for x in hidden["dirs"]]


def test_browse_starts_somewhere_sensible_and_takes_a_part_path(ws, folder):
    assert ws.browse()["path"] == str(folder)                               # the open part's folder
    d = ws.browse(str(folder / "sub" / "inner.ofs"))
    assert d["path"] == str(folder / "sub") and d["picked"] == "inner.ofs"
    assert ws.browse(str(folder / "sub" / ".."))["path"] == str(folder)      # .. is resolved, not passed on
    assert ws.browse("~")["path"] == str(pathlib.Path.home())
    places = {p["label"] for p in ws.browse()["places"]}
    assert "Home" in places and "work" in places


@pytest.mark.parametrize("bad", ["", "   ", "bad\0path", 42, None])
def test_browse_refuses_what_isnt_a_folder_path(ws, bad):
    if bad is None:                       # no path: the default folder, not an error
        assert ws.file_action("/api/file/browse", {"path": None})["path"]
        return
    if bad in ("", "   "):
        assert ws.file_action("/api/file/browse", {"path": bad})["path"]     # treated as "no path"
        return
    with pytest.raises(se.EditError):
        ws.file_action("/api/file/browse", {"path": bad})


def test_browse_reports_missing_and_unreadable_folders(ws, folder):
    with pytest.raises(se.EditError, match="no such folder"):
        ws.browse(str(folder / "missing"))
    with pytest.raises(se.EditError, match="no such folder"):
        ws.browse(str(folder / "notes.txt"))       # a file that isn't a part: no listing, no contents
    locked = folder / "locked"
    locked.mkdir()
    locked.chmod(0)
    try:
        if os.access(locked, os.R_OK):             # running as root: permissions don't apply
            pytest.skip("permissions aren't enforced for this user")
        with pytest.raises(se.EditError, match="isn't allowed"):
            ws.browse(str(locked))
    finally:
        locked.chmod(0o755)


def test_links_named_ofs_never_reach_other_files(ws, folder):
    """A link called part.ofs that points at another file (a key, a config) is not listed,
    opened or written through."""
    (folder / "trap.ofs").symlink_to(folder / "secret.key")
    (folder / "link_ok.ofs").symlink_to(folder / "alpha.ofs")
    names = [f["name"] for f in ws.browse(str(folder))["files"]]
    assert "trap.ofs" not in names and "link_ok.ofs" in names
    with pytest.raises(se.EditError, match="isn't a .ofs part"):
        ws.open(str(folder / "trap.ofs"))
    with pytest.raises(se.EditError, match="isn't a .ofs part"):
        ws.file_action("/api/file/save_as", {"folder": str(folder), "name": "trap", "overwrite": True, "open": False})
    assert (folder / "secret.key").read_text() == "PRIVATE"
    with pytest.raises(se.EditError, match="already exists"):         # New never writes through a link either
        ws.file_action("/api/file/new", {"folder": str(folder), "name": "trap"})
    assert (folder / "secret.key").read_text() == "PRIVATE"


@pytest.mark.parametrize("name", ["../escape", "a/b", "a\\b", "c:d", ".dot", "", "nul\0byte"])
def test_names_stay_in_the_picked_folder(ws, folder, name):
    for act in ("new", "save_as"):
        with pytest.raises(se.EditError):
            ws.file_action(f"/api/file/{act}", {"folder": str(folder / "sub"), "name": name})
    assert not list(folder.parent.glob("*.ofs")) and sorted(p.name for p in (folder / "sub").iterdir()) == ["inner.ofs"]


def test_open_refuses_other_files(ws, folder):
    for p in (folder / "notes.txt", folder / "secret.key", folder / "sub"):
        with pytest.raises(se.EditError):
            ws.open(str(p))
    big = folder / "big.ofs"
    big.write_bytes(b"#" * (9 * 1024 * 1024))
    with pytest.raises(se.EditError, match="too big"):
        ws.open(str(big))


def test_recent_lists_only_parts(ws, folder, tmp_path):
    (tmp_path / "support").mkdir(exist_ok=True)
    (tmp_path / "support" / "recent.json").write_text(json.dumps([str(folder / "secret.key"), str(folder / "Beta.ofs"), 7]))
    assert [r["name"] for r in ws.recent()] == ["Beta"]


# ---------------------------------------------------------------- the desktop app: native dialogs, or the page's browser
class NoDialogHost(Host):
    def open_dialog(self):
        raise NoDialog()

    def save_dialog(self, default_name, kind):
        raise NoDialog()


class ManyHost(Host):
    def __init__(self, answer):
        self.answer = answer

    def open_dialog(self):
        return self.answer


def test_app_without_native_dialogs_falls_back_to_the_page(folder, tmp_path):
    ws = Workspace(Session(str(folder / "alpha.ofs")), host=NoDialogHost(), support_dir=tmp_path / "s", parts_dir=tmp_path / "P")
    assert ws.file_action("/api/file/open", {}) == {"browse": "open"}
    assert ws.file_action("/api/file/new", {}) == {"browse": "new"}
    assert ws.file_action("/api/file/save_as", {"choose": True}) == {"browse": "save_as"}


def test_native_open_dialog_can_pick_several(folder, tmp_path):
    ws = Workspace(host=ManyHost([str(folder / "alpha.ofs"), str(folder / "Beta.ofs")]), support_dir=tmp_path / "s")
    out = ws.file_action("/api/file/open", {})
    assert len(out["all"]) == 2 and [t["name"] for t in ws.tabs()] == ["alpha", "Beta"]


# ---------------------------------------------------------------- over HTTP
@pytest.fixture
def http(ws):
    srv = __import__("http.server").server.ThreadingHTTPServer(("127.0.0.1", 0), make_handler(ws))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    token = srv.RequestHandlerClass.token

    def call(path, body=None, headers=None, method=None, auth=True):
        h = {"X-OpenFusion-Token": token} if auth else {}
        h.update(headers or {})
        data = json.dumps(body or {}).encode() if method != "GET" else None
        req = urllib.request.Request(base + path, data=data, headers=h, method=method or "POST")
        return json.loads(urllib.request.urlopen(req).read())
    yield call, srv
    srv.shutdown()


def test_http_requests_go_to_the_tab_they_name(http, ws, folder):
    call, _ = http
    a = ws.session
    b = ws.open(str(folder / "Beta.ofs"))
    # the page still shows alpha (its request was sent before the switch): the step goes to alpha
    out = call("/api/apply", {"op": "box", "args": {"length": "2", "width": "2", "height": "2"}}, {"X-OpenFusion-Doc": a.doc_id})
    assert out["state"]["doc"] == a.doc_id and out["state"]["active"] is False and len(out["state"]["tabs"]) == 2
    assert "box(length=2" in (folder / "alpha.ofs").read_text() and "box(length=2" not in (folder / "Beta.ofs").read_text()
    # without the header: the active tab
    st = call("/api/state", method="GET")
    assert st["doc"] == b.doc_id and st["active"] is True
    # a tab that was closed: refused, nothing written
    call("/api/file/close", {"id": a.doc_id})
    with pytest.raises(urllib.error.HTTPError) as e:
        call("/api/apply", {"op": "box", "args": {"length": "2", "width": "2", "height": "2"}}, {"X-OpenFusion-Doc": a.doc_id})
    assert e.value.code == 409 and "closed" in json.loads(e.value.read())["error"]
    with pytest.raises(urllib.error.HTTPError) as e:
        call(f"/api/export_info", method="GET", headers={"X-OpenFusion-Doc": a.doc_id})
    assert e.value.code == 409
    # switching tabs
    c = ws.open(str(folder / "sub" / "inner.ofs"))
    out = call("/api/file/switch", {"id": b.doc_id})
    assert out["doc"] == b.doc_id and ws.session is b and c in ws.docs
    tabs = call("/api/file/tabs")["tabs"]
    assert [t["name"] for t in tabs] == ["Beta", "inner"] and [t["active"] for t in tabs] == [True, False]


def test_http_browse_is_only_for_the_app_on_this_computer(http, folder):
    call, srv = http
    assert [f["name"] for f in call("/api/file/browse", {"path": str(folder)})["files"]] == ["alpha.ofs", "Beta.ofs"]
    refused = [
        dict(auth=False),                                                    # no token: another site's page
        dict(headers={"X-OpenFusion-Token": "stale"}),                       # a token from an earlier run
        dict(headers={"Origin": "https://evil.example"}),                    # a page from elsewhere
        dict(headers={"Origin": "http://localhost.evil.example"}),
        dict(headers={"Host": f"evil.example:{srv.server_address[1]}"}),     # DNS rebinding
    ]
    for kw in refused:
        with pytest.raises(urllib.error.HTTPError) as e:
            call("/api/file/browse", {"path": str(folder)}, **kw)
        assert e.value.code == 403, kw
        assert "alpha" not in e.value.read().decode()
    # GET can't reach it, and bad paths come back as errors, not listings
    with pytest.raises(urllib.error.HTTPError) as e:
        call("/api/file/browse", method="GET")
    assert e.value.code == 404
    with pytest.raises(urllib.error.HTTPError) as e:
        call("/api/file/browse", {"path": str(folder / "secret.key")})
    assert e.value.code == 400 and "PRIVATE" not in e.value.read().decode()


# ---------------------------------------------------------------- launching
def test_launch_with_nothing_parts_or_a_folder(folder, tmp_path, capsys):
    from openfusion.gui.server import make_server, open_paths
    support = tmp_path / "support"
    srv, w = make_server(None, 0, support_dir=support)                      # nothing: the start screen
    srv.server_close()
    assert w.state()["start"] and w.state()["start_dir"] is None
    srv, w = make_server([str(folder / "alpha.ofs"), str(folder / "Beta.ofs")], 0, support_dir=support)
    srv.server_close()
    assert [t["name"] for t in w.tabs()] == ["alpha", "Beta"]                # each part in its own tab
    assert not (support / "recent.json").exists()                           # tests and tools don't fill the recent list
    srv, w = make_server([str(folder)], 0, support_dir=support)              # a folder: Open starts there
    srv.server_close()
    st = w.state()
    assert st["start"] and st["start_dir"] == str(folder)
    assert w.browse()["path"] == str(folder)
    with pytest.raises(SystemExit, match="openfusion new"):
        make_server([str(folder / "nope.ofs")], 0, support_dir=support)
    with pytest.raises(SystemExit, match=r"not an OpenFusion part"):
        make_server([str(folder / "notes.txt")], 0, support_dir=support)
    lenient = Workspace(support_dir=support)                                  # the app skips what it can't open
    assert open_paths(lenient, [str(folder / "notes.txt"), str(folder / "alpha.ofs")], strict=False) == [str(folder / "alpha.ofs")]
    assert "could not open" in capsys.readouterr().out


def test_a_busy_port_moves_to_the_next(folder, tmp_path):
    from openfusion.gui.server import make_server
    first, _ = make_server(None, 0, support_dir=tmp_path)
    port = first.server_address[1]
    try:
        second, _ = make_server(None, port, support_dir=tmp_path)
        assert second.server_address[1] != port
        second.server_close()
    finally:
        first.server_close()


def test_opening_builds_outside_the_workspace_lock(ws, folder, monkeypatch):
    """A big part takes minutes to build; the other tabs and the page's polling must not wait for it."""
    import openfusion.gui.server as server_mod
    real, seen = server_mod.Session, {}

    def other_request():
        seen["free"] = ws.lock.acquire(timeout=2)
        if seen["free"]:
            ws.lock.release()

    def building(path):
        t = threading.Thread(target=other_request)
        t.start()
        t.join()
        return real(path)
    monkeypatch.setattr(server_mod, "Session", building)
    ws.open(str(folder / "Beta.ofs"))
    assert seen["free"] and ws.session.path.endswith("Beta.ofs")
