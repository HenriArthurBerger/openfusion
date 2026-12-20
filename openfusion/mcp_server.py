"""OpenFusion as an MCP server: build, inspect and render .ofs scripts from any MCP client
(OpenCode, Goose, Codex, Cline, LM Studio, Open WebUI, Claude...), with local or cloud models.

    openfusion mcp                      # stdio (what most clients launch)
    openfusion mcp --http 8800          # Streamable HTTP at http://127.0.0.1:8800/mcp
    openfusion mcp --root ~/models      # scripts are read and written only under this folder

No dependencies beyond OpenFusion itself: the protocol (JSON-RPC 2.0, MCP 2025-06-18) is small
enough to speak directly, which also keeps the server working across MCP SDK versions.

Tool calls run `openfusion ...` in a separate process, so a script's own print() output, a
crash in the geometry kernel or a runaway loop never reaches the protocol stream: the call
just reports it (and is stopped after --timeout seconds). That process stays running between
calls (openfusion/worker.py): the kernel is loaded once, and an edit near the end of a script
rebuilds only the end. A worker that is stopped, crashes or has served WORKER_CALLS commands is
replaced on the next call. --cold runs each call in a fresh process instead.
"""
from __future__ import annotations

import base64
import json
import math
import os
import pathlib
import subprocess
import sys
import tempfile
import queue
import threading
from collections import deque

from . import __version__
from .localserver import LOOPBACK, host_ok, origin_ok

PROTOCOL = "2025-06-18"
KNOWN_PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
MAX_TEXT = 24000          # characters of tool output before it is cut (narrow with bodies=)

INSTRUCTIONS = (
    "OpenFusion is parametric CAD: a part is a Python script (.ofs) the engine runs as a timeline "
    "of steps. Before writing a script, call openfusion_guide once and follow it: write a stage, "
    "openfusion_build it, openfusion_inspect the names it produced (never guess a face, edge or "
    "point name), look at openfusion_render if you can see images, then write the next stage.")


# ----------------------------------------------------------------------- the skill's files
def skill_dirs():
    """Where the openfusion-modeling skill can be: $OPENFUSION_SKILL_DIR, the repository's
    skills/ folder, then the usual Agent Skills folders."""
    here = pathlib.Path(__file__).resolve().parent
    cands = [os.environ.get("OPENFUSION_SKILL_DIR"), here.parent / "skills" / "openfusion-modeling",
             here / "skill"]
    home = pathlib.Path.home()
    cands += [home / p / "openfusion-modeling" for p in
              (".agents/skills", ".claude/skills", ".config/opencode/skills", ".config/goose/skills")]
    return [pathlib.Path(c) for c in cands if c and (pathlib.Path(c) / "SKILL.md").is_file()]


def guide_text(topic: str = "") -> str:
    dirs = skill_dirs()
    if not dirs:
        return ("The openfusion-modeling skill isn't installed where this server can find it. Set "
                "OPENFUSION_SKILL_DIR to the folder that holds its SKILL.md.")
    root = dirs[0]
    topics = {p.stem: p for p in sorted((root / "references").glob("*.md"))}
    topics.update({p.stem: p for p in sorted((root / "examples").glob("*.ofs"))})
    topic = (topic or "").strip().lower().removesuffix(".md").removesuffix(".ofs")
    if not topic or topic in ("skill", "main", "index"):
        body = (root / "SKILL.md").read_text(encoding="utf-8")
        if body.startswith("---"):
            body = body.split("---", 2)[2].lstrip()
        more = ", ".join(topics)
        return body + (f"\n\n(More with openfusion_guide(topic=...): {more}.)" if more else "")
    if topic in topics:
        return topics[topic].read_text(encoding="utf-8")
    return f"No topic '{topic}'. Topics: {', '.join(topics) or 'none'} (or leave it empty for the main guide)."


# ----------------------------------------------------------------------- tools
_STR_LIST = {"type": "array", "items": {"type": "string"}}
_PATH = {"type": "string", "description": "the .ofs script, relative to the server's folder"}
_SET = {"type": "object", "additionalProperties": {"type": "number"},
        "description": 'parameter overrides, e.g. {"wall": 1.6}'}

TOOLS = [
    {"name": "openfusion_guide",
     "description": "How to model in OpenFusion: the workflow, script basics, anchors, names, components and "
                    "robust booleans. Call it once before writing a script. topic= gives a reference page: "
                    "philosophy, language, primitives, operations, recipes, lofts-and-profiles, placement, "
                    "modular-builds, naming, verification, robust-geometry, engineering, model-making, "
                    "subjects, reference-replicas, api (every call with its parameters).",
     "inputSchema": {"type": "object", "properties": {"topic": {"type": "string"}}}},
    {"name": "openfusion_build",
     "description": "Build an .ofs script and report every error (X) and warning (!) with the summary. Pass "
                    "script= to write the file first (whole text). export= writes .3mf/.stl/.step files.",
     "inputSchema": {"type": "object", "required": ["path"], "properties": {
         "path": _PATH, "script": {"type": "string", "description": "the whole script text to save to path first"},
         "set": _SET, "export": {**_STR_LIST, "description": "files to write, e.g. [\"part.3mf\"]"},
         "full": {"type": "boolean", "description": "the full timeline report, not only problems"}}}},
    {"name": "openfusion_inspect",
     "description": "List bodies with size, volume, soundness, faces, edges (and points=true: named points), "
                    "with the exact names to use in the script. at= says where references land.",
     "inputSchema": {"type": "object", "required": ["path"], "properties": {
         "path": _PATH, "bodies": {**_STR_LIST, "description": "only these bodies (keeps output short)"},
         "at": {**_STR_LIST, "description": "references or script variables, e.g. 'plate.face(\"+Z\").corner(\"+X+Y\")'"},
         "points": {"type": "boolean"}, "faces": {"type": "boolean"}, "edges": {"type": "boolean"}, "set": _SET}}},
    {"name": "openfusion_render",
     "description": "A PNG of the model (iso, front, top, right by default; also iso_back, iso_below, back, left, "
                    "bottom). faces=['body:face'] paints faces orange, edges=['body:edge'] draws edges thick, at= "
                    "marks points red. Returns the image.",
     "inputSchema": {"type": "object", "required": ["path"], "properties": {
         "path": _PATH, "views": _STR_LIST, "bodies": _STR_LIST, "faces": _STR_LIST, "edges": _STR_LIST,
         "at": _STR_LIST, "size": {"type": "integer", "description": "pixels per view (default 480)"},
         "set": _SET, "save_as": {"type": "string", "description": "also keep the PNG at this path"}}}},
]


class ToolError(Exception):
    pass


WORKER_CALLS = 200        # commands a worker serves before a fresh one takes over (memory, stray state)
WORKER_START = 180        # seconds a new worker may take to load


def _env():
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    pkg_parent = str(pathlib.Path(__file__).resolve().parent.parent)
    env["PYTHONPATH"] = pkg_parent + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return env


class Worker:
    """One warm `openfusion` process (openfusion/worker.py), started when first needed."""

    def __init__(self, root):
        self.root = root
        self.proc = None
        self.calls = 0
        self.lock = threading.Lock()

    def _start(self):
        self.proc = subprocess.Popen([sys.executable, "-m", "openfusion.worker"], cwd=self.root, env=_env(),
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     text=True, encoding="utf-8", bufsize=1)
        self.calls = 0
        self.lines = queue.Queue()
        self.errors = deque(maxlen=20)
        proc, lines, errors = self.proc, self.lines, self.errors

        def read_out():
            for line in proc.stdout:
                lines.put(line)
            lines.put(None)                     # the worker is gone

        def read_err():
            for line in proc.stderr:
                errors.append(line.rstrip())
        threading.Thread(target=read_out, daemon=True).start()
        threading.Thread(target=read_err, daemon=True).start()
        msg = self._reply(WORKER_START, "starting")
        if not msg.get("ready"):
            raise ToolError("the OpenFusion worker didn't start")

    def _reply(self, timeout, what):
        try:
            line = self.lines.get(timeout=timeout)
        except queue.Empty:
            self.stop()
            raise ToolError(f"stopped after {timeout} s (a very slow step or an endless loop)") from None
        if line is None:
            tail = "\n".join(self.errors)
            self.stop()
            raise ToolError(f"the OpenFusion worker stopped while {what} (a crash in the geometry kernel?); "
                            f"the next call starts a fresh one" + (f"\n{tail}" if tail else ""))
        return json.loads(line)

    def run(self, args, timeout):
        with self.lock:
            if self.proc is None or self.proc.poll() is not None or self.calls >= WORKER_CALLS:
                self.stop()
                self._start()
            self.calls += 1
            self.proc.stdin.write(json.dumps({"args": list(args)}) + "\n")
            self.proc.stdin.flush()
            msg = self._reply(timeout, "running " + " ".join(args[:1]))
            return int(msg["code"]), msg["out"]

    def stop(self):
        p, self.proc = self.proc, None
        if p is None:
            return
        try:
            p.stdin.close()
        except Exception:
            pass
        p.kill()
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:  # pragma: no cover
            pass


class Server:
    def __init__(self, root=".", timeout=900, allow_anywhere=False, warm=True):
        self.root = pathlib.Path(root).expanduser().resolve()
        self.timeout = timeout
        self.allow_anywhere = allow_anywhere
        self.worker = Worker(self.root) if warm else None

    # --- paths: inside the root unless told otherwise
    def path(self, p, must_exist=True, suffixes=(".ofs",)):
        if not p:
            raise ToolError("path is required")
        q = pathlib.Path(p).expanduser()
        q = (q if q.is_absolute() else self.root / q).resolve()
        if not self.allow_anywhere and self.root not in (q, *q.parents):
            raise ToolError(f"{p} is outside the folder this server works in ({self.root})")
        if suffixes and q.suffix.lower() not in suffixes:
            raise ToolError(f"{p}: expected a {' or '.join(suffixes)} file")
        if must_exist and not q.is_file():
            raise ToolError(f"no such file: {p}")
        return q

    def run(self, args):
        if self.worker is not None:
            return self.worker.run(args, self.timeout)
        try:
            r = subprocess.run([sys.executable, "-m", "openfusion.cli", *args], cwd=self.root, env=_env(),
                               capture_output=True, text=True, timeout=self.timeout)
        except subprocess.TimeoutExpired:
            raise ToolError(f"stopped after {self.timeout} s (a very slow step or an endless loop)")
        out = (r.stdout + ("\n" + r.stderr if r.stderr.strip() else "")).strip()
        return r.returncode, out

    @staticmethod
    def _sets(s):
        """set={name: number} as --set options. Only plain names and numbers: the command line
        reads a --set value as an expression, which a tool call must not be able to pass."""
        if s is None:
            return []
        if not isinstance(s, dict):
            raise ToolError("set must be an object of parameter names to numbers")
        out = []
        for k, v in s.items():
            if not (isinstance(k, str) and k.isidentifier()):
                raise ToolError(f"set: {k!r} is not a parameter name")
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise ToolError(f"set: {k} must be a number, not {v!r}")
            out += ["--set", f"{k}={float(v)!r}"]
        return out

    @staticmethod
    def _cut(text):
        if len(text) <= MAX_TEXT:
            return text
        return text[:MAX_TEXT] + f"\n... (cut at {MAX_TEXT} characters: narrow it with bodies=[...] or faces/edges=false)"

    # --- the tools
    def openfusion_guide(self, topic=""):
        return [_text(guide_text(topic))], False

    def openfusion_build(self, path, script=None, set=None, export=None, full=False):
        if script is not None:
            p = self.path(path, must_exist=False)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(script, encoding="utf-8")
        p = self.path(path)
        args = ["build", str(p), *self._sets(set)] + ([] if full else ["--quiet"])
        for e in export or []:
            args += ["-o", str(self.path(e, must_exist=False, suffixes=(".3mf", ".stl", ".step", ".stp")))]
        code, out = self.run(args)
        return [_text(self._cut(out or "(no output)"))], code != 0

    def openfusion_inspect(self, path, bodies=None, at=None, points=False, faces=True, edges=True, set=None):
        args = ["inspect", str(self.path(path)), *self._sets(set)]
        for b in bodies or []:
            args += ["--body", b]
        for a in at or []:
            args += ["--at", a]
        if points:
            args.append("--points")
        if faces is False:
            args.append("--no-faces")
        if edges is False:
            args.append("--no-edges")
        code, out = self.run(args)
        return [_text(self._cut(out or "(no output)"))], code != 0

    def openfusion_render(self, path, views=None, bodies=None, faces=None, edges=None, at=None, size=480,
                          set=None, save_as=None):
        p = self.path(path)
        with tempfile.TemporaryDirectory() as tmp:
            png = pathlib.Path(tmp) / "render.png"
            args = ["render", str(p), "-o", str(png), "--size", str(int(size or 480)), *self._sets(set)]
            for flag, vals in (("--view", views), ("--body", bodies), ("--face", faces), ("--edge", edges), ("--at", at)):
                for v in vals or []:
                    args += [flag, v]
            code, out = self.run(args)
            if code != 0 or not png.is_file():
                return [_text(out or "render failed")], True
            data = png.read_bytes()
            if save_as:
                dest = self.path(save_as, must_exist=False, suffixes=(".png",))
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
        return [_text(out), {"type": "image", "data": base64.b64encode(data).decode(), "mimeType": "image/png"}], False

    def call(self, name, args):
        fn = getattr(self, name, None) if name in {t["name"] for t in TOOLS} else None
        if fn is None:
            raise KeyError(name)
        try:
            content, is_error = fn(**(args or {}))
        except ToolError as e:
            content, is_error = [_text(str(e))], True
        except TypeError as e:
            content, is_error = [_text(f"bad arguments for {name}: {e}")], True
        return {"content": content, "isError": bool(is_error)}

    # --- JSON-RPC
    def handle(self, msg):
        """One message in; the response to send, or None for a notification."""
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return _error(None, -32600, "not a JSON-RPC 2.0 message")
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if method is None:
            return None                     # a response to something we never ask: ignore
        notification = "id" not in msg
        try:
            if method == "initialize":
                want = params.get("protocolVersion")
                result = {"protocolVersion": want if want in KNOWN_PROTOCOLS else PROTOCOL,
                          "capabilities": {"tools": {"listChanged": False}, "prompts": {"listChanged": False},
                                           "resources": {"listChanged": False}},
                          "serverInfo": {"name": "openfusion", "title": "OpenFusion CAD", "version": __version__},
                          "instructions": INSTRUCTIONS}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                try:
                    result = self.call(params.get("name"), params.get("arguments"))
                except KeyError:
                    return _error(mid, -32602, f"unknown tool: {params.get('name')}")
            elif method == "prompts/list":
                result = {"prompts": [{"name": "openfusion-modeling",
                                       "description": "The OpenFusion modeling guide, as instructions for the model"}]}
            elif method == "prompts/get":
                if params.get("name") != "openfusion-modeling":
                    return _error(mid, -32602, f"unknown prompt: {params.get('name')}")
                result = {"description": "OpenFusion modeling guide",
                          "messages": [{"role": "user", "content": _text(guide_text())}]}
            elif method == "resources/list":
                result = {"resources": self._resources()}
            elif method == "resources/read":
                uri = params.get("uri", "")
                topic = uri.rsplit("/", 1)[-1] if uri.startswith("openfusion://guide") else None
                if topic is None:
                    return _error(mid, -32002, f"no resource {uri}")
                result = {"contents": [{"uri": uri, "mimeType": "text/markdown",
                                        "text": guide_text("" if topic == "guide" else topic)}]}
            elif method.startswith("notifications/"):
                return None
            else:
                return None if notification else _error(mid, -32601, f"method not found: {method}")
        except Exception as e:                      # never let one bad call take the server down
            return None if notification else _error(mid, -32603, f"{type(e).__name__}: {e}")
        return None if notification else {"jsonrpc": "2.0", "id": mid, "result": result}

    def _resources(self):
        out = [{"uri": "openfusion://guide", "name": "guide", "mimeType": "text/markdown",
                "description": "The OpenFusion modeling guide"}]
        for d in skill_dirs()[:1]:
            for p in sorted((d / "references").glob("*.md")) + sorted((d / "examples").glob("*.ofs")):
                out.append({"uri": f"openfusion://guide/{p.stem}", "name": p.stem, "mimeType": "text/markdown"})
        return out


def _text(s):
    return {"type": "text", "text": s}


def _error(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


# ----------------------------------------------------------------------- transports
def serve_stdio(server: Server, inp=None, out=None):
    inp = inp or sys.stdin
    out = out or sys.stdout
    lock = threading.Lock()

    def send(obj):
        with lock:
            out.write(json.dumps(obj, separators=(",", ":")) + "\n")
            out.flush()

    for line in inp:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            send(_error(None, -32700, "parse error"))
            continue
        if isinstance(msg, list):               # (a batch, from older clients)
            replies = [r for r in (server.handle(m) for m in msg) if r is not None]
            if replies:
                send(replies)
            continue
        reply = server.handle(msg)
        if reply is not None:
            send(reply)


def serve_http(server: Server, port=8800, host="127.0.0.1"):
    """Streamable HTTP, answering each POST with plain JSON (no server-initiated streams)."""
    import uuid
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    session = uuid.uuid4().hex
    # on 127.0.0.1 only requests addressed to this computer by name count (no DNS rebinding);
    # someone who serves it on the network with --host chose to be reached by other names
    check_host = host in LOOPBACK

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body=None, extra=()):
            data = b"" if body is None else json.dumps(body).encode()
            self.send_response(code)
            if body is not None:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Mcp-Session-Id", session)
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if self.path.rstrip("/") not in ("/mcp", ""):
                return self._send(404, {"error": "the endpoint is /mcp"})
            # a web page open on this computer must not drive the server (build runs a script):
            # its Origin is its own site, and a rebound host name still arrives in Host
            if check_host and not host_ok(self.headers):
                return self._send(403, {"error": "host not allowed"})         # (DNS rebinding)
            if not origin_ok(self.headers):
                return self._send(403, {"error": "origin not allowed"})
            n = int(self.headers.get("Content-Length") or 0)
            try:
                msg = json.loads(self.rfile.read(n) or b"null")
            except json.JSONDecodeError:
                return self._send(400, _error(None, -32700, "parse error"))
            if isinstance(msg, list):
                replies = [r for r in (server.handle(m) for m in msg) if r is not None]
                return self._send(200, replies) if replies else self._send(202)
            reply = server.handle(msg)
            return self._send(200, reply) if reply is not None else self._send(202)

        def do_GET(self):
            self._send(405, {"error": "this server doesn't open event streams; POST to /mcp"}, (("Allow", "POST"),))

        def do_DELETE(self):
            self._send(200, {})

    httpd = ThreadingHTTPServer((host, port), H)
    print(f"OpenFusion MCP server on http://{host}:{httpd.server_address[1]}/mcp (folder {server.root})", file=sys.stderr)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return httpd


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="openfusion mcp", description="OpenFusion as an MCP server")
    ap.add_argument("--root", default=".", help="the folder scripts are read from and written to (default: here)")
    ap.add_argument("--http", type=int, metavar="PORT", help="serve Streamable HTTP on this port instead of stdio")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--timeout", type=int, default=900, help="seconds before a build is stopped (default 900)")
    ap.add_argument("--allow-anywhere", action="store_true", help="let tools read and write files outside --root")
    ap.add_argument("--cold", action="store_true", help="run every tool call in a fresh process (slower; no warm worker)")
    a = ap.parse_args(argv)
    srv = Server(a.root, a.timeout, a.allow_anywhere, warm=not a.cold)
    try:
        if a.http:
            serve_http(srv, a.http, a.host)
        else:
            serve_stdio(srv)
    finally:
        if srv.worker is not None:
            srv.worker.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
