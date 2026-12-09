#!/usr/bin/env python3
"""Local server for the node-graph board: serves viewer/ and reads/saves the founder's regimen record.

  GET  /api/regimen   -> records/regimen.json (or the card-derived default, source "cards")
  POST /api/regimen   {in_use: [agent ids], note} -> append history, write record, rebuild graph + viewer data
Binds 127.0.0.1 only. Usage: python3 -I tools/graph_serve.py [--port 8765]
"""
import datetime, http.server, json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REC = os.path.join(ROOT, "records", "regimen.json")
BUILD = ["tools/graph_build.py", "tools/viewer_export.py", "tools/graph_viz_export.py"]


def agents():
    return {json.loads(l)["id"][6:]: json.loads(l) for l in open(os.path.join(ROOT, "graph", "nodes.jsonl")) if '"type": "agent"' in l}


def current():
    if os.path.exists(REC):
        return dict(json.load(open(REC)), source="record")
    A = agents()
    return {"current": {"saved": None, "in_use": sorted(a for a, n in A.items() if n.get("in_regimen")), "note": None},
            "history": [], "source": "cards"}


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=os.path.join(ROOT, "viewer"), **k)

    def _json(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/api/regimen"):
            return self._json(200, current())
        return super().do_GET()

    def do_POST(self):
        if not self.path.startswith("/api/regimen"):
            return self._json(404, {"ok": False, "error": "not found"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            new = sorted(set(body["in_use"]))
        except Exception as e:
            return self._json(400, {"ok": False, "error": f"bad request: {e}"})
        unknown = [a for a in new if a not in agents()]
        if unknown:
            return self._json(400, {"ok": False, "error": "unknown interventions: " + ", ".join(unknown)})
        cur = current()
        old = set(cur["current"]["in_use"])
        now = datetime.datetime.now().isoformat(timespec="seconds")
        note = (body.get("note") or "").strip() or None
        rec = {"_about": "Founder's actual regimen record, written only by tools/graph_serve.py. graph_build.py uses current.in_use "
                         "as the stack. History is append-only. Source cards are untouched.",
               "current": {"saved": now, "in_use": new, "note": note},
               "history": cur.get("history", []) + [{"saved": now, "added": sorted(set(new) - old), "removed": sorted(old - set(new)), "note": note}]}
        os.makedirs(os.path.dirname(REC), exist_ok=True)
        tmp = REC + ".part"
        json.dump(rec, open(tmp, "w"), ensure_ascii=False, indent=1); os.replace(tmp, REC)
        log, ok = [], True
        for s in BUILD:
            r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, s)], cwd=ROOT, capture_output=True, text=True)
            log.append(f"$ {s}\n{r.stdout[-1500:]}{r.stderr[-1500:]}")
            if r.returncode:
                ok = False; break
        return self._json(200 if ok else 500, {"ok": ok, "record": rec, "log": "\n".join(log)})


if __name__ == "__main__":
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8765
    print(f"Treatment board: http://127.0.0.1:{port}/graph.html  (Ctrl-C to stop)")
    http.server.ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
