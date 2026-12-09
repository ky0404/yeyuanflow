# -*- coding: utf-8 -*-
"""核验服务测试：真实起一个 HTTP 服务，走完整上报/核验/防篡改链路。"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from yeyuanflow import serve
from yeyuanflow import report as R
from yeyuanflow.core import Result, score_report

TOKEN = "test-token-123"


def _payload(score_b1=1.0):
    res = [Result(id="A1", name="连通性", category="connect", status="pass", score=1.0),
           Result(id="B1", name="模型身份", category="inject",
                  status="pass" if score_b1 >= 1.0 else "fail", score=score_b1)]
    summary = score_report(res)
    meta = {"base": "http://mock/v1", "model": "gpt-6-sol", "mode": "quick"}
    return {"serial": R.report_serial(meta, res, summary), "meta": meta,
            "summary": summary,
            "results": [{"id": r.id, "name": r.name, "cat": r.category,
                         "status": r.status, "score": round(r.score, 3), "ms": 1.0,
                         "error": "", "data": {}, "findings": []} for r in res]}


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="ysf-test-")
        cls.httpd = serve.make_server("127.0.0.1", 0, cls.tmp, TOKEN, quiet=True)
        cls.port = cls.httpd.server_address[1]
        cls.base = "http://127.0.0.1:%d" % cls.port
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _post(self, payload, token=TOKEN):
        req = urllib.request.Request(
            self.base + "/api/publish",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer " + (token or "")})
        try:
            with urllib.request.urlopen(req, timeout=10) as f:
                return f.status, json.loads(f.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def _get(self, path):
        try:
            with urllib.request.urlopen(self.base + path, timeout=10) as f:
                return f.status, f.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8")

    def test_1_health(self):
        st, body = self._get("/healthz")
        self.assertEqual(st, 200)
        self.assertTrue(json.loads(body)["ok"])

    def test_2_publish_and_verify(self):
        p = _payload()
        st, body = self._post(p)
        self.assertEqual(st, 200, body)
        self.assertEqual(body["id"], p["serial"])
        st, v = self._get("/api/verify/" + p["serial"])
        self.assertEqual(st, 200)
        v = json.loads(v)
        self.assertTrue(v["ok"])
        self.assertTrue(v["intact"])
        self.assertEqual(v["recomputed"], p["serial"])

    def test_3_report_page_has_watermark(self):
        p = _payload()
        self._post(p)
        st, page = self._get("/r/" + p["serial"])
        self.assertEqual(st, 200)
        self.assertIn('class="wm"', page)
        self.assertIn(p["serial"], page)

    def test_4_tampered_report_rejected(self):
        p = _payload(1.0)
        # 改了结论但沿用旧编号 —— 服务端重算后必须拒收
        p["results"][1]["status"] = "fail"
        p["results"][1]["score"] = 0.0
        st, body = self._post(p)
        self.assertEqual(st, 409)
        self.assertEqual(body["error"], "fingerprint_mismatch")

    def test_5_missing_token(self):
        st, body = self._post(_payload(), token="")
        self.assertEqual(st, 401)

    def test_6_wrong_token(self):
        st, body = self._post(_payload(), token="nope")
        self.assertEqual(st, 401)

    def test_7_unknown_serial(self):
        st, body = self._get("/api/verify/YS-20260101-DEADBEEF")
        self.assertEqual(st, 404)
        self.assertFalse(json.loads(body)["ok"])

    def test_8_path_traversal_blocked(self):
        st, body = self._get("/api/verify/..%2F..%2Fetc%2Fpasswd")
        self.assertEqual(st, 404)

    def test_9_json_endpoint_roundtrip(self):
        p = _payload()
        self._post(p)
        st, body = self._get("/api/report/" + p["serial"] + ".json")
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(body)["serial"], p["serial"])

    def test_10_readonly_mode_rejects_publish(self):
        tmp = tempfile.mkdtemp(prefix="ysf-ro-")
        httpd = serve.make_server("127.0.0.1", 0, tmp, "", quiet=True)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            req = urllib.request.Request(
                "http://127.0.0.1:%d/api/publish" % port,
                data=b"{}", method="POST",
                headers={"Content-Type": "application/json"})
            try:
                urllib.request.urlopen(req, timeout=10)
                self.fail("只读模式不应接受上报")
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 403)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
