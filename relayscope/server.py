# -*- coding: utf-8 -*-
"""Local HTTP server: static UI + JSON API. Binds 127.0.0.1 only."""
import json, os, threading, time, uuid, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from . import checks as C
from .core import score_report, Client
from . import report as R

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")

def _read_asset(name):
    """Read a static asset from disk, or from inside a zipapp archive."""
    fp = os.path.join(WEB, name)
    try:
        if os.path.isfile(fp):
            with open(fp, "rb") as f:
                return f.read()
    except Exception:
        pass
    try:
        import pkgutil
        d = pkgutil.get_data("relayscope", "web/" + name)
        if d:
            return d
    except Exception:
        pass
    try:
        import zipfile, sys
        cand = sys.argv[0]
        if cand and os.path.isfile(cand) and zipfile.is_zipfile(cand):
            with zipfile.ZipFile(cand) as z:
                for inner in ("relayscope/web/" + name, "web/" + name):
                    if inner in z.namelist():
                        return z.read(inner)
    except Exception:
        pass
    return None




JOBS = {}
LOCK = threading.Lock()


def _json(h, obj, code=200):
    b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    h.send_response(code)
    h.send_header("Content-Type", "application/json; charset=utf-8")
    h.send_header("Content-Length", str(len(b)))
    h.send_header("Cache-Control", "no-store")
    h.end_headers()
    h.wfile.write(b)


def _text(h, s, ctype="text/html; charset=utf-8", code=200):
    b = s.encode("utf-8") if isinstance(s, str) else s
    h.send_response(code)
    h.send_header("Content-Type", ctype)
    h.send_header("Content-Length", str(len(b)))
    h.end_headers()
    h.wfile.write(b)


class Handler(BaseHTTPRequestHandler):
    server_version = "RelayScope/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    # ---------------- static ----------------
    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        q = parse_qs(u.query)
        if p == "/" or p == "/index.html":
            return self._file("index.html", "text/html; charset=utf-8")
        if p in ("/app.js", "/style.css"):
            ct = "application/javascript; charset=utf-8" if p.endswith(".js") else "text/css; charset=utf-8"
            return self._file(p[1:], ct)
        if p == "/api/health":
            return _json(self, {"ok": True, "checks": len(C.CHECKS)})
        if p == "/api/checks":
            return _json(self, [{"id": s["id"], "name": s["name"], "cat": s["cat"],
                                 "weight": s["weight"], "slow": s["slow"],
                                 "modes": [m for m in C.MODES if C.in_mode(s, m)]}
                                for s in C.CHECKS])
        if p == "/api/models":
            return self._models(q)
        if p == "/api/progress":
            return self._progress(q)
        if p == "/api/report":
            return self._report(q)
        return _text(self, "not found", "text/plain", 404)

    def _file(self, name, ctype):
        data = _read_asset(name)
        if data is None:
            return _text(self, "missing " + name, "text/plain", 404)
        _text(self, data, ctype)

    # ---------------- POST ----------------
    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            return _json(self, {"error": "bad json"}, 400)
        if u.path == "/api/run":
            return self._run(body)
        if u.path == "/api/stop":
            jid = body.get("job")
            j = JOBS.get(jid)
            if j:
                j["stop"] = True
                return _json(self, {"ok": True})
            return _json(self, {"error": "no job"}, 404)
        return _json(self, {"error": "not found"}, 404)

    # ---------------- api impl ----------------
    def _models(self, q):
        base = (q.get("base") or [""])[0]
        key = (q.get("key") or [""])[0]
        if not base:
            return _json(self, {"error": "base required"}, 400)
        try:
            c = Client(base, key, timeout=30)
            x = c.get("/v1/models")
            if not x.ok:
                return _json(self, {"error": "HTTP %s" % x.status, "detail": x.text[:300]})
            data = x.json.get("data") if isinstance(x.json, dict) else []
            ids = [m.get("id") for m in data if isinstance(m, dict) and m.get("id")]
            return _json(self, {"models": ids, "count": len(ids)})
        except Exception as e:
            return _json(self, {"error": "%s: %s" % (type(e).__name__, e)})

    def _run(self, body):
        base = (body.get("base") or "").strip()
        key = (body.get("key") or "").strip()
        model = (body.get("model") or "").strip()
        if not base or not model:
            return _json(self, {"error": "base 与 model 必填"}, 400)
        tiers = [t.strip() for t in (body.get("tiers") or "").split(",") if t.strip()]
        only = body.get("only") or None
        cats = body.get("categories") or None
        heavy = bool(body.get("heavy"))
        aux = (body.get("aux_key") or "").strip() or None
        jid = uuid.uuid4().hex[:12]
        job = {"id": jid, "state": "running", "done": 0, "total": len(C.CHECKS),
               "current": "", "started": time.time(), "stop": False,
               "results": [], "summary": None,
               "meta": {"base": base, "model": model, "mode": (body.get("mode") or "full")},
               "elapsed": 0}
        JOBS[jid] = job
        ctx = C.Ctx(base, key, model, tiers=tiers, protocol=(body.get("protocol") or "openai"),
                    aux_key=aux, timeout=body.get("timeout") or 120, heavy=heavy,
                    mode=(body.get("mode") or "full"))

        # resolve model list early (A1 also does it; cheap)
        def progress(i, total, r):
            job["done"] = i
            job["total"] = total
            job["current"] = "%s %s" % (r.id, r.name)
            job["results"].append({"id": r.id, "name": r.name, "cat": r.category,
                                   "status": r.status, "score": round(r.score, 3),
                                   "ms": r.ms,
                                   "findings": [{"ok": f.ok, "severity": f.severity,
                                                 "title": f.title} for f in r.findings]})

        def worker():
            try:
                try:
                    mx = ctx.client.get("/v1/models")
                    if mx.ok and isinstance(mx.json, dict):
                        ctx.models = [m.get("id") for m in (mx.json.get("data") or [])
                                      if isinstance(m, dict) and m.get("id")]
                except Exception:
                    ctx.models = []
                res = C.run_all(ctx, on_progress=progress, only=only, categories=cats,
                                mode=(body.get("mode") or "full"))
                s = score_report(res)
                job["summary"] = s
                job["results_full"] = [
                    {"id": r.id, "name": r.name, "cat": r.category, "status": r.status,
                     "score": r.score, "weight": r.weight, "ms": r.ms, "error": r.error,
                     "data": r.data,
                     "findings": [f.__dict__ for f in r.findings]} for r in res]
                job["elapsed"] = round(time.time() - job["started"], 1)
                job["meta"]["model_count"] = len(ctx.models)
                job["meta"]["elapsed"] = job["elapsed"]
                job["state"] = "done"
            except Exception as e:
                job["state"] = "error"
                job["error"] = "%s: %s" % (type(e).__name__, e)

        threading.Thread(target=worker, daemon=True).start()
        return _json(self, {"job": jid, "total": job["total"]})

    def _progress(self, q):
        jid = (q.get("job") or [""])[0]
        j = JOBS.get(jid)
        if not j:
            return _json(self, {"error": "no job"}, 404)
        out = {k: j.get(k) for k in ("id", "state", "done", "total", "current", "elapsed", "error")}
        out["results"] = j.get("results", [])
        out["summary"] = j.get("summary")
        return _json(self, out)

    def _report(self, q):
        jid = (q.get("job") or [""])[0]
        fmt = (q.get("format") or ["html"])[0]
        j = JOBS.get(jid)
        if not j or j["state"] != "done":
            return _text(self, "job not ready", "text/plain", 404)
        if fmt == "json":
            b = json.dumps({"meta": j["meta"], "summary": j["summary"],
                            "results": j.get("results_full", [])}, ensure_ascii=False, indent=2)
            return _text(self, b, "application/json; charset=utf-8")
        # rebuild Result objects for renderer
        from .core import Result, Finding
        objs = []
        for d in j.get("results_full", []):
            r = Result(id=d["id"], name=d["name"], category=d["cat"], status=d["status"],
                       score=d["score"], weight=d["weight"], ms=d["ms"], data=d["data"],
                       error=d.get("error", ""))
            for f in d["findings"]:
                r.findings.append(Finding(**f))
            objs.append(r)
        page = R.render_html(j["meta"], objs, j["summary"], jid)
        return _text(self, page, "text/html; charset=utf-8")


def serve(host="127.0.0.1", port=8899, open_browser=True):
    srv = ThreadingHTTPServer((host, port), Handler)
    url = "http://%s:%d/" % (host, port)
    print("RelayScope 已启动： %s" % url)
    print("密钥只在内存中，不落盘、不上传。Ctrl+C 停止。")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        srv.server_close()
