"""A long-lived `openfusion` command runner: the MCP server's warm worker.

Starting Python and loading the geometry kernel takes longer than building most parts, and a
fresh process forgets every step it built. The MCP server therefore keeps one of these running
and sends it commands, one JSON line each, on stdin:

    {"args": ["build", "/abs/part.ofs", "--quiet"]}

It runs them as `openfusion <args>` would, with one engine cache shared by every command (an
edit near the end of a script rebuilds only the end), and answers on its protocol channel:

    {"code": 0, "out": "<everything the command printed>"}

The protocol channel is a copy of the stdout it was started with; the real stdout and stderr
are pointed at a file while a command runs, so whatever the command, Python or the kernel's C++
prints lands in "out" and never in the protocol. The server stops and restarts a worker that
takes too long, crashes or has run many commands (see mcp_server.Worker).
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback


def run_captured(fn, args):
    """Run fn(args) with file descriptors 1 and 2 caught: (exit code, text it printed)."""
    sys.stdout.flush()
    sys.stderr.flush()
    with tempfile.TemporaryFile() as tmp:
        saved = os.dup(1), os.dup(2)
        os.dup2(tmp.fileno(), 1)
        os.dup2(tmp.fileno(), 2)
        # (and Python's own streams, in case they aren't the process's: under a test runner)
        text = open(tmp.fileno(), "w", encoding="utf-8", buffering=1, closefd=False)
        streams = sys.stdout, sys.stderr
        sys.stdout = sys.stderr = text
        try:
            try:
                code = fn(args) or 0
            except SystemExit as e:              # argparse errors, sys.exit in a script
                code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
                if isinstance(e.code, str):
                    print(e.code, file=sys.stderr)
            except BaseException:                # noqa: BLE001  (report anything; keep serving)
                traceback.print_exc()
                code = 1
        finally:
            text.close()                         # (flushes; the file stays open: closefd=False)
            sys.stdout, sys.stderr = streams
            os.dup2(saved[0], 1)
            os.dup2(saved[1], 2)
            os.close(saved[0])
            os.close(saved[1])
        tmp.seek(0)
        return int(code), tmp.read().decode("utf-8", errors="replace").strip()


def serve(inp, proto):
    from . import cli
    from .document import Engine
    from . import export, modelinfo, render  # noqa: F401  (loaded now, not on the first command)
    cli.SHARED_ENGINE = Engine()
    cli._quiet_occt()
    proto.write(json.dumps({"ready": True, "pid": os.getpid()}) + "\n")
    proto.flush()
    for line in inp:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            args = req["args"]
            if not (isinstance(args, list) and all(isinstance(a, str) for a in args)):
                raise ValueError("args must be a list of strings")
        except (ValueError, KeyError, TypeError) as e:
            reply = {"code": 2, "out": f"bad request: {e}"}
        else:
            code, out = run_captured(cli.main, args)
            reply = {"code": code, "out": out}
        proto.write(json.dumps(reply) + "\n")
        proto.flush()


def main():  # pragma: no cover  (runs as the worker process; the tests drive serve() and the server)
    proto = os.fdopen(os.dup(1), "w", encoding="utf-8")
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, 1)                         # nothing printed between commands reaches the protocol
    serve(sys.stdin, proto)


if __name__ == "__main__":  # pragma: no cover
    main()
