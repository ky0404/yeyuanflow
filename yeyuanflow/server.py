# -*- coding: utf-8 -*-
"""Local HTTP server: single-page UI + JSON API. Binds 127.0.0.1 only.

设计约束：
- 只监听回环地址，Key 只在内存与本机配置里，永不出现在返回给浏览器的响应中。
- 静态资源三路取：磁盘 / pkgutil / zipapp，保证 exe 打包后仍能读到。
"""
import hashlib
import json
import sys
import os
import threading
import time
import urllib.request
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from . import __version__
from . import checks as C
from .core import CATEGORIES, score_report, Client
from . import report as R

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")

def _writable(d):
    """能不能在这个目录里建文件——被杀的加固机器上，光 os.makedirs 成功不算数。"""
    try:
        os.makedirs(d, exist_ok=True)
        probe = os.path.join(d, ".write_test")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
        return True
    except Exception:
        return False


def _pick_home():
    """找一个真能写的数据目录。

    顺序：显式设置 > 用户本地数据 > 用户家目录 > 程序自己旁边 > 临时目录。
    有些机器的防护软件会拦住陌生 exe 往家目录写，这时候要能自己退到下一个，
    而不是让用户看见「存档失败：[Errno 13]」。
    """
    env = os.environ.get("YEYUANFLOW_HOME")
    cands = []
    if env:
        cands.append(env)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        cands.append(os.path.join(local, "yeyuanflow"))
    cands.append(os.path.join(os.path.expanduser("~"), ".yeyuanflow"))
    try:
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        cands.append(os.path.join(exe_dir, "data"))
    except Exception:
        pass
    import tempfile
    try:
        cands.append(os.path.join(tempfile.gettempdir(), "yeyuanflow"))
    except Exception:
        pass
    for d in cands:
        if d and _writable(d):
            return d
    return cands[1] if len(cands) > 1 else cands[0]


HOME_DIR = _pick_home()
CONFIG_PATH = os.path.join(HOME_DIR, "config.json")
REPORT_DIR = os.path.join(HOME_DIR, "reports")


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
        d = pkgutil.get_data("yeyuanflow", "web/" + name)
        if d:
            return d
    except Exception:
        pass
    try:
        import zipfile, sys
        cand = sys.argv[0]
        if cand and os.path.isfile(cand) and zipfile.is_zipfile(cand):
            with zipfile.ZipFile(cand) as z:
                for inner in ("yeyuanflow/web/" + name, "web/" + name):
                    if inner in z.namelist():
                        return z.read(inner)
    except Exception:
        pass
    return None


def _canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")


def _fingerprint(payload):
    return hashlib.sha256(_canon(payload)).hexdigest()


def load_config():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_config(cfg):
    try:
        os.makedirs(HOME_DIR, exist_ok=True)
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CONFIG_PATH)
        return True
    except Exception:
        return False


JOBS = {}
LOCK = threading.Lock()


# ---------------------------------------------------------------- 版本更新检查
# 只读 GitHub 公开 Releases，匿名请求，失败一律静默（不打扰用户，不影响检测）。
_RELEASES_URL = "https://github.com/ky0404/yeyuanflow/releases/latest"
_UPDATE_API = "https://api.github.com/repos/ky0404/yeyuanflow/releases/latest"
_UPDATE_TTL = 6 * 3600
_UPDATE_CACHE = {"at": 0.0, "data": None}


def _ver_tuple(v):
    out = []
    for part in str(v).lstrip("vV").split("."):
        num = ""
        for ch in part:
            if not ch.isdigit():
                break
            num += ch
        out.append(int(num) if num else 0)
    return tuple(out)


def latest_release():
    now = time.time()
    if _UPDATE_CACHE["data"] and now - _UPDATE_CACHE["at"] < _UPDATE_TTL:
        return _UPDATE_CACHE["data"]
    info = {"ok": False, "reason": "unreachable"}
    try:
        req = urllib.request.Request(_UPDATE_API, headers={
            "User-Agent": "yeyuanflow/" + __version__,
            "Accept": "application/vnd.github+json",
        })
        with urllib.request.urlopen(req, timeout=6) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        tag = str(data.get("tag_name") or "").strip()
        if tag:
            info = {"ok": True, "latest": tag.lstrip("vV"),
                    "url": data.get("html_url") or _RELEASES_URL,
                    "notes": (data.get("body") or "")[:600],
                    "published": data.get("published_at") or ""}
    except Exception as e:                      # 断网/限流/被墙都走这里
        info = {"ok": False, "reason": type(e).__name__}
    _UPDATE_CACHE.update({"at": now, "data": info})
    return info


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
    h.send_header("Cache-Control", "no-store")
    h.end_headers()
    h.wfile.write(b)


class Handler(BaseHTTPRequestHandler):
    server_version = "YeyuanFlow/" + __version__
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def version_string(self):
        # HTTP 头必须是 latin-1，中文会直接抛 UnicodeEncodeError
        return self.server_version

    def log_message(self, fmt, *args):
        pass

    # ---------------- static ----------------
    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        q = parse_qs(u.query)
        if p in ("/", "/index.html"):
            return self._file("index.html", "text/html; charset=utf-8")
        if p in ("/app.js", "/style.css"):
            ct = ("application/javascript; charset=utf-8" if p.endswith(".js")
                  else "text/css; charset=utf-8")
            return self._file(p[1:], ct)
        if p == "/api/health":
            return _json(self, {
                "ok": True,
                "version": __version__,
                "home": HOME_DIR,
                "checks": len(C.CHECKS),
                "categories": [{"key": k, "name": n, "weight": w} for k, n, w in CATEGORIES],
            })
        if p == "/api/update":
            return self._update(q)
        if p == "/api/checks":            return _json(self, [{"id": s["id"], "name": s["name"], "cat": s["cat"],
                                 "weight": s["weight"], "slow": s["slow"],
                                 "modes": [m for m in C.MODES if C.in_mode(s, m)]}
                                for s in C.CHECKS])
        if p == "/api/config":
            return self._config_get()
        if p == "/api/models":
            return self._models(q)
        if p == "/api/progress":
            return self._progress(q)
        if p == "/api/report":
            return self._report(q)
        if p == "/api/verify":
            return self._verify(q)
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
        if u.path == "/api/config":
            return self._config_post(body)
        if u.path == "/api/publish":
            return self._publish(body)
        return _json(self, {"error": "not found"}, 404)

    # ---------------- api impl ----------------
    def _config_get(self):
        cfg = load_config()
        return _json(self, {
            "base": cfg.get("base", ""),
            "model": cfg.get("model", ""),
            "mode": cfg.get("mode", "quick"),
            "tiers": cfg.get("tiers", ""),
            "timeout": cfg.get("timeout", 120),
            "has_key": bool(cfg.get("key")),
            "saved_any": bool(cfg),
        })

    def _config_post(self, body):
        cfg = load_config()
        for k in ("base", "model", "mode", "tiers"):
            if k in body:
                cfg[k] = str(body.get(k) or "")
        if "timeout" in body:
            try:
                cfg["timeout"] = max(10, min(600, int(body.get("timeout") or 120)))
            except Exception:
                cfg["timeout"] = 120
        if body.get("remember"):
            if body.get("key"):
                cfg["key"] = str(body["key"]).strip()
        else:
            cfg.pop("key", None)
        ok = save_config(cfg)
        return _json(self, {"ok": ok, "has_key": bool(cfg.get("key"))})

    def _update(self, q):
        cur = (q.get("current") or [__version__])[0]
        info = latest_release()
        out = dict(info)
        out["current"] = cur
        out["newer"] = bool(info.get("ok") and _ver_tuple(info["latest"]) > _ver_tuple(cur))
        return _json(self, out)

    def _models(self, q):
        base = (q.get("base") or [""])[0]
        key = (q.get("key") or [""])[0] or load_config().get("key", "")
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

    def _selection(self, mode, cats):
        sel = [s for s in C.CHECKS if C.in_mode(s, mode)]
        if cats:
            sel = [s for s in sel if s["cat"] in cats]
        return sel

    def _run(self, body):
        base = (body.get("base") or "").strip()
        key = (body.get("key") or "").strip() or load_config().get("key", "")
        model = (body.get("model") or "").strip()
        mode = body.get("mode") or "quick"
        if not base or not model:
            return _json(self, {"error": "base 与 model 必填"}, 400)
        if not key:
            return _json(self, {"error": "缺少 API Key"}, 400)
        tiers = [t.strip() for t in (body.get("tiers") or "").split(",") if t.strip()]
        only = body.get("only") or None
        cats = [c for c in (body.get("categories") or []) if c] or None
        heavy = bool(body.get("heavy"))
        aux = (body.get("aux_key") or "").strip() or None

        sel = self._selection(mode, cats)
        jid = uuid.uuid4().hex[:12]
        by_cat = {}
        for k, n, w in CATEGORIES:
            n_sel = len([s for s in sel if s["cat"] == k])
            if n_sel:
                by_cat[k] = {"done": 0, "total": n_sel}
        job = {"id": jid, "state": "running", "done": 0, "total": len(sel),
               "current": "", "started": time.time(), "stop": False,
               "results": [], "live": [], "by_category": by_cat,
               "percent": 0, "summary": None,
               "meta": {"base": base, "model": model, "mode": mode},
               "elapsed": 0}
        JOBS[jid] = job
        ctx = C.Ctx(base, key, model, tiers=tiers,
                    protocol=(body.get("protocol") or "openai"),
                    aux_key=aux, timeout=body.get("timeout") or 120, heavy=heavy,
                    mode=mode)

        def progress(i, total, r):
            job["done"] = i
            job["total"] = total
            job["current"] = "%s %s" % (r.id, r.name)
            job["elapsed"] = round(time.time() - job["started"], 1)
            job["percent"] = int(min(100, round(i * 100.0 / total))) if total else 0
            job["results"].append({"id": r.id, "name": r.name, "cat": r.category,
                                   "status": r.status, "score": round(r.score, 3),
                                   "ms": r.ms,
                                   "findings": [{"ok": f.ok, "severity": f.severity,
                                                 "title": f.title} for f in r.findings]})
            live = {"id": r.id, "name": r.name, "status": r.status,
                    "score": r.score, "ms": r.ms}
            job["live"] = (job["live"] + [live])[-24:]
            b = job["by_category"].get(r.category)
            if b:
                b["done"] = min(b["total"], b["done"] + 1)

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
                                mode=mode)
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
                job["meta"]["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                job["meta"]["serial"] = R.report_serial(job["meta"], res, s)
                job["state"] = "stopped" if job["stop"] else "done"
                if job["stop"]:
                    job["state"] = "stopped"
            except Exception as e:
                job["state"] = "error"
                job["error"] = "%s: %s" % (type(e).__name__, e)

        threading.Thread(target=worker, daemon=True).start()
        return _json(self, {"job": jid, "total": len(sel), "meta": job["meta"]})

    def _progress(self, q):
        jid = (q.get("job") or [""])[0]
        j = JOBS.get(jid)
        if not j:
            return _json(self, {"error": "no job"}, 404)
        out = {k: j.get(k) for k in ("id", "state", "done", "total", "current",
                                     "elapsed", "error", "percent", "by_category",
                                     "live", "summary", "meta")}
        out["results"] = j.get("results", [])
        return _json(self, out)

    def _report(self, q):
        jid = (q.get("job") or [""])[0]
        fmt = (q.get("format") or ["html"])[0]
        j = JOBS.get(jid)
        if not j or j.get("state") not in ("done", "stopped"):
            return _text(self, "job not ready", "text/plain", 404)
        if fmt == "json":
            b = json.dumps({"meta": j["meta"], "summary": j["summary"],
                            "results": j.get("results_full", [])},
                           ensure_ascii=False, indent=2)
            return _text(self, b, "application/json; charset=utf-8")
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

    # ---------------- publish / verify ----------------
    def _publish(self, body):
        jid = body.get("job")
        j = JOBS.get(jid)
        if not j or j.get("state") not in ("done", "stopped"):
            return _json(self, {"ok": False, "error": "报告还没生成完"}, 400)
        payload = {"meta": j["meta"], "summary": j["summary"],
                   "results": j.get("results_full", [])}
        serial = R.report_serial(
            j["meta"],
            [_ResultShim(d) for d in j.get("results_full", [])],
            j["summary"])
        fp = _fingerprint(payload)
        rec = {"serial": serial, "hash": fp,
               "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
               "site": j["meta"].get("base", ""), "model": j["meta"].get("model", ""),
               "overall": (j["summary"] or {}).get("overall"),
               "verdict": (j["summary"] or {}).get("verdict"),
               "payload": payload}
        try:
            os.makedirs(REPORT_DIR, exist_ok=True)
            with open(os.path.join(REPORT_DIR, serial + ".json"), "w",
                      encoding="utf-8") as f:
                json.dump(rec, f, ensure_ascii=False)
        except Exception as e:
            return _json(self, {"ok": False, "error": (
                "存档失败：%s。报告存放目录 %s 写不进去——常见原因是安全软件拦了本程序，"
                "把它加入信任列表，或用环境变量 YEYUANFLOW_HOME 指定一个可写目录。"
                % (e, HOME_DIR))})
        return _json(self, {"ok": True, "serial": serial, "hash": fp,
                            "local": True,
                            "verifyUrl": "http://127.0.0.1:%d/#verify" % self.server.server_address[1]})

    def _verify(self, q):
        serial = (q.get("serial") or [""])[0].strip().upper()
        if not serial:
            return _json(self, {"found": False})
        path = os.path.join(REPORT_DIR, serial + ".json")
        if not os.path.isfile(path):
            return _json(self, {"found": False, "serial": serial})
        try:
            with open(path, "r", encoding="utf-8") as f:
                rec = json.load(f)
        except Exception as e:
            return _json(self, {"found": True, "intact": False, "error": str(e)})
        actual = _fingerprint(rec.get("payload"))
        return _json(self, {
            "found": True,
            "intact": actual == rec.get("hash"),
            "serial": serial,
            "hash_expected": rec.get("hash"),
            "hash_actual": actual,
            "site": rec.get("site"),
            "model": rec.get("model"),
            "overall": rec.get("overall"),
            "verdict": rec.get("verdict"),
            "created_at": rec.get("created_at"),
        })


class _ResultShim(object):
    """report_serial 只需要 id/status/score 三个属性。"""

    def __init__(self, d):
        self.id = d.get("id", "")
        self.status = d.get("status", "")
        self.score = d.get("score", 0)


class _Server(ThreadingHTTPServer):
    # Windows 上 SO_REUSEADDR 允许两个进程绑同一端口，请求随机落到旧进程，
    # 表现为「刷新一下界面就变了」。这里禁掉复用，端口被占就让 bind 直接失败。
    allow_reuse_address = False
    daemon_threads = True


def _already_running(host, port):
    """端口上跑的是不是本程序。是的话返回版本号，否则 None。"""
    try:
        with urllib.request.urlopen("http://%s:%d/api/health" % (host, port), timeout=2.0) as r:
            d = json.loads(r.read().decode("utf-8"))
        if isinstance(d, dict) and d.get("ok") and d.get("version"):
            return str(d["version"])
    except Exception:
        return None
    return None


def serve(host="127.0.0.1", port=8899, open_browser=True, strict_port=True):
    srv = None
    last = None
    for p in range(port, port + (1 if strict_port else 20)):
        try:
            srv = _Server((host, p), Handler)
            port = p
            break
        except OSError as e:
            last = e
            srv = None
            # 端口被占：先看是不是已经在跑的自己，是就直接把浏览器指过去
            running = _already_running(host, p)
            if running:
                url = "http://%s:%d/" % (host, p)
                print("烨媛筛流 已经在运行（%s）： %s" % (running, url))
                if open_browser:
                    webbrowser.open(url)
                return
    if srv is None:
        raise RuntimeError("端口 %d 被占用：%s" % (port, last))
    url = "http://%s:%d/" % (host, port)
    print("烨媛筛流 已启动： %s" % url)
    print("密钥只在本机，不出现在任何返回给浏览器的响应里。Ctrl+C 停止。")
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        srv.server_close()
