#!/usr/bin/env python3
"""Drive the tunneled Fusion MCP.
  fx.py run SCRIPT.py        run a Fusion Python script (must define run(_context)), print its output
  fx.py build SCRIPT.py [--pre FILE]... [--group NAME] [--print]
                             run a build script with lib/fusion_helpers.py prepended, then each
                             --pre file, then GROUP = "NAME"; --print shows the assembled script
  fx.py shot DIRECTION OUT   save a screenshot PNG (iso-top-right, front, top, ...)
"""
import base64
import json
import os
import sys
import urllib.request

URL = "http://127.0.0.1:27182/mcp"
HDR = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}


def post(body, sid=None, timeout=600):
    h = dict(HDR)
    if sid:
        h["MCP-Session-Id"] = sid
    req = urllib.request.Request(URL, json.dumps(body).encode(), h, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode()
        sid = r.headers.get("MCP-Session-Id") or sid
    if raw.lstrip().startswith(("event:", "data:")):
        datas = [ln[5:].strip() for ln in raw.splitlines() if ln.startswith("data:")]
        raw = datas[-1] if datas else ""
    return (json.loads(raw) if raw.strip() else None), sid


def call(tool, args):
    _, sid = post({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                              "clientInfo": {"name": "pocket-protector", "version": "0"}}})
    post({"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)
    d, _ = post({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                 "params": {"name": tool, "arguments": args}}, sid)
    return d


def execute(src, unwrap=False):
    d = call("fusion_mcp_execute", {"featureType": "script", "object": {"script": src}})
    res = d.get("result", d)
    for c in res.get("content", []):
        if c.get("type") == "text":
            text = c["text"]
            if unwrap:      # the helpers' main() answers {"message": ...} or {"error": ...}
                try:
                    j = json.loads(text)
                    text = j.get("message") or j.get("error") or text
                except ValueError:
                    pass
            print(text)
    if res.get("isError") or "error" in d:
        print(json.dumps(d)[:4000])
        sys.exit(1)


def assemble(args):
    lib = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib", "fusion_helpers.py")
    script, pre, group, show = None, [], None, False
    it = iter(args)
    for a in it:
        if a == "--pre":
            pre.append(next(it))
        elif a == "--group":
            group = next(it)
        elif a == "--print":
            show = True
        elif script is None:
            script = a
        else:
            sys.exit("fx.py build: unexpected argument %r" % a)
    if script is None:
        sys.exit("fx.py build: no SCRIPT.py given")
    parts = [open(lib).read()] + [open(f).read() for f in pre]
    if group is not None:
        parts.append("GROUP = %r\n" % group)
    parts.append(open(script).read())
    return "\n".join(parts), show


if sys.argv[1] == "run":
    execute(open(sys.argv[2]).read())
elif sys.argv[1] == "build":
    src, show = assemble(sys.argv[2:])
    if show:
        print(src)
    else:
        execute(src, unwrap=True)
elif sys.argv[1] == "shot":
    d = call("fusion_mcp_read", {"queryType": "screenshot", "direction": sys.argv[2]})
    for c in d.get("result", {}).get("content", []):
        if c.get("type") == "image":
            open(sys.argv[3], "wb").write(base64.b64decode(c["data"]))
            print("wrote", sys.argv[3])
            break
    else:
        print(json.dumps(d)[:3000])
        sys.exit(1)
