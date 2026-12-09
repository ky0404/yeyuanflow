# -*- coding: utf-8 -*-
"""Command-line runner: python run_cli.py --base URL --key KEY --model M [--out dir]"""
import argparse, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from yeyuanflow import checks as C, report as R
from yeyuanflow import __version__ as VERSION
from yeyuanflow.core import score_report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--key", default="")
    ap.add_argument("--key-env", default="",
                    help="从环境变量读取 key（避免 key 出现在 shell 历史里）")
    ap.add_argument("--model", required=True)
    ap.add_argument("--tiers", default="")
    ap.add_argument("--aux-key", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--cats", default="")
    ap.add_argument("--heavy", action="store_true")
    ap.add_argument("--out", default="out")
    ap.add_argument("--publish", default="",
                    help="报告生成后上报到核验服务，例如 https://yeyuanflow.com")
    ap.add_argument("--publish-token", default="",
                    help="上报令牌；留空读环境变量 YSF_PUBLISH_TOKEN")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--mode", default="full", choices=list(C.MODES),
                    help="quick=16 项快速筛查 / standard=跳过昂贵项 / full=全部")
    a = ap.parse_args()
    if not a.key and a.key_env:
        a.key = os.environ.get(a.key_env, "")
        if not a.key:
            print("环境变量 %s 为空" % a.key_env, file=sys.stderr)
            return 2

    os.makedirs(a.out, exist_ok=True)
    ctx = C.Ctx(a.base, a.key, a.model,
                tiers=[t.strip() for t in a.tiers.split(",") if t.strip()],
                aux_key=a.aux_key or None, heavy=a.heavy, mode=a.mode)
    mx = ctx.client.get("/v1/models")
    if mx.ok and isinstance(mx.json, dict):
        ctx.models = [m.get("id") for m in (mx.json.get("data") or []) if isinstance(m, dict)]
    print("models: %d" % len(ctx.models))

    t0 = time.time()
    def prog(i, total, r):
        if not a.quiet:
            print("[%3d/%3d] %-4s %-28s %-5s %6.0fms" % (
                i, total, r.id, r.name[:26], r.status, r.ms), flush=True)
    only = set(x.strip() for x in a.only.split(",") if x.strip()) or None
    cats = [x.strip() for x in a.cats.split(",") if x.strip()] or None
    res = C.run_all(ctx, on_progress=prog, only=only, categories=cats, mode=a.mode)
    s = score_report(res)
    elapsed = round(time.time() - t0, 1)
    meta = {"base": a.base, "model": a.model, "mode": a.mode, "model_count": len(ctx.models), "elapsed": elapsed}

    html = R.render_html(meta, res, s, "cli")
    hp = os.path.join(a.out, "report.html")
    with open(hp, "w", encoding="utf-8") as f:
        f.write(html)
    jp = os.path.join(a.out, "report.json")
    serial = R.report_serial(meta, res, s)
    with open(jp, "w", encoding="utf-8") as f:
        json.dump({"serial": serial,
                   "tool": {"name": "YeyuanFlow", "version": VERSION},
                   "meta": meta, "summary": s, "results": [
            {"id": r.id, "name": r.name, "cat": r.category, "status": r.status,
             "score": round(r.score, 3), "ms": r.ms, "error": r.error, "data": r.data,
             "findings": [x.__dict__ for x in r.findings]} for r in res]},
            f, ensure_ascii=False, indent=2)

    print("\n===== RESULT =====")
    print("overall=%.1f verdict=%s level=%s" % (s["overall"], s["verdict"], s["level"]))
    for k, v in s["by_category"].items():
        print("  %-10s %s" % (k, "n/a" if v is None else "%.1f" % v))
    print("critical=%d high=%d medium=%d" % (s["critical"], s["high"], s["medium"]))
    bad = [(r.id, r.name, f.title) for r in res for f in r.findings if not f.ok and f.severity in ("critical", "high")]
    for b in bad:
        print("  !! %s %s -> %s" % b)
    errs = [(r.id, r.error) for r in res if r.status == "error"]
    for e in errs:
        print("  ?? ERROR %s: %s" % e)
    print("serial: %s" % serial)
    print("report:", os.path.abspath(hp))

    if a.publish:
        from yeyuanflow import publish as P
        try:
            r = P.report_file(jp, a.publish, a.publish_token or None)
            print("published: %s%s" % (a.publish.rstrip("/"), r.get("url", "")))
        except P.PublishError as e:
            print("publish failed: %s" % e, file=sys.stderr)
            return 3


if __name__ == "__main__":
    main()
