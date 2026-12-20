"""The MCP server: a client starts `openfusion mcp`, lists the tools and builds, inspects and
renders a script through them, over stdio and over HTTP."""
import base64
import json
import pathlib
import subprocess
import sys
import threading
import urllib.request

import pytest

from openfusion.mcp_server import Server, serve_http

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLATE = ('from openfusion import *\nparams({"w": 30})\n'
         'plate = box(length=40, width=P.w, height=4)\n'
         'post = cylinder(r=3, h=8, at=plate.anchor("+Z").offset(z=-0.2))\n'
         'j = join(plate, tools=[post])\n')


class Client:
    def __init__(self, folder):
        self.p = subprocess.Popen([sys.executable, "-m", "openfusion.cli", "mcp", "--root", str(folder)],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=ROOT)
        self.n = 0

    def ask(self, method, params=None):
        self.n += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}) + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def tell(self, method):
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method}) + "\n")
        self.p.stdin.flush()

    def tool(self, name, **args):
        r = self.ask("tools/call", {"name": name, "arguments": args})
        return r["result"]

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=10)


@pytest.fixture
def client(tmp_path):
    c = Client(tmp_path)
    init = c.ask("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "test", "version": "1"}})
    assert init["result"]["serverInfo"]["name"] == "openfusion"
    assert "openfusion_guide" in init["result"]["instructions"]
    c.tell("notifications/initialized")
    yield c
    c.close()


def test_a_client_builds_inspects_and_renders_a_script(client, tmp_path):
    names = [t["name"] for t in client.ask("tools/list")["result"]["tools"]]
    assert names == ["openfusion_guide", "openfusion_build", "openfusion_inspect", "openfusion_render"]
    r = client.tool("openfusion_build", path="plate.ofs", script=PLATE)
    assert not r["isError"] and "ok" in r["content"][0]["text"]
    assert (tmp_path / "plate.ofs").read_text() == PLATE
    r = client.tool("openfusion_inspect", path="plate.ofs", bodies=["plate"], edges=False)
    text = r["content"][0]["text"]
    assert "post.side" in text and "+Z" in text
    r = client.tool("openfusion_inspect", path="plate.ofs", at=['plate.face("+Z").corner("+X+Y")'], faces=False, edges=False)
    assert "origin (40, 30, 4)" in r["content"][0]["text"]
    r = client.tool("openfusion_render", path="plate.ofs", views=["iso"], size=200, save_as="views/plate.png")
    img = r["content"][1]
    assert img["type"] == "image" and base64.b64decode(img["data"])[:4] == b"\x89PNG"
    assert (tmp_path / "views" / "plate.png").is_file()
    r = client.tool("openfusion_build", path="plate.ofs", set={"w": 50}, export=["plate.stl"])
    assert not r["isError"] and (tmp_path / "plate.stl").stat().st_size > 1000


def test_errors_come_back_as_tool_results_not_crashes(client):
    r = client.tool("openfusion_build", path="bad.ofs", script="from openfusion import *\nb = box(length=10, width=10, height=10)\nf = fillet(b, edges=[\"+X+Z\"], r=30)\n")
    assert r["isError"] and "f " in r["content"][0]["text"]
    r = client.tool("openfusion_build", path="../outside.ofs", script="x")
    assert r["isError"] and "outside the folder" in r["content"][0]["text"]
    r = client.tool("openfusion_inspect", path="missing.ofs")
    assert r["isError"] and "no such file" in r["content"][0]["text"]
    assert client.ask("tools/call", {"name": "nope", "arguments": {}})["error"]["code"] == -32602
    assert client.ask("ping")["result"] == {}
    # a script's own print() doesn't break the protocol stream
    r = client.tool("openfusion_build", path="loud.ofs", script="from openfusion import *\nprint('hello')\nb = box(length=1, width=1, height=1)\n")
    assert not r["isError"]


def test_the_guide_is_there_for_clients_without_skills(client):
    text = client.tool("openfusion_guide")["content"][0]["text"]
    assert "openfusion build" in text and not text.startswith("---")
    assert "naming" in client.tool("openfusion_guide", topic="naming")["content"][0]["text"].lower()
    p = client.ask("prompts/get", {"name": "openfusion-modeling"})["result"]
    assert "inspect" in p["messages"][0]["content"]["text"]
    uris = [r["uri"] for r in client.ask("resources/list")["result"]["resources"]]
    assert "openfusion://guide" in uris and "openfusion://guide/naming" in uris


def test_http_transport(tmp_path):
    srv = Server(tmp_path)
    holder = {}
    t = threading.Thread(target=lambda: holder.setdefault("h", serve_http(srv, 0)), daemon=True)
    # (serve_http blocks; run it on a free port and find the port through the server object)
    import http.server
    real = http.server.ThreadingHTTPServer.__init__

    def grab(self, *a, **k):
        real(self, *a, **k)
        holder["srv"] = self
    http.server.ThreadingHTTPServer.__init__ = grab
    try:
        t.start()
        for _ in range(100):
            if "srv" in holder:
                break
            threading.Event().wait(0.05)
    finally:
        http.server.ThreadingHTTPServer.__init__ = real
    port = holder["srv"].server_address[1]

    def post(obj):
        req = urllib.request.Request(f"http://127.0.0.1:{port}/mcp", json.dumps(obj).encode(),
                                     {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
        with urllib.request.urlopen(req) as r:
            return r.status, (json.loads(r.read() or b"null"))
    assert post({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})[1]["result"]["protocolVersion"] == "2025-03-26"
    assert post({"jsonrpc": "2.0", "method": "notifications/initialized"})[0] == 202
    st, r = post({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                  "params": {"name": "openfusion_build", "arguments": {"path": "p.ofs", "script": PLATE}}})
    assert st == 200 and not r["result"]["isError"]
    # a web page on this computer can't drive it: not from another site (a look-alike name
    # included), not through its own name rebound to 127.0.0.1
    for hd in ({"Origin": "https://evil.example"}, {"Origin": "http://localhost.evil.example"},
               {"Host": f"evil.example:{port}"}):
        req = urllib.request.Request(f"http://127.0.0.1:{port}/mcp", json.dumps(
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list"}).encode(), {"Content-Type": "application/json", **hd})
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        assert e.value.code == 403, hd
    holder["srv"].shutdown()


def test_set_takes_only_names_and_numbers(tmp_path):
    """The command line reads a --set value as an expression; a tool call's set= must not be
    a way to pass one."""
    srv = Server(tmp_path)
    (tmp_path / "p.ofs").write_text(PLATE)
    for bad in ({"w": "__import__('os')"}, {"w": True}, {"w": float("nan")}, {"w=1 --x": 2}, ["w", 1]):
        r = srv.call("openfusion_build", {"path": "p.ofs", "set": bad})
        assert r["isError"] and "set" in r["content"][0]["text"], bad
    r = srv.call("openfusion_build", {"path": "p.ofs", "set": {"w": 40}})
    assert not r["isError"], r["content"][0]["text"]
