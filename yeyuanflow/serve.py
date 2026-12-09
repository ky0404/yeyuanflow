# -*- coding: utf-8 -*-
"""报告托管与核验服务（纯标准库，无第三方依赖）。

只做一件事：把本地生成的报告收下来、验指纹、给一个可核验的短链。
**不在云端跑检测**——那等于让用户把 API key 交出来，是这个项目最不该做的事。

接口
----
POST /api/publish          上报一份 report.json（需 Bearer 令牌）
GET  /r/<serial>           渲染报告（带水印与流水号）
GET  /api/verify/<serial>  机器可读的核验结果
GET  /api/report/<serial>.json  原始 JSON（供第三方复算指纹）
GET  /healthz              健康检查
GET  /                     首页：按流水号查报告

指纹规则与服务端职责
--------------------
流水号由报告内容算出（见 report.report_serial）。服务端收到后**自己重算一遍**，
与客户端申报的编号比对，不一致直接 409 拒收。于是：

- 编号即内容摘要，改一个字编号就变；
- 服务端存档的编号永远与存档内容自洽，无法「存一份改过的报告」。

启动
----
    python run_server.py --port 8899 --data ./data --token SECRET

令牌也可用环境变量 YSF_PUBLISH_TOKEN 提供；不设令牌则**关闭上报**（只读模式）。
"""
import hashlib
import hmac
import html
import io
import json
import os
import re
import threading
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import report as R
from .core import Result, Finding

SERIAL_RE = re.compile(r"^YS-\d{8}-[0-9A-F]{8}$")
MAX_BODY = 8 * 1024 * 1024          # 单份报告上限 8MB
PUBLISH_PER_HOUR = 60               # 单 IP 每小时上报上限
PUBLISH_PER_MINUTE = 10


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def recompute_serial(payload):
    """用报告内容重算流水号。payload 结构同 report.json。"""
    meta = payload.get("meta") or {}
    summary = payload.get("summary") or {}
    results = payload.get("results") or []
    if not isinstance(results, list):
        raise ValueError("results 必须是数组")
    shims = []
    for r in results:
        if not isinstance(r, dict) or "id" not in r:
            raise ValueError("results 中每条都必须带 id")
        shims.append(Result(id=str(r.get("id")), name=str(r.get("name") or ""),
                            category=str(r.get("cat") or ""),
                            status=str(r.get("status") or "skip"),
                            score=float(r.get("score") or 0)))
    return R.report_serial(meta, shims, summary)


def to_results(payload):
    """把 report.json 还原成 Result 对象，供 render_html 使用。"""
    out = []
    for r in payload.get("results") or []:
        o = Result(id=str(r.get("id")), name=str(r.get("name") or ""),
                   category=str(r.get("cat") or "misc"),
                   status=str(r.get("status") or "skip"),
                   score=float(r.get("score") or 0),
                   ms=float(r.get("ms") or 0),
                   error=str(r.get("error") or ""),
                   data=r.get("data") if isinstance(r.get("data"), dict) else {})
        for f in r.get("findings") or []:
            if not isinstance(f, dict):
                continue
            try:
                o.findings.append(Finding(
                    ok=bool(f.get("ok", True)),
                    severity=str(f.get("severity") or "info"),
                    title=str(f.get("title") or ""),
                    detail=str(f.get("detail") or ""),
                    evidence=str(f.get("evidence") or "")))
            except Exception:
                continue
        out.append(o)
    return out


SHOP_DEFAULT = {
    "email": "",
    "wechat": "",
    "xianyu": "",
    "plans": [
        {"name": "本机检测", "price": "免费", "note": "62 项全开、不限次数、报告带编号与水印"},
        {"name": "云端核验 · 试用", "price": "3 份", "note": "短链 + 存档，先看效果"},
        {"name": "云端核验 · 次包", "price": "", "note": "按份计，用完再买，不自动续费"},
        {"name": "云端核验 · 月付", "price": "", "note": "不限份数 + 历史对比 + API"},
        {"name": "私有化部署", "price": "", "note": "装到你自己的服务器，含一次远程配置"},
    ],
}


def load_shop(path=None):
    """读 shop.json；缺字段用默认值补齐。没有这个文件也能跑。"""
    cfg = json.loads(json.dumps(SHOP_DEFAULT))  # 深拷贝
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cand = [path] if path else [os.path.join(here, "shop.json"),
                                os.path.join(os.getcwd(), "shop.json")]
    for c in cand:
        if c and os.path.exists(c):
            try:
                with io.open(c, encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    for k in ("email", "wechat", "xianyu"):
                        if data.get(k):
                            cfg[k] = str(data[k])
                    if isinstance(data.get("plans"), list) and data["plans"]:
                        cfg["plans"] = data["plans"]
            except Exception:
                pass
            break
    return cfg


def _render_plans(cfg):
    out = []
    for p in cfg.get("plans") or []:
        if not isinstance(p, dict):
            continue
        name = html.escape(str(p.get("name") or ""))
        price = html.escape(str(p.get("price") or ""))
        note = html.escape(str(p.get("note") or ""))
        out.append('<div class="plan"><div><b>%s</b><br><span>%s</span></div>'
                   '<div class="price">%s</div></div>' % (name, note, price))
    return "\n".join(out) or '<p><small>还没有配置价目，编辑 shop.json 即可。</small></p>'


def _render_contact(cfg):
    out = []
    if cfg.get("email"):
        e = html.escape(str(cfg["email"]))
        out.append('<a href="mailto:%s">邮件 %s</a>' % (e, e))
    if cfg.get("xianyu"):
        u = html.escape(str(cfg["xianyu"]))
        out.append('<a href="%s" rel="noopener">闲鱼店铺</a>' % u)
    if cfg.get("wechat"):
        w = html.escape(str(cfg["wechat"]))
        out.append('<a href="javascript:void 0">微信：%s</a>' % w)
    if not out:
        out.append('<p><small>联系信息未配置：编辑项目根目录的 shop.json，'
                   '填 email / xianyu / wechat 即可显示在这里。</small></p>')
    return "\n".join(out)


class Throttle:
    """按 IP 的滑动窗口限流，够用且不需要任何依赖。"""

    def __init__(self):
        self._hit = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key):
        now = time.time()
        with self._lock:
            q = self._hit[key]
            while q and now - q[0] > 3600:
                q.popleft()
            minute = sum(1 for t in q if now - t <= 60)
            if minute >= PUBLISH_PER_MINUTE or len(q) >= PUBLISH_PER_HOUR:
                return False
            q.append(now)
            return True


class Store:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.dir = os.path.join(self.root, "reports")
        os.makedirs(self.dir, exist_ok=True)
        self._lock = threading.Lock()

    def path(self, serial):
        if not SERIAL_RE.match(serial or ""):
            return None
        return os.path.join(self.dir, serial + ".json")

    def put(self, payload):
        serial = payload["serial"]
        p = self.path(serial)
        tmp = p + ".tmp"
        with self._lock:
            with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            os.replace(tmp, p)
        return serial

    def get(self, serial):
        p = self.path(serial)
        if not p or not os.path.exists(p):
            return None
        try:
            with io.open(p, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    def count(self):
        try:
            return sum(1 for n in os.listdir(self.dir) if n.endswith(".json"))
        except OSError:
            return 0


INDEX_HTML = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>烨媛筛流 · 报告核验</title>
<style>
body{{margin:0;background:#0b1120;color:#e2e8f0;font:15px/1.7 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}}
.w{{max-width:680px;margin:0 auto;padding:64px 20px 80px}}
h1{{font-size:24px;margin:0 0 8px}}
h2{{font-size:16px;margin:44px 0 12px;color:#cbd5e1}}
p{{color:#94a3b8}}
form{{display:flex;gap:10px;margin:26px 0 10px}}
input{{flex:1;background:#111c30;border:1px solid #1e293b;border-radius:8px;padding:12px 14px;
  color:#e2e8f0;font:14px ui-monospace,Consolas,monospace}}
button{{background:#1d4ed8;color:#fff;border:0;border-radius:8px;padding:12px 20px;font-size:14px;cursor:pointer}}
small{{color:#475569}}
.plan{{display:flex;justify-content:space-between;gap:16px;padding:14px 0;border-top:1px solid #1e293b}}
.plan b{{color:#e2e8f0;font-weight:600}}
.plan span{{color:#94a3b8;font-size:13px}}
.price{{color:#60a5fa;white-space:nowrap;font-variant-numeric:tabular-nums}}
.contact{{display:flex;flex-wrap:wrap;gap:10px;margin-top:14px}}
.contact a{{display:inline-block;padding:9px 16px;border:1px solid #1e293b;border-radius:8px;
  color:#cbd5e1;text-decoration:none;font-size:13px}}
.contact a:hover{{border-color:#3b82f6;color:#fff}}
</style></head><body><div class="w">
<h1>烨媛筛流 · 报告核验</h1>
<p>输入报告上的流水号（形如 <code>YS-20261210-640724D1</code>），核对这份报告是否由本服务存档、内容是否被改动过。</p>
<form onsubmit="go(event)">
  <input id="id" placeholder="YS-20261210-640724D1" autocomplete="off">
  <button>查</button>
</form>
<p><small>已存档 {count} 份报告。本页只做核验，不接受上传检测——密钥始终留在检测方本机。</small></p>

<h2>用哪个</h2>
{plans}

<h2>联系</h2>
<p><small>检测工具本身免费、开源可查；下面这些是「我替你跑、替你存、给你背书」的服务。</small></p>
<div class="contact">{contact}</div>
<script>
function go(e){{e.preventDefault();
  var v=document.getElementById('id').value.trim().toUpperCase();
  if(!v) return;
  location.href='/r/'+encodeURIComponent(v);}}
</script></div></body></html>"""

NOT_FOUND_HTML = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>没有这份报告</title><style>
body{{margin:0;background:#0b1120;color:#e2e8f0;font:15px/1.7 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}}
.w{{max-width:560px;margin:0 auto;padding:90px 20px}}h1{{font-size:22px}}
p{{color:#94a3b8}}a{{color:#60a5fa}}
</style></head><body><div class="w"><h1>没有这份报告</h1>
<p>流水号 <code>{serial}</code> 不在存档里。可能是编号打错，或这份报告从未上传。</p>
<p><a href="/">返回核验页</a></p></div></body></html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "YeyuanFlow/2.1"
    protocol_version = "HTTP/1.1"

    # --- 基础工具 -------------------------------------------------------
    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code, obj, extra=None):
        self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8", extra)

    def _html(self, code, s):
        self._send(code, s, "text/html; charset=utf-8")

    def log_message(self, fmt, *args):
        if not self.server.quiet:
            BaseHTTPRequestHandler.log_message(self, fmt, *args)

    def _client(self):
        return self.client_address[0] if self.client_address else "?"

    def _authed(self):
        token = self.server.token
        if not token:
            return False
        got = self.headers.get("Authorization") or ""
        if got.lower().startswith("bearer "):
            got = got[7:].strip()
        else:
            got = self.headers.get("X-Publish-Token") or ""
        return bool(got) and hmac.compare_digest(got, token)

    # --- 路由 -----------------------------------------------------------
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        store = self.server.store
        if path == "/healthz":
            return self._json(200, {"ok": True, "reports": store.count(), "time": _now()})
        if path == "/":
            shop = self.server.shop
            return self._html(200, INDEX_HTML.format(
                count=store.count(), plans=_render_plans(shop),
                contact=_render_contact(shop)))
        if path.startswith("/r/"):
            serial = path[3:].strip().upper()
            payload = store.get(serial)
            if not payload:
                return self._html(404, NOT_FOUND_HTML.format(serial=html.escape(serial)))
            try:
                page = R.render_html(payload.get("meta") or {}, to_results(payload),
                                     payload.get("summary") or {}, serial)
            except Exception as e:  # 存档损坏也不能 500 泄露路径
                return self._json(500, {"error": "render_failed", "detail": type(e).__name__})
            return self._html(200, page)
        if path.startswith("/api/verify/"):
            serial = path[len("/api/verify/"):].strip().upper()
            payload = store.get(serial)
            if not payload:
                return self._json(404, {"ok": False, "id": serial, "reason": "not_found"})
            try:
                recomputed = recompute_serial(payload)
            except Exception:
                recomputed = ""
            s = payload.get("summary") or {}
            return self._json(200, {
                "ok": recomputed == serial,
                "id": serial,
                "recomputed": recomputed,
                "intact": recomputed == serial,
                "base": (payload.get("meta") or {}).get("base", ""),
                "model": (payload.get("meta") or {}).get("model", ""),
                "overall": s.get("overall"),
                "verdict": s.get("verdict"),
                "critical": s.get("critical"),
                "high": s.get("high"),
                "checks": len(payload.get("results") or []),
                "published_at": payload.get("published_at"),
                "url": "/r/" + serial,
            })
        if path.startswith("/api/report/"):
            serial = path[len("/api/report/"):].strip().upper()
            if serial.endswith(".JSON"):
                serial = serial[:-5]
            payload = store.get(serial)
            if not payload:
                return self._json(404, {"ok": False, "reason": "not_found"})
            return self._json(200, payload)
        return self._json(404, {"error": "not_found"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path != "/api/publish":
            return self._json(404, {"error": "not_found"})
        if not self.server.token:
            return self._json(403, {"error": "publish_disabled",
                                    "detail": "服务端未配置令牌，处于只读模式"})
        if not self._authed():
            return self._json(401, {"error": "unauthorized"})
        if not self.server.throttle.allow(self._client()):
            return self._json(429, {"error": "rate_limited",
                                    "detail": "上报太频繁，稍后再试"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._json(400, {"error": "bad_length"})
        if length <= 0:
            return self._json(400, {"error": "empty_body"})
        if length > MAX_BODY:
            return self._json(413, {"error": "too_large", "limit": MAX_BODY})
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            return self._json(400, {"error": "bad_json"})
        if not isinstance(payload, dict):
            return self._json(400, {"error": "bad_payload"})
        try:
            serial = recompute_serial(payload)
        except Exception as e:
            return self._json(400, {"error": "bad_report", "detail": str(e)[:200]})
        claimed = str(payload.get("serial") or serial).upper()
        if claimed != serial:
            return self._json(409, {
                "error": "fingerprint_mismatch",
                "detail": "报告内容与申报的流水号不一致，可能被改动过",
                "claimed": claimed, "recomputed": serial})
        payload["serial"] = serial
        payload["published_at"] = _now()
        payload["publisher"] = _sha(self._client())[:12]
        self.server.store.put(payload)
        return self._json(200, {"ok": True, "id": serial, "url": "/r/" + serial,
                                "verify": "/api/verify/" + serial})

    # 其它方法一律拒
    def do_PUT(self):
        self._json(405, {"error": "method_not_allowed"})

    do_DELETE = do_PATCH = do_PUT


def make_server(host="127.0.0.1", port=8899, data="./data", token="", quiet=False):
    httpd = ThreadingHTTPServer((host, int(port)), Handler)
    httpd.store = Store(data)
    httpd.shop = load_shop()
    httpd.token = token or os.environ.get("YSF_PUBLISH_TOKEN", "")
    httpd.throttle = Throttle()
    httpd.quiet = quiet
    httpd.daemon_threads = True
    return httpd


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="烨媛筛流 报告托管与核验服务")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8899)
    ap.add_argument("--data", default="./data")
    ap.add_argument("--token", default="", help="上报令牌；留空则只读（可用 YSF_PUBLISH_TOKEN）")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    httpd = make_server(a.host, a.port, a.data, a.token, a.quiet)
    mode = "可上报" if httpd.token else "只读（未设令牌）"
    print("烨媛筛流 核验服务 http://%s:%d  数据 %s  %s" % (
        a.host, a.port, os.path.abspath(a.data), mode))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
