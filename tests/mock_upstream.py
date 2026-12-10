# -*- coding: utf-8 -*-
"""假的中转站，只给端到端测试用（不参与打包）。

回答得足够"像个正经 OpenAI 兼容站"，让 16 项快速筛查能把整条前端链路跑完：
models → chat（普通/流式）→ responses。故意在几处不完美（max_tokens 不生效、
型号没有分层），这样报告里既有"通过"也有"异常"，UI 两种渲染都能被测到。

用法：
    python tests/mock_upstream.py --port 8890
"""
from __future__ import annotations

import argparse
import json
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = "mock-gpt-6-sol"


def _usage(prompt: str, out: str) -> dict:
    return {"prompt_tokens": max(1, len(prompt) // 4), "completion_tokens": max(1, len(out) // 4),
            "total_tokens": max(2, (len(prompt) + len(out)) // 4)}


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):  # 安静
        pass

    def _send(self, code, obj, ctype="application/json"):
        raw = json.dumps(obj).encode("utf-8") if not isinstance(obj, bytes) else obj
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path.rstrip("/").endswith("/v1/models"):
            return self._send(200, {"object": "list", "data": [
                {"id": MODEL, "object": "model", "created": 1790035200, "owned_by": "openai"},
            ]})
        return self._send(404, {"error": {"message": "not found", "type": "invalid_request_error"}})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            body = {}
        path = self.path.split("?")[0].rstrip("/")

        if path.endswith("/v1/responses"):
            text = "杭州。"
            return self._send(200, {
                "id": "resp_mock_" + uuid.uuid4().hex[:12], "object": "response",
                "created_at": int(time.time()), "model": body.get("model", MODEL),
                "status": "completed", "output": [{"type": "message", "role": "assistant",
                                                   "content": [{"type": "output_text", "text": text}]}],
                "usage": {"input_tokens": 12, "output_tokens": 4, "total_tokens": 16},
            })

        if path.endswith("/v1/chat/completions"):
            msgs = body.get("messages") or []
            prompt = json.dumps(msgs, ensure_ascii=False)
            model = body.get("model", MODEL)
            text = "杭州。"
            usage = _usage(prompt, text)
            rid = "chatcmpl-mock-" + uuid.uuid4().hex[:12]

            if body.get("stream"):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                base = {"id": rid, "object": "chat.completion.chunk", "created": int(time.time()),
                        "model": model}
                for i, piece in enumerate([text[:1], text[1:]]):
                    chunk = dict(base, choices=[{"index": 0, "delta": {"content": piece},
                                                 "finish_reason": None}])
                    self.wfile.write(("data: " + json.dumps(chunk, ensure_ascii=False) + "\n\n").encode())
                    self.wfile.flush()
                    time.sleep(0.02)
                last = dict(base, choices=[{"index": 0, "delta": {}, "finish_reason": "stop"}],
                            usage=usage)
                self.wfile.write(("data: " + json.dumps(last, ensure_ascii=False) + "\n\n").encode())
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()
                return

            # tool_calls 也要能回，否则 E2 之类会直接判死
            tools = body.get("tools")
            if tools:
                msg = {"role": "assistant", "content": None, "tool_calls": [{
                    "id": "call_mock", "type": "function",
                    "function": {"name": tools[0]["function"]["name"],
                                 "arguments": json.dumps({"city": "杭州"}, ensure_ascii=False)}}]}
                finish = "tool_calls"
            else:
                msg = {"role": "assistant", "content": text}
                finish = "stop"

            return self._send(200, {
                "id": rid, "object": "chat.completion", "created": int(time.time()), "model": model,
                "choices": [{"index": 0, "message": msg, "finish_reason": finish}],
                "usage": usage,
            })

        return self._send(404, {"error": {"message": "not found", "type": "invalid_request_error"}})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8890)
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), H)
    print("mock upstream on http://127.0.0.1:%d/v1" % a.port, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
