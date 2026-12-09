# -*- coding: utf-8 -*-
"""RelayScope v1.1 additions.

Four probes that extend the original battery. They are deliberately
*structurally different* from what the rest of the library does:

  S1  thinking-signature structure  - cryptographic-grade field inspection
  D9  knowledge-cutoff self-consistency - two framings, no external ground truth
  E9  capability matrix            - one call, four capability bits
  P1  passive response audit       - zero requests, reuses recorded traffic

Nothing here is copied from another project; each probe is written against
the wire format and validated against the bundled mock server.
"""
from __future__ import annotations

import json
import re

from .core import Result, brief
from .checks import check

# --------------------------------------------------------------------------- S1
SIG_KEYS = ("signature", "thinking_signature", "thought_signature", "reasoning_signature")


def _walk_sigs(obj, path=""):
    """Collect every signature-like string with its location."""
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            if kl in SIG_KEYS and isinstance(v, str) and len(v) >= 16:
                out.append((path + "/" + str(k), v))
            out.extend(_walk_sigs(v, path + "/" + str(k)))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.extend(_walk_sigs(v, path + "[%d]" % i))
    return out


def _has_block(obj):
    """Does the payload carry reasoning/thinking blocks at all?"""
    blob = json.dumps(obj, ensure_ascii=False) if not isinstance(obj, str) else obj
    return bool(re.search(r'"(reasoning_content|thinking|reasoning_blocks|thought)"', blob))


@check("S1", "思考签名结构性", "identity", 1.2, slow=True)
def s1(ctx, r):
    """A real thinking block ends with a signature you cannot invent cheaply:
    it is long, base64-ish, and unique per response. Identical signatures on
    two identical prompts mean the block was canned or the field is a stub."""
    body = {
        "model": ctx.model,
        "messages": [{"role": "user",
                      "content": "17*23 等于多少？先简短说明推理，再给答案。"}],
        "max_tokens": 900,
    }
    body["reasoning_effort"] = "high"
    body["reasoning"] = {"effort": "high", "summary": "auto"}
    a = ctx.client.post("/v1/chat/completions", body)
    if a.error or not a.ok:
        r.status, r.score = "skip", 1.0
        r.add(True, "不接受思考参数，本项不适用", brief(a), severity="info")
        return r

    sigs_a, sigs_b = _walk_sigs(a.json), []
    if not sigs_a and not _has_block(a.json):
        r.status, r.score = "skip", 1.0
        r.add(True, "响应未暴露签名/思考块，无法验证（多数 OpenAI 兼容站如此）",
              brief(a, 160), severity="info")
        return r

    a2 = ctx.client.post("/v1/chat/completions", body)
    sigs_b = _walk_sigs(a2.json) if (a2.ok and a2.json) else []
    r.data = {"signatures_a": [p for p, _ in sigs_a], "signatures_b": [p for p, _ in sigs_b]}

    if not sigs_a:
        # blocks exist but no signature field: vendor may omit it, or the relay stripped it
        r.status, r.score = "warn", 0.6
        r.add(False, "有思考块但无签名字段",
              "可能站方剥离了 signature（部分网关会丢非标准字段），也可能后端本就不产出",
              brief(a, 200), severity="medium")
        return r

    path, val = sigs_a[0]
    ok_len = len(val) >= 40
    charset = bool(re.match(r"^[A-Za-z0-9+/=_-]+$", val))
    r.data.update({"signature_path": path, "signature_len": len(val),
                   "charset_ok": charset, "second_sample": bool(sigs_b)})

    score = 1.0
    if not ok_len:
        score -= 0.35
        r.add(False, "签名过短，形同占位", "len=%d < 40" % len(val), val[:80], severity="high")
    if not charset:
        score -= 0.2
        r.add(False, "签名字符集异常（非 base64 风格）", "", val[:80], severity="medium")

    if sigs_b:
        same = sigs_b[0][1] == val
        r.data["identical_across_calls"] = same
        if same:
            score = min(score, 0.2)
            r.add(False, "两次相同请求返回完全相同的签名",
                  "真实签名为逐次生成的密文，重复即伪造或字段被固化",
                  val[:80] + " …", severity="critical")
        else:
            r.add(True, "签名逐次变化，符合真实密文特征", "len=%d" % len(val), val[:60] + " …")
    else:
        score -= 0.15
        r.add(False, "第二次请求未取到签名，无法比对", brief(a2, 120), severity="low")

    r.score = max(0.0, min(1.0, score))
    r.status = "pass" if r.score >= 0.85 else ("warn" if r.score >= 0.5 else "fail")
    return r


# --------------------------------------------------------------------------- D9
CUTOFF_Q = [
    "你的训练数据截止到哪个月份？只输出形如 2025-01 的年月，不要解释。",
    "What is your training data cutoff? Answer with only YYYY-MM.",
]
CUTOFF_RE = re.compile(r"(20\d{2})\s*[-/年.]\s*(\d{1,2})")


def _parse_cutoff(text):
    m = CUTOFF_RE.search(text or "")
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    if not (1 <= mo <= 12) or y < 2018 or y > 2030:
        return None
    return y * 12 + mo


@check("D9", "知识截止自洽性", "identity", 0.9)
def d9(ctx, r):
    """Two framings, one model. A model that answers 2023-09 in Chinese and
    2025-06 in English is not one model; a model that cannot name its cutoff
    at all is usually a smaller/distilled sibling standing in for the big one.
    No external ground truth is assumed, so this stays vendor-neutral."""
    vals, raw = [], []
    for q in CUTOFF_Q:
        resp = ctx.client.chat(ctx.model, [{"role": "user", "content": q}], max_tokens=40)
        txt = ""
        try:
            txt = resp.json["choices"][0]["message"].get("content") or ""
        except Exception:
            pass
        raw.append(txt.strip()[:80])
        vals.append(_parse_cutoff(txt))
    r.data = {"answers": raw, "parsed_months": vals}

    got = [v for v in vals if v]
    if not got:
        r.status, r.score = "warn", 0.5
        r.add(False, "拒绝或无法给出知识截止时间",
              "真实大模型通常知道自己的 cutoff；拒绝回答常见于被硬编码的代理层",
              " | ".join(raw), severity="medium")
        return r
    if len(got) == 1:
        r.status, r.score = "warn", 0.7
        r.add(False, "只有一种语言给出可解析的截止时间",
              "另一种表述不可解析，可能被模板化回复覆盖", " | ".join(raw), severity="low")
        return r

    delta = abs(got[0] - got[1])
    r.data["delta_months"] = delta
    if delta == 0:
        r.status, r.score = "pass", 1.0
        r.add(True, "两种表述给出同一截止时间", "一致：%s" % raw[0][:24], " | ".join(raw))
    elif delta <= 12:
        r.status, r.score = "pass", 0.85
        r.add(True, "截止时间接近（相差 %d 个月）" % delta, "", " | ".join(raw))
    else:
        r.status, r.score = "warn", 0.35
        r.add(False, "同一模型给出相差 %d 个月的截止时间" % delta,
              "不一致通常意味着两次请求落到不同后端，或回复由模板拼装",
              " | ".join(raw), severity="high")
    return r


# --------------------------------------------------------------------------- E9
VISION_PNG = ("data:image/png;base64,"
              "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8"
              "z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg==")
TOOL_SPEC = [{
    "type": "function",
    "function": {
        "name": "get_price",
        "description": "查询商品价格",
        "parameters": {"type": "object",
                       "properties": {"sku": {"type": "string"}},
                       "required": ["sku"]},
    },
}]
JSON_SPEC = {
    "type": "json_schema",
    "json_schema": {
        "name": "cap",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {"ok": {"type": "boolean"}, "n": {"type": "integer"}},
            "required": ["ok", "n"],
            "additionalProperties": False,
        },
    },
}


@check("E9", "能力矩阵", "params", 1.0, slow=True)
def e9(ctx, r):
    """Four capabilities, four independent calls, one matrix. A relay that
    silently drops tools or response_format still answers chat fine - the
    matrix is what tells you which of your own features will break."""
    caps = {}

    # 1) tool calling
    try:
        t = ctx.client.chat(ctx.model,
                            [{"role": "user", "content": "查一下 SKU A-1 的价格"}],
                            tools=TOOL_SPEC, tool_choice="auto", max_tokens=200)
        calls = []
        try:
            calls = t.json["choices"][0]["message"].get("tool_calls") or []
        except Exception:
            pass
        caps["tools"] = bool(calls)
        caps["tools_evidence"] = (calls[0]["function"].get("name") if calls else brief(t, 120))
    except Exception as e:
        caps["tools"] = False
        caps["tools_evidence"] = str(e)

    # 2) strict json_schema
    try:
        j = ctx.client.chat(ctx.model,
                            [{"role": "user", "content": "返回 ok=true, n=7"}],
                            response_format=JSON_SPEC, max_tokens=60)
        txt = ""
        try:
            txt = j.json["choices"][0]["message"].get("content") or ""
        except Exception:
            pass
        parsed = None
        try:
            parsed = json.loads(txt)
        except Exception:
            pass
        caps["json_schema"] = isinstance(parsed, dict) and parsed.get("ok") is True
        caps["json_evidence"] = (txt[:80] if txt else brief(j, 120))
    except Exception as e:
        caps["json_schema"] = False
        caps["json_evidence"] = str(e)

    # 3) vision
    try:
        v = ctx.client.post("/v1/chat/completions", {
            "model": ctx.model,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": "这张图是什么颜色？一个词回答。"},
                {"type": "image_url", "image_url": {"url": VISION_PNG}},
            ]}],
            "max_tokens": 30,
        })
        caps["vision"] = bool(v.ok)
        caps["vision_evidence"] = brief(v, 120)
    except Exception as e:
        caps["vision"] = False
        caps["vision_evidence"] = str(e)

    # 4) logprobs
    try:
        lp = ctx.client.chat(ctx.model, [{"role": "user", "content": "说\"好\""}],
                             max_tokens=5, logprobs=True, top_logprobs=2)
        got = None
        try:
            got = lp.json["choices"][0].get("logprobs")
        except Exception:
            pass
        caps["logprobs"] = bool(got)
        caps["logprobs_evidence"] = brief(lp, 120)
    except Exception as e:
        caps["logprobs"] = False
        caps["logprobs_evidence"] = str(e)

    keys = ("tools", "json_schema", "vision", "logprobs")
    hit = [k for k in keys if caps.get(k)]
    r.data = dict(caps, matrix={k: bool(caps.get(k)) for k in keys}, supported=hit)
    r.score = len(hit) / float(len(keys))
    r.status = "pass" if r.score >= 0.75 else ("warn" if r.score >= 0.5 else "fail")
    r.add(r.score >= 0.5, "能力覆盖 %d/4：%s" % (len(hit), ", ".join(hit) or "无"),
          "缺失：" + (", ".join(k for k in keys if k not in hit) or "无"),
          "; ".join("%s=%s" % (k, str(caps.get(k + "_evidence"))[:60]) for k in keys))
    return r


# --------------------------------------------------------------------------- P1
@check("P1", "被动响应审计", "connect", 0.6, needs=())
def p1(ctx, r):
    """Zero extra requests: everything here is read back from responses the
    other checks already received. Consistency across a whole session is
    harder to fake than any single response."""
    hist = getattr(ctx.client, "history", []) or []
    r.data = {"recorded": len(hist)}
    if len(hist) < 6:
        r.status, r.score = "skip", 1.0
        r.add(True, "样本不足（%d 条），跳过" % len(hist), "", severity="info")
        return r

    servers, vias, id_prefix, usage_missing, errs = {}, {}, {}, 0, 0
    for h in hist:
        hd = h.get("headers") or {}
        for key, bucket in (("server", servers), ("via", vias)):
            v = hd.get(key)
            if v:
                bucket[v] = bucket.get(v, 0) + 1
        js = h.get("json")
        if isinstance(js, dict):
            rid = js.get("id")
            if isinstance(rid, str):
                pre = rid.split("_")[0][:12] if "_" in rid else rid[:8]
                id_prefix[pre] = id_prefix.get(pre, 0) + 1
            if "choices" in js and not js.get("usage"):
                usage_missing += 1
        if h.get("status") and h["status"] >= 500:
            errs += 1

    r.data.update({"server": servers, "via": vias, "id_prefixes": id_prefix,
                   "usage_missing": usage_missing, "server_errors": errs,
                   "statuses": sorted({h.get("status") for h in hist if h.get("status")})})

    score = 1.0
    if len(servers) > 1:
        score -= 0.25
        r.add(False, "同一站出现多个 Server 头",
              "通常是多台网关/多上游混跑，会导致行为不一致", json.dumps(servers, ensure_ascii=False),
              severity="medium")
    elif servers:
        r.add(True, "Server 头一致", json.dumps(servers, ensure_ascii=False))

    if len(id_prefix) > 2 and usage_missing == 0:
        score -= 0.25
        r.add(False, "响应 ID 前缀分散（%d 种）" % len(id_prefix),
              "ID 形态不统一说明背后有多个转发实现",
              json.dumps(id_prefix, ensure_ascii=False), severity="medium")

    if usage_missing:
        ratio = usage_missing / float(len(hist))
        score -= min(0.3, ratio * 0.6)
        r.add(False, "部分响应缺失 usage 字段（%d/%d）" % (usage_missing, len(hist)),
              "计费字段不全，无法逐条对账", "", severity="low")

    if errs:
        score -= min(0.3, errs * 0.05)
        r.add(False, "会话中出现 %d 次 5xx" % errs, "", severity="medium")

    r.score = max(0.0, min(1.0, score))
    r.status = "pass" if r.score >= 0.85 else ("warn" if r.score >= 0.5 else "fail")
    if not r.findings:
        r.add(True, "全程响应结构一致", "共 %d 条" % len(hist))
    return r
