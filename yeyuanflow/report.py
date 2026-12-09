# -*- coding: utf-8 -*-
"""Self-contained HTML report renderer (no external assets)."""
import json, html, math, time, hashlib
from .core import CATEGORIES

VERDICT_COLOR = {
    "ok": "#22c55e", "low": "#84cc16", "medium": "#f59e0b",
    "high": "#f97316", "critical": "#ef4444",
}
STATUS_MARK = {"pass": "通过", "warn": "可疑", "fail": "失败", "skip": "跳过", "error": "异常"}
STATUS_COLOR = {"pass": "#22c55e", "warn": "#f59e0b", "fail": "#ef4444",
                "skip": "#64748b", "error": "#a855f7"}
SEV_LABEL = {"critical": "致命", "high": "高", "medium": "中", "low": "低", "info": "信息"}


def esc(s):
    return html.escape(str(s if s is not None else ""))


def _gauge(score, level):
    color = VERDICT_COLOR.get(level, "#64748b")
    circ = 2 * 3.14159 * 54
    off = circ * (1 - score / 100.0)
    return f"""
    <div class="gauge">
      <svg viewBox="0 0 130 130" width="130" height="130">
        <circle cx="65" cy="65" r="54" fill="none" stroke="#1e293b" stroke-width="12"/>
        <circle cx="65" cy="65" r="54" fill="none" stroke="{color}" stroke-width="12"
                stroke-linecap="round" stroke-dasharray="{circ:.1f}" stroke-dashoffset="{off:.1f}"
                transform="rotate(-90 65 65)"/>
      </svg>
      <div class="gauge-num" style="color:{color}">{score:.0f}</div>
      <div class="gauge-cap">综合得分</div>
    </div>"""


def _bars(summary):
    rows = []
    for cat, name, w in CATEGORIES:
        v = summary["by_category"].get(cat)
        if v is None:
            rows.append(f'<div class="bar-row"><span class="bar-name">{esc(name)}</span>'
                        f'<span class="bar-track"><i style="width:0%;background:#334155"></i></span>'
                        f'<span class="bar-val">—</span></div>')
            continue
        color = "#22c55e" if v >= 85 else "#84cc16" if v >= 70 else "#f59e0b" if v >= 55 else "#ef4444"
        rows.append(f'<div class="bar-row"><span class="bar-name">{esc(name)}</span>'
                    f'<span class="bar-track"><i style="width:{v}%;background:{color}"></i></span>'
                    f'<span class="bar-val" style="color:{color}">{v:.0f}</span></div>')
    return "".join(rows)


def _radar(summary):
    """Eight-axis radar of category scores. Renders pure SVG, no JS, no deps."""
    n = len(CATEGORIES)
    cx = cy = 112.0
    R = 74.0
    d = summary["by_category"]

    def pt(i, rr):
        a = -math.pi / 2 + 2 * math.pi * i / n
        return cx + rr * math.cos(a), cy + rr * math.sin(a)

    rings = ""
    for frac in (0.25, 0.5, 0.75, 1.0):
        pts = " ".join("%.1f,%.1f" % pt(i, R * frac) for i in range(n))
        rings += '<polygon points="%s" fill="none" stroke="#1e293b" stroke-width="1"/>' % pts

    spokes = ""
    for i in range(n):
        x, y = pt(i, R)
        spokes += '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#1e293b" stroke-width="1"/>' % (cx, cy, x, y)

    poly, dots, labels = [], "", ""
    for i, (cat, name, _w) in enumerate(CATEGORIES):
        v = d.get(cat)
        frac = 0.0 if v is None else max(0.0, min(100.0, v)) / 100.0
        x, y = pt(i, R * frac)
        poly.append("%.1f,%.1f" % (x, y))
        col = "#475569" if v is None else ("#22c55e" if v >= 85 else "#84cc16" if v >= 70
                                           else "#f59e0b" if v >= 55 else "#ef4444")
        dots += '<circle cx="%.1f" cy="%.1f" r="3" fill="%s"/>' % (x, y, col)
        lx, ly = pt(i, R + 20)
        anchor = "middle"
        if lx > cx + 6:
            anchor = "start"
        elif lx < cx - 6:
            anchor = "end"
        labels += ('<text x="%.1f" y="%.1f" fill="#94a3b8" font-size="9.5" text-anchor="%s" '
                   'dominant-baseline="middle">%s</text>' % (lx, ly, anchor, esc(name[:5])))

    return f"""
    <div class="radar">
      <svg viewBox="0 0 224 224" width="100%" height="224" role="img" aria-label="分项雷达图">
        {rings}{spokes}
        <polygon points="{' '.join(poly)}" fill="#3b82f633" stroke="#60a5fa" stroke-width="1.6"/>
        {dots}{labels}
      </svg>
      <div class="radar-cap">分项雷达（8 个维度，越靠外越好）</div>
    </div>"""


def _card(res):
    color = STATUS_COLOR.get(res.status, "#64748b")
    findings = ""
    for f in res.findings:
        fc = "#22c55e" if f.ok else {"critical": "#ef4444", "high": "#f97316",
                                     "medium": "#f59e0b", "low": "#94a3b8"}.get(f.severity, "#94a3b8")
        icon = "✓" if f.ok else "✗"
        ev = ""
        if f.evidence:
            ev = f'<pre class="ev">{esc(f.evidence)}</pre>'
        findings += (f'<div class="finding"><span class="ficon" style="color:{fc}">{icon}</span>'
                     f'<div class="fbody"><div class="ftitle">{esc(f.title)}'
                     f'<span class="sev">{SEV_LABEL.get(f.severity, f.severity)}</span></div>'
                     f'{("<div class=fd>" + esc(f.detail) + "</div>") if f.detail else ""}'
                     f'{ev}</div></div>')
    data = ""
    if res.data:
        data = f'<details class="raw"><summary>原始数据</summary><pre>{esc(json.dumps(res.data, ensure_ascii=False, indent=1))[:6000]}</pre></details>'
    err = f'<div class="fd" style="color:#f87171">异常：{esc(res.error)}</div>' if res.error else ""
    return f"""
    <div class="card" data-status="{res.status}">
      <div class="card-head">
        <span class="cid">{esc(res.id)}</span>
        <span class="cname">{esc(res.name)}</span>
        <span class="badge" style="background:{color}22;color:{color};border-color:{color}55">{STATUS_MARK.get(res.status, res.status)}</span>
        <span class="ms">{res.ms:.0f}ms</span>
      </div>
      <div class="card-body">{err}{findings}{data}</div>
    </div>"""


BRAND = "烨媛筛流"
BRAND_EN = "YeyuanFlow"


def report_serial(meta, results, summary):
    """内容指纹流水号：重算同一批结果得到同一个号，改动任何一条结论编号即变。"""
    fp = {
        "b": meta.get("base", ""),
        "m": meta.get("model", ""),
        "d": time.strftime("%Y%m%d"),
        "s": round(float(summary.get("overall") or 0), 1),
        "c": summary.get("critical", 0),
        "h": summary.get("high", 0),
        "r": [[r.id, r.status, round(float(r.score or 0), 1)] for r in results],
    }
    digest = hashlib.sha256(
        json.dumps(fp, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    return "YS-%s-%s" % (fp["d"], digest[:8].upper())


def _watermark(serial):
    """平铺水印：打印成 PDF 时每页都会覆盖，截图外传也能追溯到流水号。"""
    line1 = "%s · %s" % (BRAND, serial)
    line2 = "%s · 未授权复制请核对流水号" % BRAND_EN
    return (
        '<svg class="wm" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
        '<defs><pattern id="wmp" width="600" height="400" patternUnits="userSpaceOnUse" '
        'patternTransform="rotate(-26)">'
        '<text x="0" y="46" font-size="17" font-family="-apple-system,Segoe UI,Microsoft YaHei,sans-serif" '
        'fill="#94a3b8" fill-opacity="0.15">%s</text>'
        '<text x="0" y="76" font-size="12" font-family="-apple-system,Segoe UI,Microsoft YaHei,sans-serif" '
        'fill="#94a3b8" fill-opacity="0.11">%s</text>'
        '</pattern></defs><rect width="100%%" height="100%%" fill="url(#wmp)"/></svg>'
    ) % (esc(line1), esc(line2))


def render_html(meta, results, summary, session_id=""):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    level = summary["level"]
    vcolor = VERDICT_COLOR.get(level, "#64748b")
    serial = report_serial(meta, results, summary)

    grouped = {}
    for r in results:
        grouped.setdefault(r.category, []).append(r)

    sections = ""
    for cat, name, w in CATEGORIES:
        rs = grouped.get(cat)
        if not rs:
            continue
        v = summary["by_category"].get(cat)
        vtxt = "—" if v is None else f"{v:.0f}"
        cards = "".join(_card(r) for r in rs)
        sections += f"""
        <section class="cat">
          <h2><span>{esc(name)}</span><small>权重 {int(w*100)}% · 小计 {vtxt}</small></h2>
          {cards}
        </section>"""

    crit = summary["critical"]
    highs = summary["high"]
    banner = ""
    if crit:
        banner = f'<div class="banner crit">检出 {crit} 项致命问题 —— 该站不可用于敏感内容</div>'
    elif highs:
        banner = f'<div class="banner high">检出 {highs} 项高危问题 —— 建议仅用于非敏感任务</div>'

    payload = esc(json.dumps({"meta": meta, "summary": summary,
                              "results": [{"id": r.id, "name": r.name, "cat": r.category,
                                           "status": r.status, "score": r.score, "ms": r.ms,
                                           "data": r.data,
                                           "findings": [f.__dict__ for f in r.findings]}
                                          for r in results]}, ensure_ascii=False))

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>烨媛筛流 报告 · {esc(meta.get('base',''))}</title>
<style>
:root{{--bg:#0b1120;--panel:#111c30;--line:#1e293b;--tx:#e2e8f0;--mut:#94a3b8}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--tx);font:14px/1.65 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}}
.wrap{{max-width:1080px;margin:0 auto;padding:32px 20px 80px}}
header.top{{display:flex;gap:28px;align-items:center;flex-wrap:wrap;border-bottom:1px solid var(--line);padding-bottom:24px;margin-bottom:8px}}
h1{{font-size:22px;margin:0 0 6px}}
.sub{{color:var(--mut);font-size:13px}}
.verdict{{font-size:26px;font-weight:700;color:{vcolor};margin-top:6px}}
.gauge{{position:relative;width:130px;height:130px;flex:0 0 auto}}
.gauge-num{{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:34px;font-weight:800;padding-bottom:14px}}
.gauge-cap{{position:absolute;bottom:8px;width:100%;text-align:center;font-size:11px;color:var(--mut)}}
.meta-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin:18px 0}}
.meta-item{{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 14px}}
.meta-item b{{display:block;color:var(--mut);font-size:11px;font-weight:500;margin-bottom:2px;word-break:break-all}}
.duo{{display:grid;grid-template-columns:1fr 268px;gap:16px;align-items:start;margin:18px 0}}
.radar{{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:10px 8px 6px}}
.radar-cap{{text-align:center;font-size:11px;color:var(--mut);padding-bottom:4px}}
@media (max-width:720px){{.duo{{grid-template-columns:1fr}}}}
.bars{{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin:0}}
.bar-row{{display:grid;grid-template-columns:110px 1fr 40px;gap:12px;align-items:center;margin:7px 0;font-size:13px}}
.bar-track{{height:7px;background:#0f172a;border-radius:4px;overflow:hidden}}
.bar-track i{{display:block;height:100%;border-radius:4px}}
.bar-val{{text-align:right;font-variant-numeric:tabular-nums}}
.banner{{padding:14px 18px;border-radius:10px;margin:18px 0;font-weight:600}}
.banner.crit{{background:#ef444418;border:1px solid #ef444455;color:#fca5a5}}
.banner.high{{background:#f9731618;border:1px solid #f9731655;color:#fdba74}}
.cat{{margin:34px 0}}
.cat h2{{font-size:16px;display:flex;justify-content:space-between;align-items:baseline;
  border-left:3px solid #3b82f6;padding-left:10px;margin:0 0 12px}}
.cat h2 small{{color:var(--mut);font-weight:400;font-size:12px}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:10px;margin:8px 0;overflow:hidden}}
.card-head{{display:flex;gap:10px;align-items:center;padding:10px 14px;cursor:pointer;user-select:none}}
.card-head:hover{{background:#152238}}
.cid{{font-family:ui-monospace,Consolas,monospace;font-size:11px;color:#64748b;min-width:26px}}
.cname{{font-weight:600;flex:1}}
.badge{{font-size:11px;padding:1px 8px;border-radius:20px;border:1px solid}}
.ms{{font-size:11px;color:#64748b;font-variant-numeric:tabular-nums}}
.card-body{{padding:0 14px 12px;display:none}}
.card.open .card-body{{display:block}}
.finding{{display:flex;gap:8px;margin:8px 0;font-size:13px}}
.ficon{{font-weight:700;flex:0 0 14px}}
.ftitle{{font-weight:500}}
.sev{{font-size:10px;color:#64748b;border:1px solid var(--line);border-radius:4px;padding:0 5px;margin-left:8px}}
.fd{{color:var(--mut);font-size:12px;margin-top:2px;word-break:break-word}}
.ev{{background:#0b1120;border:1px solid var(--line);border-radius:6px;padding:8px 10px;
  font-size:11px;color:#94a3b8;overflow:auto;max-height:220px;white-space:pre-wrap;word-break:break-all;margin:6px 0 0}}
.raw summary{{cursor:pointer;color:#64748b;font-size:12px;margin-top:6px}}
.raw pre{{background:#0b1120;border:1px solid var(--line);border-radius:6px;padding:10px;
  font-size:11px;max-height:300px;overflow:auto;color:#94a3b8}}
footer{{margin-top:48px;padding-top:18px;border-top:1px solid var(--line);color:#475569;font-size:12px}}
.wm{{position:fixed;inset:0;width:100%;height:100%;pointer-events:none;z-index:50}}
.actions{{margin:18px 0;display:flex;gap:10px;flex-wrap:wrap}}
button{{background:#1d4ed8;color:#fff;border:0;border-radius:8px;padding:9px 16px;font-size:13px;cursor:pointer}}
button.ghost{{background:#1e293b}}
@media print{{body{{background:#fff;color:#000}}.card-body{{display:block!important}}button{{display:none}}}}
</style></head><body>{_watermark(serial)}<div class="wrap">
<header class="top">
  {_gauge(summary['overall'], level)}
  <div style="flex:1;min-width:260px">
    <h1>烨媛筛流 中转站检测报告</h1>
    <div class="sub">{esc(meta.get('base',''))} · 模型 {esc(meta.get('model',''))}</div>
    <div class="verdict">{esc(summary['verdict'])}</div>
    <div class="sub">致命 {summary['critical']} · 高危 {summary['high']} · 中危 {summary['medium']} · 共 {len(results)} 项检查</div>
  </div>
</header>
{banner}
<div class="meta-grid">
  <div class="meta-item"><b>检测时间</b>{ts}</div>
  <div class="meta-item"><b>端点</b>{esc(meta.get('base',''))}</div>
  <div class="meta-item"><b>模型</b>{esc(meta.get('model',''))}</div>
  <div class="meta-item"><b>模型清单</b>{meta.get('model_count','—')} 个</div>
  <div class="meta-item"><b>耗时</b>{meta.get('elapsed','—')} 秒</div>
  <div class="meta-item"><b>报告流水号</b><span style="font-family:ui-monospace,Consolas,monospace">{esc(serial)}</span></div>
  <div class="meta-item"><b>会话 ID</b>{esc(session_id or '—')}</div>
</div>
<div class="duo"><div class="bars">{_bars(summary)}</div>{_radar(summary)}</div>
<div class="actions">
  <button onclick="document.querySelectorAll('.card').forEach(c=>c.classList.add('open'))">展开全部</button>
  <button class="ghost" onclick="document.querySelectorAll('.card').forEach(c=>c.classList.remove('open'))">收起全部</button>
  <button class="ghost" onclick="window.print()">打印 / 存 PDF</button>
  <button class="ghost" onclick="dl()">下载 JSON</button>
</div>
{sections}
<footer>
烨媛筛流 · 本地检测，密钥不出本机。检测结论基于本次采样，单次结果存在噪声，建议换时段复测 2-3 次。<br>
报告流水号 <b style="color:#94a3b8">{esc(serial)}</b> —— 内容改动会使编号失效，核对编号即可确认报告未被篡改。<br>
本报告不构成对站点经营合法性的判断，仅描述可观测的技术行为。
</footer>
</div>
<script>
const RAW = {payload};
document.querySelectorAll('.card-head').forEach(h=>h.addEventListener('click',()=>h.parentElement.classList.toggle('open')));
function dl(){{
  const b=new Blob([JSON.stringify(RAW,null,2)],{{type:'application/json'}});
  const a=document.createElement('a');a.href=URL.createObjectURL(b);
  a.download='yeyuanflow-'+(RAW.meta.model||'report')+'.json';a.click();
}}
</script></body></html>"""
