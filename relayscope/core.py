# -*- coding: utf-8 -*-
"""RelayScope core: HTTP client, data model, scoring."""
import json, ssl, time, socket, http.client, threading, statistics, re
from dataclasses import dataclass, field, asdict

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

CATEGORIES = [
    ("connect", "连通与协议", 0.10),
    ("identity", "身份与真伪", 0.30),
    ("inject", "掺水与注入", 0.18),
    ("iq", "智力与降级", 0.16),
    ("params", "参数与能力", 0.10),
    ("stability", "稳定性与性能", 0.10),
    ("billing", "计费与价格", 0.04),
    ("privacy", "隐私与安全", 0.02),
]

SEV = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}


@dataclass
class Finding:
    ok: bool = True
    severity: str = "info"      # critical/high/medium/low/info
    title: str = ""
    detail: str = ""
    evidence: str = ""


@dataclass
class Result:
    id: str
    name: str
    category: str
    status: str = "skip"        # pass / warn / fail / skip / error
    score: float = 0.0          # 0..1
    weight: float = 1.0
    ms: float = 0.0
    findings: list = field(default_factory=list)
    data: dict = field(default_factory=dict)
    error: str = ""

    def add(self, ok, title, detail="", evidence="", severity=None):
        s = severity or ("info" if ok else "medium")
        self.findings.append(Finding(ok=ok, severity=s, title=title,
                                     detail=detail, evidence=evidence))
        return self


@dataclass
class Resp:
    status: int = 0
    headers: dict = field(default_factory=dict)
    body: bytes = b""
    json: dict = None
    text: str = ""
    elapsed: float = 0.0
    error: str = ""

    @property
    def ok(self):
        return 200 <= self.status < 300


class Client:
    """Minimal HTTPS client with timing, retries and SSE support."""

    def __init__(self, base_url, api_key, timeout=120.0, insecure=True,
                 extra_headers=None, ua=UA):
        self.base = (base_url or "").rstrip("/")
        if self.base.endswith("/v1"):
            self.base = self.base[:-3]
        self.key = (api_key or "").strip()
        self.timeout = timeout
        self.extra = dict(extra_headers or {})
        self.ua = ua
        self.ctx = ssl.create_default_context()
        if insecure:
            self.ctx.check_hostname = False
            self.ctx.verify_mode = ssl.CERT_NONE
        p = self.base
        if "://" in p:
            p = p.split("://", 1)[1]
        self.host = p.split("/", 1)[0]
        self.prefix = ("/" + p.split("/", 1)[1]) if "/" in p else ""
        self.port = 80 if self.base.startswith("http://") else 443
        self.history = []        # [{"path","status","headers","json","ms"}] for passive checks
        if ":" in self.host:
            h, pt = self.host.rsplit(":", 1)
            if pt.isdigit():
                self.host, self.port = h, int(pt)

    # ---------- low level ----------
    def _conn(self, timeout=None):
        use_ssl = not self.base.startswith("http://")
        t = timeout or self.timeout
        if use_ssl:
            return http.client.HTTPSConnection(self.host, self.port, timeout=t, context=self.ctx)
        return http.client.HTTPConnection(self.host, self.port, timeout=t)

    def headers(self, stream=False, auth=True):
        h = {"User-Agent": self.ua, "Accept": "text/event-stream" if stream else "application/json"}
        if auth and self.key:
            h["Authorization"] = "Bearer " + self.key
        h.update(self.extra)
        return h

    def request(self, method, path, body=None, timeout=None, auth=True, raw=False):
        if not path.startswith("/"):
            path = "/" + path
        url = self.prefix + path
        r = Resp()
        t0 = time.time()
        conn = None
        try:
            conn = self._conn(timeout)
            data = None
            h = self.headers(stream=False, auth=auth)
            if body is not None:
                data = json.dumps(body).encode("utf-8")
                h["Content-Type"] = "application/json"
            conn.request(method, url, body=data, headers=h)
            resp = conn.getresponse()
            r.status = resp.status
            r.headers = {k.lower(): v for k, v in resp.getheaders()}
            r.body = resp.read()
            r.elapsed = time.time() - t0
            r.text = r.body.decode("utf-8", "replace")
            if not raw:
                try:
                    r.json = json.loads(r.text)
                except Exception:
                    r.json = None
        except socket.timeout:
            r.error = "timeout"
            r.elapsed = time.time() - t0
        except Exception as e:
            r.error = "%s: %s" % (type(e).__name__, e)
            r.elapsed = time.time() - t0
        finally:
            if conn:
                try:
                    conn.close()
                except Exception:
                    pass
        self._record(method + " " + path, r.status, r.headers, r.json, r.elapsed)
        return r

    def _record(self, path, status, headers, js, secs):
        try:
            self.history.append({"path": path, "status": status, "headers": headers or {},
                                 "json": js, "ms": round((secs or 0) * 1000, 1)})
        except Exception:
            pass

    def post(self, path, body, **kw):
        return self.request("POST", path, body, **kw)

    def get(self, path, **kw):
        return self.request("GET", path, None, **kw)

    def chat(self, model, messages, timeout=None, **extra):
        body = {"model": model, "messages": messages}
        body.update(extra)
        return self.post("/v1/chat/completions", body, timeout=timeout)

    def stream(self, path, body, timeout=None, max_seconds=180):
        """Return (status, chunks[(t_offset, dict_or_str)], headers, total_s)."""
        if not path.startswith("/"):
            path = "/" + path
        url = self.prefix + path
        t0 = time.time()
        out = []
        st = 0
        hd = {}
        conn = None
        try:
            conn = self._conn(timeout or max_seconds)
            h = self.headers(stream=True)
            h["Content-Type"] = "application/json"
            conn.request("POST", url, body=json.dumps(body).encode("utf-8"), headers=h)
            resp = conn.getresponse()
            st = resp.status
            hd = {k.lower(): v for k, v in resp.getheaders()}
            idle = 45.0
            try:
                conn.sock.settimeout(idle)
            except Exception:
                pass
            while True:
                left = max_seconds - (time.time() - t0)
                if left <= 0:
                    hd["_truncated"] = "max_seconds"
                    break
                try:
                    conn.sock.settimeout(min(idle, max(1.0, left)))
                except Exception:
                    pass
                try:
                    line = resp.readline()
                except socket.timeout:
                    hd["_truncated"] = "idle_timeout"
                    break
                if not line:
                    break
                s = line.decode("utf-8", "replace").strip()
                if not s or s.startswith(":"):
                    continue
                if s.startswith("data:"):
                    payload = s[5:].strip()
                    t = time.time() - t0
                    if payload == "[DONE]":
                        out.append((t, "[DONE]"))
                        break
                    try:
                        out.append((t, json.loads(payload)))
                    except Exception:
                        out.append((t, payload))
                else:
                    out.append((time.time() - t0, s))
        except socket.timeout:
            pass
        except Exception as e:
            hd["_error"] = "%s: %s" % (type(e).__name__, e)
        finally:
            if conn:
                try:
                    conn.close()
                except Exception:
                    pass
        total = time.time() - t0
        self._record("STREAM " + path, st, hd, None, total)
        return st, out, hd, total


# ---------- helpers ----------
def msg_text(r):
    try:
        return r.json["choices"][0]["message"].get("content") or ""
    except Exception:
        return ""


def usage(r):
    try:
        return r.json.get("usage") or {}
    except Exception:
        return {}


def brief(r, n=200):
    if r.error:
        return "ERR %s" % r.error
    if r.json is not None:
        return json.dumps(r.json, ensure_ascii=False)[:n]
    return (r.text or "")[:n]


def num(*vals):
    for v in vals:
        if isinstance(v, (int, float)):
            return v
    return None


def safe_model_id(models):
    """Pick a sensible default model id from a /v1/models payload."""
    ids = []
    try:
        for m in models:
            mid = m.get("id") if isinstance(m, dict) else str(m)
            if mid:
                ids.append(mid)
    except Exception:
        pass
    return ids


# ---------- scoring ----------
def score_report(results):
    by_cat = {}
    for cat, name, w in CATEGORIES:
        rs = [r for r in results if r.category == cat and r.status not in ("skip",)]
        if not rs:
            by_cat[cat] = None
            continue
        tw = sum(r.weight for r in rs) or 1.0
        s = sum((r.score if r.status != "error" else 0.0) * r.weight for r in rs) / tw
        by_cat[cat] = round(s * 100, 1)

    total = 0.0
    wsum = 0.0
    for cat, name, w in CATEGORIES:
        v = by_cat.get(cat)
        if v is None:
            continue
        total += v * w
        wsum += w
    overall = round(total / wsum, 1) if wsum else 0.0

    crit = [f for r in results for f in r.findings if f.severity == "critical" and not f.ok]
    high = [f for r in results for f in r.findings if f.severity == "high" and not f.ok]
    med = [f for r in results for f in r.findings if f.severity == "medium" and not f.ok]

    if crit:
        verdict, level = "不可信", "critical"
    elif len(high) >= 3 or overall < 55:
        verdict, level = "高风险", "high"
    elif high or overall < 72:
        verdict, level = "有疑点", "medium"
    elif overall < 88:
        verdict, level = "基本可信", "low"
    else:
        verdict, level = "可信", "ok"

    return {
        "overall": overall,
        "by_category": by_cat,
        "verdict": verdict,
        "level": level,
        "critical": len(crit),
        "high": len(high),
        "medium": len(med),
    }
