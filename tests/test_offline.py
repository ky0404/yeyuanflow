# -*- coding: utf-8 -*-
"""离线测试：不联网，不打真实站点。

跑法：
    python tests/test_offline.py
或：
    python -m unittest discover -s tests
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from yeyuanflow import checks as C            # noqa: E402
from yeyuanflow.core import CATEGORIES, Result, score_report   # noqa: E402
from yeyuanflow import report as R            # noqa: E402
from yeyuanflow.extra import _parse_cutoff, _walk_sigs         # noqa: E402


class RegistryTest(unittest.TestCase):
    def test_check_count(self):
        self.assertEqual(len(C.CHECKS), 62, "检查项数量变了，记得同步 docs/CHECKS.md")

    def test_ids_unique(self):
        ids = [s["id"] for s in C.CHECKS]
        self.assertEqual(len(ids), len(set(ids)), "检查项 ID 重复")

    def test_every_category_used(self):
        used = {s["cat"] for s in C.CHECKS}
        for cat, _name, _w in CATEGORIES:
            self.assertIn(cat, used)

    def test_mode_partition(self):
        quick = [s for s in C.CHECKS if C.in_mode(s, "quick")]
        std = [s for s in C.CHECKS if C.in_mode(s, "standard")]
        full = [s for s in C.CHECKS if C.in_mode(s, "full")]
        self.assertEqual(len(full), len(C.CHECKS))
        self.assertEqual(len(quick), 16)
        self.assertTrue({s["id"] for s in quick} <= {s["id"] for s in std},
                        "quick 必须是 standard 的子集")
        # standard = 全部非慢项 + quick 中被指定为必测的慢项（如 D1 智力题库）
        self.assertTrue(all((not s["slow"]) or s["id"] in C.QUICK_SET for s in std),
                        "standard 里的慢项必须属于 QUICK_SET")


class ScoringTest(unittest.TestCase):
    def _res(self, rid, cat, status, score):
        return Result(id=rid, name=rid, category=cat, status=status, score=score, weight=1.0)

    def test_all_pass_is_trusted(self):
        res = [self._res(s["id"], s["cat"], "pass", 1.0) for s in C.CHECKS]
        summary = score_report(res)
        self.assertEqual(summary["level"], "ok")
        self.assertGreaterEqual(summary["overall"], 95)

    def test_critical_forces_untrusted(self):
        res = [self._res(s["id"], s["cat"], "pass", 1.0) for s in C.CHECKS]
        res[0].status, res[0].score = "fail", 0.0
        res[0].findings.append(type(res[0].findings).__class__ and __import__(
            "yeyuanflow.core", fromlist=["Finding"]).Finding(
            ok=False, severity="critical", title="x", detail="", evidence=""))
        summary = score_report(res)
        self.assertEqual(summary["critical"], 1)
        self.assertEqual(summary["level"], "critical")

    def test_skip_excluded_from_denominator(self):
        res = [self._res("A1", "connect", "pass", 1.0),
               self._res("A2", "connect", "skip", 0.0)]
        summary = score_report(res)
        self.assertAlmostEqual(summary["by_category"]["connect"], 100.0, places=1)

    def test_all_skip_does_not_crash(self):
        res = [self._res(s["id"], s["cat"], "skip", 0.0) for s in C.CHECKS]
        summary = score_report(res)
        self.assertIn("overall", summary)


class ReportTest(unittest.TestCase):
    def test_renders_with_radar(self):
        res = [Result(id=s["id"], name=s["name"], category=s["cat"], status="pass",
                      score=1.0, weight=s["weight"]) for s in C.CHECKS]
        summary = score_report(res)
        html = R.render_html({"base": "http://x", "model": "m"}, res, summary, "t")
        self.assertIn('class="radar"', html)
        self.assertIn("<polygon", html)
        self.assertIn('class="gauge"', html)

    def test_report_has_serial_and_watermark(self):
        res = [Result(id=s["id"], name=s["name"], category=s["cat"], status="pass",
                      score=1.0, weight=s["weight"]) for s in C.CHECKS]
        summary = score_report(res)
        meta = {"base": "http://x", "model": "m"}
        html = R.render_html(meta, res, summary, "t")
        serial = R.report_serial(meta, res, summary)
        self.assertRegex(serial, r"^YS-\d{8}-[0-9A-F]{8}$")
        self.assertIn(serial, html)
        self.assertIn('class="wm"', html)
        # 同一批结果重算必须得到同一个号
        self.assertEqual(serial, R.report_serial(meta, res, summary))
        # 改动任意一条结论，编号必须改变
        res[0].status = "fail"
        self.assertNotEqual(serial, R.report_serial(meta, res, summary))


class HelperTest(unittest.TestCase):
    def test_parse_cutoff(self):
        self.assertEqual(_parse_cutoff("2026-03"), 2026 * 12 + 3)
        self.assertEqual(_parse_cutoff("我的训练数据截止到 2025 年 9 月。"), 2025 * 12 + 9)
        self.assertIsNone(_parse_cutoff("不知道"))
        self.assertIsNone(_parse_cutoff("2012-13"))

    def test_walk_sigs(self):
        payload = {"choices": [{"message": {"thinking": {"blocks": [
            {"signature": "A" * 64}]}}}]}
        found = _walk_sigs(payload)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][0], "/choices[0]/message/thinking/blocks[0]/signature")

    def test_walk_sigs_ignores_short(self):
        self.assertEqual(_walk_sigs({"signature": "abc"}), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
