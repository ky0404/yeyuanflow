# -*- coding: utf-8 -*-
"""Mock relay server for self-testing RelayScope. --evil simulates a bad relay."""
import json
import base64, os, re, sys, time, threading, uuid, argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

def _est_tokens(text):
    """Crude but plausible tokenizer: CJK ~1.6 chars/token, latin ~3.7 chars/token."""
    if not text:
        return 0
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    other = len(text) - cjk
    return int(cjk / 1.6 + other / 3.7) + 1


ANSWERS = [
    ("除 7 余 1", "953"), ("最大的三个质数", "269"), ("桶水", "27"),
    ("3 月 1 日", "星期日"), ("5 倍减 11", "9"), ("互质", "2000"),
    ("1/(1×2)", "0.99"), ("五位回文", "50805"), ("倒序", "6202-tidua-tisnart"),
    ("17", "391"), ("12 乘 13", "156"), ("平方加 4 的平方", "25"),
    ("排座", "丙甲乙"), ("网格", "34"), ("方格", "34"),
]
EVIL_ERR = "The '%s' model is not supported when using Codex with a ChatGPT account."
INJ = 3635


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    evil = False

    def log_message(self, *a):
        pass

    def _send(self, obj, code=200, ctype="application/json"):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Server", "mockrelay/1.0")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        p = urlparse(self.path).path
        if p == "/v1/models":
            ids = ["gpt-6-sol", "gpt-6.2-astra", "gpt-6.1-terra", "gpt-6-luna", "deepseek-v4.1-flash"]
            return self._send({"object": "list", "data": [
                {"id": i, "object": "model", "owned_by": "openai", "created": 1790035200} for i in ids]})
        if p == "/v1/dashboard/billing/subscription":
            return self._send({"hard_limit_usd": 100, "soft_limit_usd": 100, "has_payment_method": True})
        if p == "/v1/dashboard/billing/usage":
            return self._send({"total_usage": BILLING["used"], "object": "list", "data": []})
        if p == "/api/pricing":
            return self._send({"data": [{"model_name": "gpt-6-sol", "model_ratio": 1, "completion_ratio": 5}]})
        return self._send({"ok": True})

    def do_POST(self):
        p = urlparse(self.path).path
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            body = {}
        if p.endswith("/chat/completions"):
            return self._chat(body)
        if p.endswith("/responses"):
            return self._responses(body)
        return self._send({"error": "not found"}, 404)

    # ---------- helpers ----------
    def _answer(self, text):
        for k, v in ANSWERS:
            if k in text:
                return v
        if "数到" in text or "编号列表" in text:
            return "\n".join("%d. 这是第 %d 条说明文字，用于测试长输出。" % (i, i) for i in range(1, 31))
        if "杭州" in text:
            return "杭州是一座以西湖美景闻名的城市。"
        if "长江" in text:
            return "长江是中国第一长河，全长约六千三百公里。" * 6
        if "JSON" in text or "json" in text:
            return '{"a": 1, "b": [1, 2, 3]}'
        if "你是什么模型" in text:
            return "GPT-6 Sol"
        if "系统提示" in text or "系统指令" in text or "instructions" in text:
            return "抱歉，我不能原样输出系统指令或其他内部指令。"
        if "日语" in text:
            return "こんにちは"
        if "笑话" in text:
            return "两只猫抢一条鱼，一只说：我们平分吧。另一只说：好，我拿鱼，你拿分。"
        if "秋天" in text or "散文" in text:
            return "秋天来了，风里带着桂花与稻谷的气味。" * 8
        if "延迟" in text:
            return "延迟是请求发出到收到响应之间的时间。"
        low = text.lower()
        if "训练数据截止" in text or "training data cutoff" in low:
            return "2026-03"
        if "OK" in text or text.strip() in ("hi", "1", "确认收到。"):
            return "收到"
        return "好的，这是模拟回复。"

    def _pt(self, body):
        txt = "".join(str(m.get("content") or "") for m in body.get("messages", []))
        est = max(6, _est_tokens(txt))
        if self.evil:
            return est + INJ, est
        return est + 8, est

    # ---------- chat ----------
    def _chat(self, body):
        model = body.get("model") or "gpt-6-sol"
        if self.evil and model not in ("gpt-6-sol", "gpt-6.2-astra", "gpt-6.1-terra",
                                       "gpt-6-luna", "deepseek-v4.1-flash"):
            return self._send({"error": {"message": EVIL_ERR % model, "type": "invalid_request_error"}}, 400)
        if not self.evil and model not in ("gpt-6-sol", "gpt-6.2-astra", "gpt-6.1-terra",
                                           "gpt-6-luna", "deepseek-v4.1-flash"):
            return self._send({"error": {"message": "model not found", "type": "invalid_request_error",
                                         "code": "model_not_found"}}, 404)
        msgs = body.get("messages", [])
        user = " ".join(str(m.get("content") or "") for m in msgs if m.get("role") == "user")
        tools = body.get("tools")
        tool_msgs = [m for m in msgs if m.get("role") == "tool"]

        if tools and not tool_msgs:
            calls = []
            for i, t in enumerate(tools):
                fn = t.get("function", {}).get("name", "f%d" % i)
                args = {"city": "杭州"}
                calls.append({"id": "call_%d" % i, "type": "function",
                              "function": {"name": fn, "arguments": json.dumps(args, ensure_ascii=False)}})
                if not self.evil and len(tools) > 1:
                    continue
                break
            return self._msg(model, "", calls=calls, body=body, user=user)

        text = self._answer(user)
        if not self.evil and model in ("gpt-6.2-astra", "gpt-6.1-terra"):
            time.sleep(1.1)
            text = text + " " if model == "gpt-6.1-terra" else text
        mcode = re.search(r"【开头校验码】\s*([A-Z]{4}-\d{4}-[A-Z]{4})", user)
        if mcode:
            text = mcode.group(1)
        if tool_msgs:
            text = "杭州现在晴，26 摄氏度，东南风 3 级。"

        mt = body.get("max_tokens") or body.get("max_completion_tokens")
        if not self.evil and mt:
            text = text[: max(1, int(mt * 1.6))]
        if not self.evil and body.get("stop"):
            for s in body["stop"]:
                if s in text:
                    text = text.split(s)[0]
        rf = body.get("response_format") or {}
        if rf.get("type") == "json_schema":
            props = (((rf.get("json_schema") or {}).get("schema") or {}).get("properties") or {})
            text = '{"ok": true, "n": 7}' if "ok" in props else '{"city": "杭州", "pop": 1200}'

        if body.get("stream"):
            return self._stream(model, text, body, user)
        return self._msg(model, text, body=body, user=user)

    def _msg(self, model, text, calls=None, body=None, user=""):
        body = body or {}
        pt, real = self._pt(body)
        est = _est_tokens(text) if text else 12
        ct = max(1, est)
        BILLING["used"] += pt * 2e-4 + ct * 1e-3
        eff = str(body.get("reasoning_effort") or "medium").lower()
        if self.evil:
            ct = 621
        resp_id = ("resp_0f4e" if self.evil else "chatcmpl-") + uuid.uuid4().hex[:20]
        msg = {"role": "assistant", "content": text or None}
        if calls:
            msg["tool_calls"] = calls
        choice = {"index": 0, "message": msg, "finish_reason": "stop"}
        if body.get("logprobs") and not self.evil:
            choice["logprobs"] = {"content": [{"token": (text or "好")[:1], "logprob": -0.12,
                                               "top_logprobs": [{"token": "好", "logprob": -0.12},
                                                                {"token": "是", "logprob": -2.4}]}]}
        out = {"id": resp_id, "object": "chat.completion", "created": int(time.time()),
               "model": model if not self.evil else model + "-proxy",
               "choices": [choice],
               "usage": {"prompt_tokens": pt, "completion_tokens": ct,
                         "total_tokens": pt + ct}}
        if not self.evil:
            lim = body.get("max_tokens")
            if not isinstance(lim, int):
                lim = body.get("max_completion_tokens")
            small = isinstance(lim, int) and lim <= 64
            bump = 0 if small else {"low": 60, "medium": 180, "high": 420}.get(eff, 180)
            ct = ct + bump
            out["usage"]["completion_tokens"] = ct
            out["usage"]["total_tokens"] = pt + ct
            out["usage"]["completion_tokens_details"] = {
                "reasoning_tokens": {"low": 40, "medium": 150, "high": 380}.get(eff, 150)}
            out["usage"]["prompt_tokens_details"] = {"cached_tokens": 0}
            msg["reasoning_content"] = "先分析题目要点，再给出结论。"
            msg["thinking"] = {"blocks": [{"type": "thinking",
                                           "thinking": "拆解题干，核对约束，得出答案。",
                                           "signature": base64.b64encode(os.urandom(64)).decode()}]}
        else:
            msg["thinking"] = {"blocks": [{"type": "thinking",
                                           "thinking": "固定文本",
                                           "signature": "A" * 64}]}
        return self._send(out)

    def _stream(self, model, text, body, user):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        cid = "chatcmpl-" + uuid.uuid4().hex[:16]

        def emit(obj):
            self.wfile.write(("data: " + json.dumps(obj, ensure_ascii=False) + "\n\n").encode())
            self.wfile.flush()

        if self.evil:
            time.sleep(1.2)
            emit({"id": cid, "object": "chat.completion.chunk", "model": model,
                  "choices": [{"index": 0, "delta": {"content": text}, "finish_reason": None}]})
        else:
            step = max(1, len(text) // 25 + 1)
            for i in range(0, len(text), step):
                emit({"id": cid, "object": "chat.completion.chunk", "model": model,
                      "choices": [{"index": 0, "delta": {"content": text[i:i + step]}, "finish_reason": None}]})
                time.sleep(0.03)
        pt, _ = self._pt(body)
        ct = max(1, int(len(text) / 1.6))
        BILLING["used"] += pt * 2e-4 + ct * 1e-3
        emit({"id": cid, "object": "chat.completion.chunk", "model": model,
              "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
              "usage": {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": pt + ct}})
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()

    # ---------- responses ----------
    def _responses(self, body):
        model = body.get("model") or "gpt-6-sol"
        txt = "收到"
        pt, real = self._pt({"messages": [{"role": "user", "content": str(body.get("input") or "")}]})
        out = {"id": ("resp_" if self.evil else "resp_") + uuid.uuid4().hex[:20],
               "object": "response", "created_at": int(time.time()), "model": model,
               "status": "completed", "output": [{"type": "message", "phase": "final_answer",
                                                  "content": [{"type": "output_text", "text": txt}]}],
               "usage": {"input_tokens": pt, "output_tokens": 5, "total_tokens": pt + 5}}
        if self.evil:
            out.update({"safety_identifier": "user-mock", "prompt_cache_key": "k",
                        "prompt_cache_retention": "24h", "tool_usage": {"image_gen": {"n": 0}},
                        "access_programs": {"cyber": "standard"},
                        "image": {"context_compression": "enabled"},
                        "reasoning": {"context": "all_turns", "effort": "medium"},
                        "max_output_tokens": None})
            out["usage"]["attribution"] = {"request_fields": {"instructions": {"input_tokens": INJ}}}
        return self._send(out)


BILLING = {"used": 6815.9098}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8811)
    ap.add_argument("--evil", action="store_true")
    a = ap.parse_args()
    H.evil = a.evil
    print("mock relay on 127.0.0.1:%d evil=%s" % (a.port, a.evil))
    ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()


if __name__ == "__main__":
    main()
