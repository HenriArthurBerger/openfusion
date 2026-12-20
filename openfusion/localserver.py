"""The web server behind the app and the viewer: on this computer only (127.0.0.1).

Listening on 127.0.0.1 keeps other computers out, but not web pages: any site open in a
browser on this computer can send requests to 127.0.0.1 (a form or fetch() posting to it), or
point its own host name at 127.0.0.1 (DNS rebinding) and read the answers. The servers here
run the part's script, so they check every request:

* host_ok: the Host header names this computer (127.0.0.1, localhost or ::1). A rebound
  name (evil.example pointing at 127.0.0.1) still sends its own name, so it is turned away.
* origin_ok: a request a page makes carries that page's Origin; only pages served from this
  computer pass. Requests without one (curl, Python, the tests) pass.
* The modeling app also requires its per-launch token on every POST (see gui/server.py).
"""
from __future__ import annotations

import socketserver
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit

LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})


class LocalServer(ThreadingHTTPServer):
    """A ThreadingHTTPServer that skips the host name lookup http.server does when it starts
    (socket.getfqdn). On a Mac that lookup can go out on the local network, which made macOS
    ask for Local Network access although the app only ever talks to itself."""

    daemon_threads = True

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "localhost", self.server_address[1]


def _hostname(netloc: str) -> str | None:
    try:
        return urlsplit("//" + netloc).hostname
    except ValueError:
        return None


def host_ok(headers) -> bool:
    """The request was addressed to this computer by name or address (not a rebound name)."""
    host = headers.get("Host")
    return bool(host) and _hostname(host) in LOOPBACK


def origin_ok(headers) -> bool:
    """No Origin (not sent by a web page), or a page served from this computer."""
    origin = headers.get("Origin")
    if origin is None:
        return True
    try:
        u = urlsplit(origin)
    except ValueError:
        return False
    return u.scheme in ("http", "https") and u.hostname in LOOPBACK


FORBIDDEN = {"error": "This request didn't come from the OpenFusion app on this computer, so it was refused."}
