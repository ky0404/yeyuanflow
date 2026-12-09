const $ = (s) => document.querySelector(s);
const CAT_NAMES = {};
let JOB = null, TIMER = null, CHECKS = [];

const CATS = [["connect","连通与协议"],["identity","身份与真伪"],["inject","掺水与注入"],
  ["iq","智力与降级"],["params","参数与能力"],["stability","稳定性与性能"],
  ["billing","计费与价格"],["privacy","隐私与安全"]];
CATS.forEach(c => CAT_NAMES[c[0]] = c[1]);

const COLOR = {pass:"#22c55e",warn:"#f59e0b",fail:"#ef4444",skip:"#64748b",error:"#a855f7"};
const SMARK = {pass:"通过",warn:"可疑",fail:"失败",skip:"跳过",error:"异常"};

async function api(path, opts) {
  const r = await fetch(path, opts);
  const ct = r.headers.get("content-type") || "";
  return ct.includes("json") ? r.json() : r.text();
}

function initCats() {
  const box = $("#cats");
  box.innerHTML = CATS.map(([id, name]) =>
    `<label><input type="checkbox" value="${id}" checked><span>${name}</span></label>`).join("");
  box.querySelectorAll("input").forEach(i => i.addEventListener("change", () => {}));
}

$("#fetchBtn").onclick = async () => {
  const base = $("#base").value.trim(), key = $("#key").value.trim();
  if (!base) return;
  $("#model").innerHTML = '<option>加载中…</option>';
  const j = await api(`/api/models?base=${encodeURIComponent(base)}&key=${encodeURIComponent(key)}`);
  if (j.error) { $("#model").innerHTML = `<option value="">${j.error}</option>`; return; }
  const sel = $("#model");
  sel.innerHTML = j.models.map(m => `<option value="${m}">${m}</option>`).join("");
  const prefer = j.models.find(m => /gpt-6-sol$/.test(m)) || j.models.find(m => /sol/.test(m)) || j.models[0];
  if (prefer) sel.value = prefer;
};

$("#runBtn").onclick = async () => {
  const base = $("#base").value.trim(), key = $("#key").value.trim(), model = $("#model").value.trim();
  if (!base || !model) { alert("请填写接口地址与模型"); return; }
  const cats = [...document.querySelectorAll("#cats input:checked")].map(i => i.value);
  $("#runBtn").disabled = true; $("#stopBtn").disabled = false;
  $("#hero").classList.add("hidden"); $("#result").classList.add("hidden");
  $("#live").classList.remove("hidden"); $("#items").innerHTML = ""; $("#catgrid").innerHTML = "";
  const j = await api("/api/run", {method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({base, key, model, tiers: $("#tiers").value,
      aux_key: $("#aux").value, heavy: $("#heavy").checked, categories: cats})});
  if (j.error) { alert(j.error); $("#runBtn").disabled = false; return; }
  JOB = j.job;
  TIMER = setInterval(poll, 450);
  poll();
};

$("#stopBtn").onclick = async () => {
  if (JOB) await api("/api/stop", {method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({job: JOB})});
};

async function poll() {
  if (!JOB) return;
  const p = await api(`/api/progress?job=${JOB}`);
  if (p.error) return;
  $("#statusText").textContent = p.state === "done" ? "完成" : (p.current || "运行中");
  $("#counter").textContent = `${p.done} / ${p.total}`;
  $("#bar").style.width = (p.total ? p.done / p.total * 100 : 0) + "%";
  renderItems(p.results || []);
  if (p.state === "done" || p.state === "error") {
    clearInterval(TIMER);
    $("#runBtn").disabled = false; $("#stopBtn").disabled = true;
    if (p.state === "error") { $("#statusText").textContent = "异常：" + (p.error || ""); return; }
    $("#statusText").textContent = `完成 · 耗时 ${p.elapsed}s`;
    showResult(p);
  }
}

function renderItems(rs) {
  const box = $("#items");
  const seen = box.children.length;
  rs.slice(seen).forEach(r => {
    const d = document.createElement("div");
    d.className = "item";
    const c = COLOR[r.status] || "#64748b";
    const bad = (r.findings || []).filter(f => !f.ok);
    d.innerHTML = `<span class="i">${r.id}</span>
      <span>${r.name}${bad.length ? ` <span style="color:#f59e0b">· ${bad.length} 项异常</span>` : ""}</span>
      <span class="s" style="background:${c}22;color:${c};border-color:${c}55">${SMARK[r.status] || r.status}</span>
      <span class="m">${Math.round(r.ms)}ms</span>`;
    box.appendChild(d);
  });
  box.scrollTop = box.scrollHeight;
}

function showResult(p) {
  const s = p.summary;
  $("#result").classList.remove("hidden");
  const vc = {ok:"#22c55e",low:"#84cc16",medium:"#f59e0b",high:"#f97316",critical:"#ef4444"}[s.level] || "#64748b";
  $("#verdictbox").style.background = vc + "12";
  $("#verdictbox").style.border = "1px solid " + vc + "44";
  $("#verdictbox").innerHTML = `<div class="num" style="color:${vc}">${s.overall.toFixed(0)}</div>
    <div><div class="big" style="color:${vc}">${s.verdict}</div>
    <div style="color:#94a3b8;font-size:12.5px">致命 ${s.critical} · 高危 ${s.high} · 中危 ${s.medium}</div></div>`;

  $("#bars").innerHTML = CATS.map(([id, name]) => {
    const v = s.by_category[id];
    if (v === null || v === undefined)
      return `<div class="bar-row"><span>${name}</span><span class="bar-track"><i style="width:0%"></i></span><span class="bar-val">—</span></div>`;
    const c = v >= 85 ? "#22c55e" : v >= 70 ? "#84cc16" : v >= 55 ? "#f59e0b" : "#ef4444";
    return `<div class="bar-row"><span>${name}</span><span class="bar-track"><i style="width:${v}%;background:${c}"></i></span><span class="bar-val" style="color:${c}">${v.toFixed(0)}</span></div>`;
  }).join("");

  const fails = [];
  (p.results || []).forEach(r => (r.findings || []).forEach(f => {
    if (!f.ok && (f.severity === "critical" || f.severity === "high")) fails.push({r, f});
  }));
  $("#fails").innerHTML = fails.length ? fails.map(x =>
    `<div class="fl"><b>${x.r.id} ${x.r.name}</b> — ${x.f.title}</div>`).join("") : "";
}

function openReport() { if (JOB) window.open(`/api/report?job=${JOB}`, "_blank"); }
async function dlJson() {
  if (!JOB) return;
  const t = await api(`/api/report?job=${JOB}&format=json`);
  const b = new Blob([JSON.stringify(t, null, 2)], {type:"application/json"});
  const a = document.createElement("a"); a.href = URL.createObjectURL(b);
  a.download = `relayscope-${JOB}.json`; a.click();
}

initCats();
api("/api/health").then(h => { if (h.ok) $("#counter").textContent = `0 / ${h.checks}`; });
