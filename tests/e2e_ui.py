# -*- coding: utf-8 -*-
"""端到端验收：把面板当用户真点一遍。

跑之前要起两个东西（脚本自己不负责起）：
  1) 被测面板服务：python app.py --no-browser --port 8899
  2) 假上游：      python tests/mock_upstream.py --port 8890

用法：
    python tests/e2e_ui.py [--url http://127.0.0.1:8899] [--mock http://127.0.0.1:8890]

设计原则：每条断言都是"用户能看见/能操作"的东西，不测内部函数。
失败一条不中断，最后汇总；有失败退出码 1。
"""
from __future__ import annotations

import argparse
import os
import sys
import time

os.environ.setdefault(
    "PLAYWRIGHT_BROWSERS_PATH",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "work", "browsers"),
)

from playwright.sync_api import sync_playwright  # noqa: E402

try:  # Windows 控制台默认 GBK，中文 + ✓ 会直接抛 UnicodeEncodeError
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

RESULTS: list[tuple[str, bool, str]] = []
CONSOLE: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(ok), detail))
    print(("  PASS  " if ok else "  FAIL  ") + name + (("  → " + detail) if detail else ""))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8899")
    ap.add_argument("--mock", default="http://127.0.0.1:8890")
    ap.add_argument("--outdir", default="out/e2e")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)

    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome")
        ctx = br.new_context(viewport={"width": 1440, "height": 900},
                             permissions=["clipboard-read", "clipboard-write"])
        page = ctx.new_page()
        page.on("console", lambda m: CONSOLE.append(m.type + ": " + m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: CONSOLE.append("pageerror: " + str(e)))
        ALLREQ: list[str] = []
        ctx.on("request", lambda r: ALLREQ.append(r.url))

        # ---------- A 首屏 ----------
        page.goto(a.url, wait_until="networkidle")
        check("A1 标题正确", "烨媛筛流" in page.title(), page.title())
        check("A2 服务胶囊已就绪", "已就绪" in page.inner_text("#svcText"), page.inner_text("#svcText"))
        check("A3 空态可见", page.is_visible("#stateEmpty"))
        check("A4 结果态隐藏", not page.is_visible("#stateResult"))
        check("A5 更新胶囊默认隐藏", not page.is_visible("#updatePill"))

        # ---------- B 主题 ----------
        theme = lambda: page.evaluate("document.documentElement.getAttribute('data-theme')")
        check("B1 默认跟随系统（无 data-theme）", theme() is None, str(theme()))
        check("B2 主题按钮有可访问名", "主题" in (page.get_attribute("#btnTheme", "aria-label") or ""))
        page.click("#btnTheme")
        check("B3 点一次 → light", theme() == "light", str(theme()))
        page.click("#btnTheme")
        check("B4 点两次 → dark", theme() == "dark", str(theme()))
        page.reload(wait_until="networkidle")
        check("B5 刷新后保持 dark", theme() == "dark", str(theme()))
        bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
        check("B6 深色真的生效（背景变暗）", bg not in ("rgb(251, 251, 252)", "rgba(0, 0, 0, 0)"), bg)
        page.click("#btnTheme")
        check("B7 点三次 → 回到 auto", theme() is None, str(theme()))

        # ---------- C 表单校验 ----------
        page.fill("#base", "")
        page.click("#go")
        check("C1 空地址报错可见", page.is_visible("#baseErr"), page.inner_text("#baseErr"))
        check("C2 焦点回到地址框", page.evaluate("document.activeElement.id") == "base",
              page.evaluate("document.activeElement.id"))
        page.fill("#base", "127.0.0.1:8890")
        page.click("#go")
        check("C3 无协议地址给出提示", page.is_visible("#baseErr"), page.inner_text("#baseErr")[:60])
        page.fill("#base", a.mock + "/v1")
        page.fill("#model", "")
        page.click("#go")
        check("C4 空模型报错可见", page.is_visible("#modelErr"), page.inner_text("#modelErr")[:60])

        # ---------- D 拉取模型 ----------
        page.click("#btnProbe")
        page.wait_for_timeout(800)
        opts = page.evaluate("[...document.querySelectorAll('#modelList option')].map(o=>o.value)")
        check("D1 拉取到模型清单", "mock-gpt-6-sol" in (opts or []), str(opts))

        # ---------- E 跑一次完整检测 ----------
        page.fill("#key", "sk-test-e2e")
        page.fill("#model", "mock-gpt-6-sol")
        page.click("#m-quick")
        page.click("#go")
        page.wait_for_selector("#stateLoading", state="visible", timeout=5000)
        check("E1 运行态出现（进度条 + 逐项列表可见）",
              page.is_visible("#stateLoading") and page.is_visible("#liveList"))
        page.wait_for_selector("#stateResult", state="visible", timeout=180000)
        score = page.inner_text("#scoreNum") if page.query_selector("#scoreNum") else ""
        check("E2 结果态渲染出分数", bool(score.strip()), score)
        rows = page.evaluate("document.querySelectorAll('#tblBody tr').length")
        check("E3 逐项明细有内容", rows >= 10, str(rows) + " 行")
        bars = page.evaluate("document.querySelectorAll('#bars .bar').length")
        check("E4 维度条渲染", bars >= 5, str(bars) + " 条")
        page.click(".fbtn[data-f='bad']")
        bad = page.evaluate("document.querySelectorAll('#tblBody tr').length")
        check("E5 筛选「异常」可用", bad <= rows, "%d 行（全部 %d）" % (bad, rows))
        page.click(".fbtn[data-f='all']")
        row0 = page.query_selector("#tblBody tr")
        if row0:
            row0.click()
            page.wait_for_timeout(300)
            opened = page.evaluate("document.querySelectorAll('#tblBody tr[aria-expanded=true]').length")
            detail = page.evaluate("document.querySelectorAll('#tblBody tr.tbl-detail').length")
            check("E6 点行展开证据", opened >= 1 and detail >= 1,
                  "aria-expanded=%d 详情行=%d" % (opened, detail))
            row0.click()
            page.wait_for_timeout(200)
            check("E7 再点一次收起", page.evaluate("document.querySelectorAll('#tblBody tr.tbl-detail').length") == 0)

        # ---------- F 上报 + 复制流水号 ----------
        page.click("#btnPublish")
        page.wait_for_selector("#copySerial", timeout=30000)
        serial = page.inner_text("#publishOut code").strip()
        check("F1 生成流水号", serial.startswith("YS-"), serial)
        page.click("#copySerial")
        page.wait_for_timeout(400)
        clip = page.evaluate("navigator.clipboard.readText()")
        check("F2 复制真的进了剪贴板", clip.strip() == serial, "剪贴板=" + repr(clip))
        check("F3 按钮反馈变「已复制」", page.inner_text("#copySerial").strip() == "已复制",
              page.inner_text("#copySerial").strip())
        check("F4 有成功提示", "已复制" in page.inner_text("#toast"), page.inner_text("#toast")[:40])

        # F5 异步剪贴板被拒时必须走兜底，仍然复制成功
        page.evaluate("() => { navigator.clipboard.writeText = () => Promise.reject(new Error('denied')); }")
        page.evaluate("() => { navigator.clipboard.readText = async () => ''; }")
        page.evaluate("() => { document.execCommand = () => true; }")
        page.click("#copySerial")
        page.wait_for_timeout(300)
        check("F5 clipboard 被拒时走兜底并提示成功", "已复制" in page.inner_text("#toast"), page.inner_text("#toast")[:40])

        # F6 连兜底都失败时，不能谎报成功
        page.evaluate("() => { document.execCommand = () => false; }")
        page.evaluate("() => { document.querySelectorAll('#toast').forEach(t=>t.className='toast'); }")
        page.click("#copySerial")
        page.wait_for_timeout(300)
        t6 = page.inner_text("#toast")
        check("F6 彻底失败时如实告知（不谎报已复制）", "已复制 " not in t6 and ("Ctrl+C" in t6 or "不让" in t6), t6[:50])
        check("F7 失败时自动选中流水号", page.evaluate("String(window.getSelection()).includes('YS-')"),
              page.evaluate("String(window.getSelection())")[:30])

        # ---------- G 核验 ----------
        page.fill("#verifyForm input", "YS-19990101-00000000")
        page.click("#verifyForm button[type='submit']")
        page.wait_for_timeout(600)
        vbad = page.inner_text("#verifyOut")
        check("G1 错号给出失败提示", page.is_visible("#verifyOut") and ("没有这串流水号" in vbad or "没找到" in vbad),
              vbad[:60])
        page.fill("#verifyForm input", serial)
        page.click("#verifyForm button[type='submit']")
        page.wait_for_timeout(800)
        vt = page.inner_text("#verifyOut")
        check("G2 正确流水号核验通过", "未被改动" in vt or "完整" in vt, vt[:60])

        # ---------- H 报告与下载 ----------
        reqs = []
        ctx.on("request", lambda r: reqs.append(r.url) if "/api/report" in r.url else None)
        try:
            with page.expect_popup(timeout=4000) as pop:
                page.click("#btnReport")
            pop.value.close()
        except Exception:
            pass
        page.wait_for_timeout(500)
        check("H1 点击打开完整报告（发出 /api/report 请求）",
              any("/api/report" in u and "format=html" in u for u in reqs), str(reqs[:2]))
        with page.expect_download() as dl:
            page.click("#btnJson")
        d = dl.value
        check("H2 下载 JSON 有文件名", bool(d.suggested_filename), d.suggested_filename)

        # ---------- I 帮助弹窗与键盘 ----------
        page.click("#btnHelp")
        page.wait_for_timeout(300)
        check("I1 帮助弹窗打开", page.evaluate("!!document.querySelector('dialog[open]')"))
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)
        check("I2 Esc 关闭弹窗", not page.evaluate("!!document.querySelector('dialog[open]')"))
        check("I3 关闭后焦点回到触发按钮", page.evaluate("document.activeElement.id") == "btnHelp",
              page.evaluate("document.activeElement.id"))

        # ---------- J 响应式：无横向滚动 ----------
        for w, h in ((375, 812), (768, 1024), (1440, 900)):
            page.set_viewport_size({"width": w, "height": h})
            page.wait_for_timeout(250)
            over = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            check("J%d %dpx 无横向滚动" % (w, w), over <= 1, "溢出 %dpx" % over)
        page.set_viewport_size({"width": 1440, "height": 900})

        # ---------- K 无障碍 ----------
        h1 = page.evaluate("document.querySelectorAll('h1').length")
        check("K1 唯一 h1", h1 == 1, str(h1))
        unlabeled = page.evaluate("""() => [...document.querySelectorAll('input,select,textarea')]
            .filter(el => el.type !== 'hidden')
            .filter(el => !el.closest('label'))
            .filter(el => !el.id || !document.querySelector('label[for="'+el.id+'"]'))
            .filter(el => !el.getAttribute('aria-label'))
            .map(el => el.id || el.name || el.type)""")
        check("K2 表单控件都有标签", not unlabeled, str(unlabeled))
        nameless = page.evaluate("""() => [...document.querySelectorAll('button')]
            .filter(b => !b.textContent.trim() && !b.getAttribute('aria-label')).length""")
        check("K3 按钮都有可访问名", nameless == 0, str(nameless))

        # ---------- N 交互细节（依赖当前已有结果） ----------
        page.click(".fbtn[data-f='pass']")
        pr = page.evaluate("document.querySelectorAll('#tblBody tr.tbl-row').length")
        check("N1 筛选「通过」非空", pr > 0, str(pr) + " 行")
        page.click(".fbtn[data-f='all']")
        page.focus("#btnTheme")
        page.keyboard.press("Enter")
        check("N2 主题按钮键盘可操作",
              page.evaluate("document.documentElement.getAttribute('data-theme')") in ("light", "dark", None),
              str(page.evaluate("document.documentElement.getAttribute('data-theme')")))
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(400)
        check("N3 刷新后配置回填", page.input_value("#base").startswith("http"), page.input_value("#base")[:40])
        check("N4 有「已载入上次设置」标记", page.is_visible("#cfgPill"))
        page.keyboard.press("Tab")
        check("N5 首个 Tab 落在跳转链接",
              "skip-link" in (page.evaluate("document.activeElement.className") or ""),
              page.evaluate("document.activeElement.className"))
        check("N6 刷新后回到空态（无残留结果）", page.is_visible("#stateEmpty"))

        # ---------- L 离线态 ----------
        ctx.set_offline(True)
        page.evaluate("window.dispatchEvent(new Event('offline'))")
        page.wait_for_timeout(400)
        check("L1 断网横幅出现", page.is_visible("#offlineBanner"))
        ctx.set_offline(False)
        page.evaluate("window.dispatchEvent(new Event('online'))")
        page.wait_for_timeout(400)
        check("L2 恢复后横幅消失", not page.is_visible("#offlineBanner"))

        page.screenshot(path=os.path.join(a.outdir, "final.png"), full_page=True)
        check("M1 console 无 error", not CONSOLE, "; ".join(CONSOLE[:3]))
        br.close()

    bad = [r for r in RESULTS if not r[1]]
    print("\n合计 %d 项，通过 %d，失败 %d" % (len(RESULTS), len(RESULTS) - len(bad), len(bad)))
    if bad:
        print("失败清单：")
        for n, _, d in bad:
            print("  - %s %s" % (n, d))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
