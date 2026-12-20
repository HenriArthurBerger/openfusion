"""The document the app is working on, and switching between documents.

In the browser (`openfusion gui part.ofs`) there is always exactly one document.
In the desktop app a Workspace starts empty (the start screen) and the app's
Host supplies native Open/Save dialogs, so the same server can open, create and
switch parts, remember recent files and save exports where the user chooses.
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import threading
import time

from .. import scriptedit as se

NEW_PART = '''# OpenFusion part
from openfusion import *

'''

EXAMPLE_TITLES = {
    "showcase": "Showcase: every primitive, booleans, fillets, patterns",
    "plate_post": "Plate with posts: anchors, a hole pattern, fillets",
    "enclosure": "Enclosure: box, lid, screw bosses",
}


class Host:
    """What the desktop shell provides. Every method may return None (cancelled)."""

    def open_dialog(self) -> str | None:
        return None

    def save_dialog(self, default_name: str, kind: str) -> str | None:
        """kind: 'ofs' for a part, or an export format ('stl', '3mf', 'step', 'zip')."""
        return None

    def reveal(self, path: str) -> None:
        pass

    def document_changed(self, path: str | None) -> None:
        pass


def default_support_dir() -> pathlib.Path:
    import sys
    if os.environ.get("OPENFUSION_SUPPORT"):          # recent files etc. somewhere else (tests, a second setup)
        return pathlib.Path(os.environ["OPENFUSION_SUPPORT"])
    home = pathlib.Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "OpenFusion"
    return home / ".openfusion"


def default_examples_dir() -> pathlib.Path | None:
    env = os.environ.get("OPENFUSION_EXAMPLES")
    if env and pathlib.Path(env).is_dir():
        return pathlib.Path(env)
    here = pathlib.Path(__file__).resolve().parents[2] / "examples"   # a source checkout
    return here if here.is_dir() else None


def default_parts_dir() -> pathlib.Path:
    return pathlib.Path.home() / "Documents" / "OpenFusion"


class NoDialog(Exception):
    """The desktop shell has no native file dialog here: the page shows its own browser."""


MAX_PART_BYTES = 8 * 1024 * 1024        # a part script is text; anything bigger isn't one


def real_part(path: str) -> str:
    """The file a .ofs path stands for, after links: it must itself be a .ofs file, so a link
    named part.ofs that points at some other file (a key, a config) is never read or written."""
    real = os.path.realpath(path)
    if not real.lower().endswith(".ofs"):
        raise se.EditError(f"{os.path.basename(path)} links to a file that isn't a .ofs part")
    return real


def clean_path(path, what="path") -> str:
    """A path from the page: a non-empty string without NUL, ~ expanded, made absolute."""
    if not isinstance(path, str) or not path.strip() or "\0" in path:
        raise se.EditError(f"that isn't a {what}")
    return os.path.abspath(os.path.expanduser(path.strip()))


def check_name(name) -> str:
    name = str(name or "").strip()
    if not name:
        raise se.EditError("give the part a name")
    if any(c in name for c in "/\\:\0") or name.startswith("."):
        raise se.EditError("a name can't contain / \\ or : (or start with a dot)")
    return name


class Workspace:
    """The open documents (one tab each, one of them active), recent files and examples.

    Every tab is its own Session: its own file, engine, undo history and timeline marker.
    The page shows the active tab; requests may name a tab (the X-OpenFusion-Doc header) so
    an answer that arrives after a tab switch still lands on the part it was meant for."""

    def __init__(self, session=None, host: Host | None = None, support_dir=None, examples_dir=None, parts_dir=None):
        self.host = host
        self.lock = threading.RLock()
        self.support_dir = pathlib.Path(support_dir) if support_dir else default_support_dir()
        self.examples_dir = pathlib.Path(examples_dir) if examples_dir else default_examples_dir()
        self.parts_dir = pathlib.Path(parts_dir) if parts_dir else default_parts_dir()
        self.docs: list = []           # the open tabs, in order
        self.active = None             # the tab the page shows
        self._next_id = 1
        self.generation = 0            # bumps when the tabs or the active tab change, so the page notices
        self.start_dir = None          # a folder named at launch: Open starts there
        if session is not None:
            self._add(session)
            self.generation = 1

    @property
    def app(self) -> bool:
        return self.host is not None

    @property
    def session(self):
        """The active tab's Session (None on the start screen)."""
        return self.active

    # ------------------------------------------------------------ tabs
    def _add(self, s):
        s.doc_id = f"d{self._next_id}"
        self._next_id += 1
        i = self.docs.index(self.active) + 1 if self.active in self.docs else len(self.docs)
        self.docs.insert(i, s)             # a new tab opens next to the one you're in
        self.active = s
        return s

    def doc(self, doc_id=None):
        """The tab a request names, or the active one."""
        if not doc_id:
            return self.active
        for s in self.docs:
            if s.doc_id == doc_id:
                return s
        raise se.EditError("that part's tab was closed")

    def find_open(self, path: str):
        real = os.path.realpath(path)
        return next((s for s in self.docs if os.path.realpath(s.path) == real), None)

    def switch(self, doc_id: str):
        s = self.doc(doc_id)
        if s is None:
            raise se.EditError("open a part first")
        with self.lock:
            if s is not self.active:
                self.active = s
                self.generation += 1
        self._changed()
        return s

    def tabs(self) -> list[dict]:
        out = []
        for s in self.docs:
            out.append({"id": s.doc_id, "name": pathlib.Path(s.path).stem, "path": s.path,
                        "folder": self._entry_folder(pathlib.Path(s.path).parent),
                        "active": s is self.active, "unsaved": bool(s.save_error), "save_error": s.save_error,
                        "recovery": s.recovery_path if s.save_error else None})
        return out

    def _changed(self):
        if self.host:
            self.host.document_changed(self.active.path if self.active else None)

    # ------------------------------------------------------------ recent files
    def _recent_file(self) -> pathlib.Path:
        return self.support_dir / "recent.json"

    def recent(self) -> list[dict]:
        try:
            paths = json.loads(self._recent_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            paths = []
        out = []
        for p in paths:
            if not isinstance(p, str):
                continue
            path = pathlib.Path(p)
            if path.suffix.lower() != ".ofs" or not path.is_file():
                continue
            folder = str(path.parent)
            home = str(pathlib.Path.home())
            if folder == home or folder.startswith(home + os.sep):
                folder = "~" + folder[len(home):]
            out.append({"path": str(path), "name": path.stem, "folder": folder,
                        "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(path.stat().st_mtime))})
        return out[:12]

    def _remember(self, path: str):
        try:
            paths = [r["path"] for r in self.recent()]
        except Exception:
            paths = []
        paths = [path] + [p for p in paths if p != path]
        try:
            self.support_dir.mkdir(parents=True, exist_ok=True)
            self._recent_file().write_text(json.dumps(paths[:12], indent=1), encoding="utf-8")
        except OSError:
            pass

    # ------------------------------------------------------------ examples
    def examples(self) -> list[dict]:
        if not self.examples_dir:
            return []
        out = []
        for f in sorted(self.examples_dir.glob("*.ofs")):
            out.append({"name": f.stem, "title": EXAMPLE_TITLES.get(f.stem, f.stem.replace("_", " "))})
        return out

    # ------------------------------------------------------------ opening documents
    def open(self, path: str, remember: bool = True):
        """Open a part in a new tab (or go to its tab if it is open already)."""
        from .server import Session
        path = clean_path(path)
        if not path.lower().endswith(".ofs"):
            raise se.EditError("OpenFusion opens .ofs part files")
        if not os.path.isfile(path):
            raise se.EditError(f"no such file: {path}")
        real_part(path)
        if os.path.getsize(path) > MAX_PART_BYTES:
            raise se.EditError(f"{os.path.basename(path)} is too big to be a part script")
        with self.lock:
            s = self.find_open(path)
        if s is None:
            built = Session(path)          # built outside the lock: a big part takes minutes, other tabs carry on
            with self.lock:
                s = self.find_open(path) or self._add(built)
        with self.lock:
            self.active = s
            self.generation += 1
        if remember:
            self._remember(s.path)
        self._changed()
        return s

    def open_many(self, paths) -> list[str]:
        """Several parts at once (a multi-select Open dialog): each gets its tab, the last is shown."""
        opened, errors = [], []
        for p in paths:
            try:
                opened.append(self.open(p).path)
            except se.EditError as e:
                errors.append(str(e))
        if errors and not opened:
            raise se.EditError(errors[0])
        return opened

    def new(self, path: str):
        path = clean_path(path)
        if not path.lower().endswith(".ofs"):
            path += ".ofs"
        pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
        if not os.path.lexists(path):
            pathlib.Path(path).write_text(NEW_PART, encoding="utf-8")
        return self.open(path)

    def open_example(self, name: str):
        """Examples ship inside the app (read-only): open a copy in ~/Documents/OpenFusion."""
        if not self.examples_dir:
            raise se.EditError("no examples are installed")
        src = self.examples_dir / f"{name}.ofs"
        if not src.is_file() or src.parent != self.examples_dir:
            raise se.EditError(f"no example called {name}")
        self.parts_dir.mkdir(parents=True, exist_ok=True)
        dst = self.parts_dir / f"{name}.ofs"
        k = 2
        while dst.exists() and dst.read_bytes() != src.read_bytes():
            dst = self.parts_dir / f"{name}-{k}.ofs"
            k += 1
        if not dst.exists():
            shutil.copyfile(src, dst)
        return self.open(str(dst))

    # ------------------------------------------------------------ the Documents panel
    @staticmethod
    def _entry(path: pathlib.Path) -> dict:
        folder = str(path.parent)
        home = str(pathlib.Path.home())
        if folder == home or folder.startswith(home + os.sep):
            folder = "~" + folder[len(home):]
        st = path.stat()
        return {"path": str(path), "name": path.stem, "folder": folder, "size": st.st_size,
                "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))}

    def _folder_parts(self, folder: pathlib.Path) -> list[dict]:
        try:
            files = sorted((f for f in folder.glob("*.ofs") if f.is_file()), key=lambda f: -f.stat().st_mtime)
        except OSError:
            return []
        return [self._entry(f) for f in files[:200]]

    def documents(self, s=None) -> dict:
        """Everything the Documents panel lists: the parts next to the open one, the parts
        folder, recent files and the examples."""
        s = s or self.session
        cur = pathlib.Path(s.path) if s else None
        here = cur.parent if cur else None
        out = {"current": self._entry(cur) if cur and cur.is_file() else None, "app": self.app,
               "parts_dir": str(self.parts_dir), "recent": self.recent(), "examples": self.examples(), "folders": [],
               "open": [t["path"] for t in self.tabs()]}
        seen = set()
        for label, folder in (("This folder", here), ("OpenFusion parts", self.parts_dir)):
            if folder is None or not folder.is_dir() or folder.resolve() in seen:
                continue
            seen.add(folder.resolve())
            out["folders"].append({"label": label, "folder": self._entry_folder(folder), "path": str(folder), "parts": self._folder_parts(folder)})
        return out

    @staticmethod
    def _entry_folder(folder: pathlib.Path) -> str:
        home = str(pathlib.Path.home())
        f = str(folder)
        return "~" + f[len(home):] if f == home or f.startswith(home + os.sep) else f

    # ------------------------------------------------------------ browsing folders (the page's own Open/Save)
    def places(self) -> list[dict]:
        """Where the file browser offers to start: home, Documents, the parts folder and the
        folders of the open tabs."""
        home = pathlib.Path.home()
        out, seen = [], set()

        def add(label, folder):
            if folder and pathlib.Path(folder).is_dir() and str(folder) not in seen:
                seen.add(str(folder))
                out.append({"label": label, "path": str(folder)})
        add("Home", home)
        add("Documents", home / "Documents")
        add("OpenFusion parts", self.parts_dir)
        for s in self.docs:
            folder = pathlib.Path(s.path).parent
            add(folder.name or str(folder), folder)
        return out

    def browse(self, path=None, show_hidden=False) -> dict:
        """One folder's sub-folders and .ofs parts, for the page's file browser (a browser page
        can't read local folders itself). Names only: no file is read, and nothing but folders
        and .ofs files is listed."""
        if isinstance(path, str) and not path.strip():
            path = None
        if path is not None:
            folder = clean_path(path, "folder")
        elif self.session is not None:
            folder = os.path.dirname(self.session.path)
        elif self.start_dir and os.path.isdir(self.start_dir):
            folder = self.start_dir
        elif self.parts_dir.is_dir():
            folder = str(self.parts_dir)
        else:
            folder = str(pathlib.Path.home())
        picked = None
        if os.path.isfile(folder) and folder.lower().endswith(".ofs"):    # a part's path: its folder, with the part picked
            folder, picked = os.path.split(folder)
        if not os.path.isdir(folder):
            raise se.EditError(f"no such folder: {folder}")
        dirs, files = [], []
        try:
            with os.scandir(folder) as it:
                entries = list(it)
        except PermissionError:
            raise se.EditError(f"OpenFusion isn't allowed to look in {self._entry_folder(pathlib.Path(folder))}") from None
        except OSError as e:
            raise se.EditError(f"can't read {folder}: {e.strerror or e}") from None
        open_paths = {os.path.realpath(s.path) for s in self.docs}
        for e in entries:
            if e.name.startswith(".") and not show_hidden:
                continue
            try:
                if e.is_dir():
                    dirs.append({"name": e.name, "path": os.path.join(folder, e.name)})
                elif e.name.lower().endswith(".ofs") and e.is_file() and os.path.realpath(e.path).lower().endswith(".ofs"):
                    st = e.stat()
                    files.append({"name": e.name, "path": os.path.join(folder, e.name), "size": st.st_size,
                                  "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime)),
                                  "open": os.path.realpath(e.path) in open_paths})
            except OSError:
                continue
        key = lambda d: d["name"].lower()
        dirs.sort(key=key)
        files.sort(key=key)
        limit = 2000
        crumbs, cur = [], pathlib.Path(folder)
        for part in [cur, *cur.parents]:
            crumbs.append({"name": part.name or str(part), "path": str(part)})
        parent = os.path.dirname(folder)
        return {"path": folder, "display": self._entry_folder(pathlib.Path(folder)),
                "parent": parent if parent != folder else None, "crumbs": crumbs[::-1],
                "dirs": dirs[:limit], "files": files[:limit], "truncated": len(dirs) > limit or len(files) > limit,
                "picked": picked, "places": self.places(), "recent": self.recent(), "home": str(pathlib.Path.home()),
                "writable": os.access(folder, os.W_OK)}

    def _in_folder(self, folder, name) -> str:
        """A part named `name` in an existing folder the page picked."""
        folder = clean_path(folder, "folder")
        if not os.path.isdir(folder):
            raise se.EditError(f"no such folder: {folder}")
        name = check_name(name)
        if not name.lower().endswith(".ofs"):
            name += ".ofs"
        return os.path.join(folder, name)

    # ------------------------------------------------------------ saving copies, renaming
    def _target(self, name: str | None, path: str | None, s=None) -> pathlib.Path:
        """Where a save-as or rename goes: a full path, or a name next to the open part."""
        if path:
            dst = pathlib.Path(clean_path(path))
        else:
            dst = pathlib.Path(self._need_session(s).path).parent / check_name(name)
        if dst.suffix.lower() != ".ofs":
            dst = dst.with_name(dst.name + ".ofs")
        return dst

    def save_as(self, name=None, path=None, open_it=True, overwrite=False, s=None) -> str:
        """A copy of a tab's part under another name (parts are saved on every change, so this
        is the only kind of saving there is). open_it: carry on working in the copy (the tab
        moves to the new file and keeps its undo history; the original stays as it was)."""
        s = self._need_session(s)
        dst = self._target(name, path, s)
        if dst.resolve() == pathlib.Path(s.path).resolve():
            raise se.EditError("that's the part you have open")
        other = self.find_open(str(dst))
        if other is not None:
            raise se.EditError(f"{dst.name} is open in another tab; close it first")
        if os.path.lexists(dst):
            if not overwrite:
                raise se.EditError(f"{dst.name} already exists in {self._entry_folder(dst.parent)}")
            real_part(str(dst))
            if not dst.is_file():
                raise se.EditError(f"{dst.name} isn't a file")
        dst.parent.mkdir(parents=True, exist_ok=True)
        with s.lock:
            dst.write_text(s.text, encoding="utf-8")
            if open_it:
                with self.lock:
                    s.path = str(dst)
                    s.mtime = os.stat(dst).st_mtime_ns
                    s.save_error = None
                    s.rebuild()                 # the folder can change what the script imports
                    self.active = s
                    self.generation += 1
        self._remember(str(dst))
        if open_it:
            self._changed()
        return str(dst)

    def rename(self, name: str, s=None) -> str:
        """Rename a tab's file; the undo history stays."""
        s = self._need_session(s)
        dst = self._target(name, None, s)
        src = pathlib.Path(s.path)
        if dst == src:
            return str(dst)
        if dst.exists() and dst.resolve() != src.resolve():       # (a case-only rename is fine)
            raise se.EditError(f"{dst.name} already exists")
        with self.lock, s.lock:
            os.replace(src, dst)
            s.path = str(dst)
            s.mtime = os.stat(dst).st_mtime_ns
            self.generation += 1
        try:                                       # the recent list follows the file
            paths = [str(dst) if r["path"] == str(src) else r["path"] for r in self.recent()]
            self.support_dir.mkdir(parents=True, exist_ok=True)
            self._recent_file().write_text(json.dumps(paths[:12], indent=1), encoding="utf-8")
        except OSError:
            pass
        self._remember(str(dst))
        self._changed()
        return str(dst)

    def close(self, doc_id=None):
        """Close a tab (the active one by default). The tab to its right takes over, else the
        one to its left; after the last one the start screen shows. Parts are saved on every
        change, so nothing is lost unless the tab's last change couldn't be written: the page
        asks first then (the copy in the support folder stays either way)."""
        with self.lock:
            s = self.doc(doc_id)
            if s is None:
                return
            i = self.docs.index(s)
            self.docs.remove(s)
            if s is self.active:
                self.active = self.docs[min(i, len(self.docs) - 1)] if self.docs else None
            self.generation += 1
        self._changed()

    # ------------------------------------------------------------ what the page asks for
    def version(self):
        s = self.session
        others = sum(d.version for d in self.docs if d is not s)     # a background tab changed (its unsaved mark)
        return f"{self.generation}:{s.version if s else 0}:{others}"

    def state(self, s=None) -> dict:
        s = s or self.session
        info = {"app": self.app, "generation": self.generation, "tabs": self.tabs()}
        if s is None:
            return {**info, "version": self.version(), "start": True, "recent": self.recent(), "examples": self.examples(),
                    "start_dir": self.start_dir}
        return {**s.state(), **info, "doc": s.doc_id, "active": s is self.active, "version": self.version()}

    def _dialog(self, fn, *a):
        """A native dialog, or {"browse": ...} when this shell has none (the page shows its own)."""
        try:
            return fn(*a)
        except NoDialog:
            return NoDialog

    def file_action(self, p: str, req: dict, doc_id=None) -> dict | None:
        """/api/file/* routes. doc_id: the tab the page is showing (save_as, rename, reveal and
        export act on it). Without a path, open/new/save_as ask the desktop app's dialogs."""
        act = p.rsplit("/", 1)[-1]
        if act == "recent":
            return {"recent": self.recent(), "examples": self.examples()}
        if act == "documents":
            return self.documents(self.doc(doc_id))
        if act == "browse":
            return self.browse(req.get("path"), bool(req.get("hidden")))
        if act == "tabs":
            return {"tabs": self.tabs()}
        if act == "switch":
            self.switch(str(req.get("id", "")))
            return {"opened": self.session.path, "doc": self.session.doc_id}
        if act == "save_as":
            s = self._need_session(self.doc(doc_id))
            path = req.get("path")
            overwrite = bool(req.get("overwrite"))
            if req.get("folder") is not None:          # the page's own Save dialog: a folder and a name
                path = self._in_folder(req["folder"], req.get("name"))
            elif req.get("choose"):                    # the app's own Save dialog
                self._need_host()
                cur = pathlib.Path(s.path)
                path = self._dialog(self.host.save_dialog, f"{cur.stem} copy.ofs", "ofs")
                if path is NoDialog:
                    return {"browse": "save_as"}
                if not path:
                    return {"cancelled": True}
                overwrite = True                       # the dialog already asked about replacing
            dst = self.save_as(req.get("name"), path, open_it=bool(req.get("open", True)), overwrite=overwrite, s=s)
            return {"saved": dst, "opened": self.session.path, "doc": self.session.doc_id}
        if act == "rename":
            return {"renamed": self.rename(str(req.get("name", "")), s=self.doc(doc_id))}
        if act == "open":
            paths = req.get("paths") or ([req["path"]] if req.get("path") else None)
            if not paths:
                self._need_host()
                got = self._dialog(self.host.open_dialog)
                if got is NoDialog:
                    return {"browse": "open"}
                if not got:
                    return {"cancelled": True}
                paths = [got] if isinstance(got, str) else list(got)
            if not isinstance(paths, list):
                raise se.EditError("that isn't a path")
            opened = self.open_many(paths)
            return {"opened": self.session.path, "doc": self.session.doc_id, "all": opened}
        if act == "new":
            path = req.get("path")
            if req.get("folder") is not None:              # the page's own New dialog: a folder and a name
                path = self._in_folder(req["folder"], req.get("name"))
                if os.path.lexists(path):
                    raise se.EditError(f"{os.path.basename(path)} already exists there")
            elif not path and req.get("name"):           # a name: in the parts folder (or next to the open part)
                cur = self.doc(doc_id)
                where = pathlib.Path(cur.path).parent if cur and req.get("here") else self.parts_dir
                path = str(where / check_name(req["name"]))
                if os.path.exists(path if path.lower().endswith(".ofs") else path + ".ofs"):
                    raise se.EditError(f"{os.path.basename(path)} already exists")
            if not path:
                self._need_host()
                self.parts_dir.mkdir(parents=True, exist_ok=True)
                path = self._dialog(self.host.save_dialog, "Untitled part.ofs", "ofs")
                if path is NoDialog:
                    return {"browse": "new"}
                if not path:
                    return {"cancelled": True}
            self.new(path)
            return {"opened": self.session.path, "doc": self.session.doc_id}
        if act == "example":
            self.open_example(str(req.get("name", "")))
            return {"opened": self.session.path, "doc": self.session.doc_id}
        if act == "close":
            self.close(req.get("id") or doc_id)
            return {"closed": True, "doc": self.session.doc_id if self.session else None}
        if act == "reveal":
            self._need_host()
            s = self.doc(doc_id)
            path = req.get("path") or (s.path if s else None)
            if path:
                self.host.reveal(clean_path(path))
            return {"ok": True}
        if act == "export":           # save an export where the user chooses (desktop app)
            self._need_host()
            s = self._need_session(self.doc(doc_id))
            name, data, n = s.export_file(req.get("fmt", "3mf"), req.get("bodies") or None,
                                          bool(req.get("each")), req.get("quality", "standard"))
            path = self._dialog(self.host.save_dialog, name, name.rsplit(".", 1)[-1])
            if path is NoDialog:
                raise se.EditError("this window can't show a Save dialog; use Download in the Export panel")
            if not path:
                return {"cancelled": True}
            pathlib.Path(path).write_bytes(data)
            return {"path": path, "name": os.path.basename(path), "size": len(data), "count": n}
        return None

    def _need_host(self):
        if not self.host:
            raise se.EditError("this needs the OpenFusion app (in the browser, start with: openfusion gui part.ofs)")

    def _need_session(self, s=None):
        s = s or self.session
        if s is None:
            raise se.EditError("open a part first")
        return s
