/* 烨媛筛流 · 单页面板前端（零依赖、无构建；类名严格对齐 style.css） */
(function () {
  "use strict";

  var $ = function (id) { return document.getElementById(id); };
  var state = { job: null, poll: null, results: [], summary: null, meta: null,
                filter: "all", cats: [], running: false, pollFail: 0, rows: [] };

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function toast(msg, kind) {
    var t = $("toast");
    t.textContent = msg;
    t.className = "toast is-on" + (kind ? " is-" + kind : "");
    clearTimeout(t._h);
    t._h = setTimeout(function () { t.className = "toast"; }, 3600);
  }

  function api(path, opts) {
    opts = opts || {};
    var init = { method: opts.method || "GET", headers: {} };
    if (opts.body) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(opts.body);
    }
    var ac = new AbortController();
    var timer = setTimeout(function () { ac.abort(); }, opts.timeout || 90000);
    init.signal = ac.signal;
    return fetch(path, init).then(function (r) {
      clearTimeout(timer);
      return r.text().then(function (txt) {
        var data = null;
        try { data = txt ? JSON.parse(txt) : null; } catch (e) { data = { raw: txt }; }
        if (!r.ok) {
          var err = new Error((data && (data.error || data.message)) || ("HTTP " + r.status));
          err.status = r.status; err.data = data; throw err;
        }
        return data;
      });
    }, function (e) {
      clearTimeout(timer);
      var err = new Error(e && e.name === "AbortError"
        ? "请求超时，检查中转站线路或调大超时" : "连不上本机服务");
      err.network = true; throw err;
    });
  }

  function fmtMs(ms) {
    if (ms == null) return "";
    if (ms < 1000) return Math.round(ms) + "ms";
    if (ms < 60000) return (ms / 1000).toFixed(1) + "s";
    return Math.floor(ms / 60000) + "m" + Math.round((ms % 60000) / 1000) + "s";
  }

  var MARK = { pass: "m-pass", warn: "m-warn", fail: "m-fail", skip: "m-skip", error: "m-error" };
  var LABEL = { pass: "通过", warn: "疑点", fail: "异常", skip: "跳过", error: "出错" };
  function markOf(s) { return MARK[s] || "m-skip"; }
  function labelOf(s) { return LABEL[s] || s; }

  var LEVEL_VAR = { ok: "--success", low: "--info", medium: "--warning",
                    high: "--danger", critical: "--danger" };
  function levelVar(l) { return LEVEL_VAR[l] || "--fg-muted"; }

  function show(which) {
    ["stateEmpty", "stateLoading", "stateError", "stateResult"].forEach(function (id) {
      $(id).hidden = id !== which;
    });
  }

  /* ---------------- health / config ---------------- */

  function health() {
    return api("/api/health", { timeout: 4000 }).then(function (d) {
      $("svcPill").className = "pill is-ok";
      $("svcText").textContent = "本机服务已就绪";
      if (d && d.categories) { state.cats = d.categories; renderCatPick(); }
      if (d && d.version) {
        state.version = d.version;
        $("footStat").textContent = "v" + d.version;
      }
      return d;
    }, function () {
      $("svcPill").className = "pill is-bad";
      $("svcText").textContent = "本机服务未响应";
      throw new Error("down");
    });
  }

  function loadConfig() {
    return api("/api/config", { timeout: 5000 }).then(function (c) {
      if (!c) return;
      if (c.base) $("base").value = c.base;
      if (c.model) $("model").value = c.model;
      if (c.tiers) $("tiers").value = c.tiers;
      if (c.timeout) $("timeout").value = c.timeout;
      if (c.mode) {
        var r = document.getElementById("m-" + c.mode);
        if (r) r.checked = true;
      }
      if (c.saved_any) $("cfgPill").hidden = false;
      if (c.has_key) {
        $("key").placeholder = "已保存（留空则沿用）";
        $("remember").checked = true;
      }
    }, function () {});
  }

  function collectConfig() {
    var mode = "quick";
    var r = document.querySelector('input[name="mode"]:checked');
    if (r) mode = r.value;
    var cats = [].slice.call(document.querySelectorAll("#catPick input:checked"))
      .map(function (x) { return x.value; });
    return {
      base: $("base").value.trim(),
      key: $("key").value.trim(),
      model: $("model").value.trim(),
      mode: mode,
      tiers: $("tiers").value.trim(),
      timeout: parseInt($("timeout").value, 10) || 120,
      categories: cats,
      remember: $("remember").checked
    };
  }

  function saveConfig(cfg) {
    return api("/api/config", { method: "POST", timeout: 6000, body: {
      base: cfg.base, model: cfg.model, mode: cfg.mode, tiers: cfg.tiers,
      timeout: cfg.timeout, key: cfg.remember ? cfg.key : "", remember: cfg.remember
    } }).catch(function () {});
  }

  /* ---------------- validation ---------------- */

  function setErr(id, msg, inputId) {
    var el = $(id);
    if (el) { el.textContent = msg || ""; el.hidden = !msg; }
    if (inputId) {
      var input = $(inputId);
      if (input) {
        if (msg) input.setAttribute("aria-invalid", "true");
        else input.removeAttribute("aria-invalid");
      }
    }
  }

  function validate(cfg) {
    var bad = false;
    setErr("baseErr", "", "base");
    setErr("keyErr", "", "key");
    setErr("modelErr", "", "model");

    if (!cfg.base) { setErr("baseErr", "填中转站地址，例如 https://example.com/v1", "base"); bad = true; }
    else if (!/^https?:\/\//i.test(cfg.base)) { setErr("baseErr", "地址要以 http:// 或 https:// 开头", "base"); bad = true; }
    else if (/\s/.test(cfg.base)) { setErr("baseErr", "地址里不能有空格", "base"); bad = true; }

    var storedKey = $("key").placeholder.indexOf("已保存") === 0;
    if (!cfg.key && !storedKey) { setErr("keyErr", "填 API Key", "key"); bad = true; }
    if (!cfg.model) { setErr("modelErr", "填被测模型，或点「拉取」选一个", "model"); bad = true; }

    if (bad) {
      // 报错要落到具体字段：滚动到可见 + 把焦点送进去，键盘用户才知道改哪
      var first = document.querySelector(".err:not([hidden])");
      if (first) first.scrollIntoView({ block: "center", behavior: "smooth" });
      var field = document.querySelector("[aria-invalid='true']");
      if (field) { try { field.focus({ preventScroll: true }); } catch (e) { field.focus(); } }
    }
    return !bad;
  }

  /* ---------------- models ---------------- */

  function probeModels() {
    var base = $("base").value.trim();
    if (!base) { setErr("baseErr", "先填地址", "base"); $("base").focus(); return; }
    var btn = $("btnProbe");
    btn.disabled = true; btn.textContent = "…";
    $("probeMsg").textContent = "正在读取模型清单…";
    setErr("modelErr", "", "model");
    api("/api/models?base=" + encodeURIComponent(base) +
        "&key=" + encodeURIComponent($("key").value.trim()), { timeout: 45000 })
      .then(function (d) {
        var list = (d && d.models) || [];
        $("modelList").innerHTML = list.map(function (m) {
          return '<option value="' + esc(m) + '"></option>';
        }).join("");
        $("probeMsg").innerHTML = list.length
          ? "读到 <b>" + list.length + "</b> 个模型，输入框可下拉选择。"
          : (d && d.error ? "读取失败：" + esc(d.error) : "站点没返回清单，手填模型名也行。");
        if (list.length && !$("model").value) $("model").value = list[0];
      }, function (e) {
        $("probeMsg").textContent = "读取失败：" + e.message;
      })
      .then(function () { btn.disabled = false; btn.textContent = "拉取"; });
  }

  function renderCatPick() {
    var box = $("catPick");
    if (!box || !state.cats.length) return;
    box.innerHTML = state.cats.map(function (c) {
      return '<label class="check"><input type="checkbox" value="' + esc(c.key) + '" checked> ' +
             esc(c.name) + "</label>";
    }).join("");
    var chips = $("catChips");
    if (chips) chips.innerHTML = state.cats.map(function (c) {
      return '<span class="chip" id="chip-' + esc(c.key) + '"><span>' + esc(c.name) +
             '</span><span class="chip-n">0/0</span></span>';
    }).join("");
  }

  /* ---------------- run ---------------- */

  function startRun(e) {
    if (e) e.preventDefault();
    if (state.running) return;
    var cfg = collectConfig();
    if (!validate(cfg)) return;

    saveConfig(cfg);
    state.running = true;
    state.results = [];
    $("go").disabled = true;
    $("go").textContent = "检测中…";
    $("stop").hidden = false;
    show("stateLoading");
    $("panelMeta").textContent = "";
    $("pgBar").style.width = "0%";
    $("pgDone").textContent = "0";
    $("pgTotal").textContent = "0";
    $("pgSub").textContent = "正在连接 " + cfg.base;
    $("liveList").innerHTML = "";

    api("/api/run", { method: "POST", timeout: 60000, body: {
      base: cfg.base, key: cfg.key, model: cfg.model, mode: cfg.mode,
      tiers: cfg.tiers, timeout: cfg.timeout, categories: cfg.categories
    } }).then(function (d) {
      state.job = d.job;
      state.meta = d.meta || null;
      $("pgTotal").textContent = d.total || 0;
      $("pgTitle").textContent = "正在检测 " + (cfg.model || "");
      poll();
    }, function (err) { failRun(err, "检测没能开始"); });
  }

  function failRun(err, title) {
    state.running = false;
    clearTimeout(state.poll);
    $("go").disabled = false;
    $("go").textContent = "开始检测";
    $("stop").hidden = true;
    show("stateError");
    $("errTitle").textContent = title || (err.network ? "连不上本机服务" : "检测中断");
    $("errMsg").textContent = err.message || "未知错误";
    $("errDetail").textContent = err.data ? JSON.stringify(err.data, null, 2) : (err.stack || "");
  }

  function poll() {
    if (!state.job) return;
    api("/api/progress?job=" + encodeURIComponent(state.job), { timeout: 15000 })
      .then(function (j) {
        state.pollFail = 0;
        renderProgress(j);
        if (j.state === "done") { finishRun(j); return; }
        if (j.state === "error") { failRun(new Error(j.error || "检测过程中出错")); return; }
        if (j.state === "stopped") {
          state.running = false;
          $("go").disabled = false;
          $("go").textContent = "开始检测";
          $("stop").hidden = true;
          toast("已停止检测", "warn");
          if (j.results && j.results.length) finishRun(j); else show("stateEmpty");
          return;
        }
        state.poll = setTimeout(poll, 700);
      }, function (err) {
        state.pollFail++;
        if (state.pollFail > 8) { failRun(err); return; }
        state.poll = setTimeout(poll, 1500);
      });
  }

  function renderProgress(j) {
    var total = j.total || 0, done = j.done || 0;
    var pct = j.percent != null ? j.percent : (total ? Math.round(done / total * 100) : 0);
    $("pgBar").style.width = pct + "%";
    $("pgTrack").setAttribute("aria-valuenow", String(pct));
    $("pgDone").textContent = done;
    $("pgTotal").textContent = total || "?";
    $("pgSub").textContent = j.current ? "正在跑：" + j.current : (done ? "收尾中…" : "准备中");
    if (j.elapsed) $("panelMeta").textContent = "已用 " + fmtMs(j.elapsed * 1000);

    var live = j.live || [];
    if (live.length) {
      $("liveList").innerHTML = live.slice(-9).reverse().map(function (r) {
        return '<div class="lrow">' +
          '<span class="mark ' + markOf(r.status) + '">' + labelOf(r.status) + "</span>" +
          '<span class="lrow-name">' + esc(r.id + " " + r.name) + "</span>" +
          '<span class="chip-n">' + (r.score != null ? Math.round(r.score * 100) : "-") + "</span>" +
          '<span class="lrow-ms">' + fmtMs(r.ms) + "</span></div>";
      }).join("");
    }

    if (j.by_category) {
      state.cats.forEach(function (c) {
        var el = $("chip-" + c.key);
        if (!el) return;
        var b = j.by_category[c.key];
        if (!b) { el.hidden = true; return; }
        el.hidden = false;
        el.className = "chip" + (b.done >= b.total ? " is-done" : " is-active");
        el.innerHTML = "<span>" + esc(c.name) + '</span><span class="chip-n">' +
                       b.done + "/" + b.total + "</span>";
      });
    }
  }

  function finishRun(j) {
    state.running = false;
    clearTimeout(state.poll);
    $("go").disabled = false;
    $("go").textContent = "重新检测";
    $("stop").hidden = true;
    state.results = j.results || [];
    state.summary = j.summary || null;
    state.meta = j.meta || state.meta;
    if (!state.results.length) { show("stateEmpty"); toast("没有拿到任何检测结果", "warn"); return; }
    renderResult();
    show("stateResult");
    if (j.elapsed) {
      $("panelMeta").textContent = "耗时 " + fmtMs(j.elapsed * 1000) +
        " · " + state.results.length + " 项";
    }
  }

  /* ---------------- result ---------------- */

  function renderResult() {
    var s = state.summary || {};
    var level = s.level || "medium";
    var overall = Number(s.overall || 0);

    $("scoreNum").textContent = overall.toFixed(1);
    var len = 351.86;
    var ring = $("ringVal");
    ring.style.stroke = "var(" + levelVar(level) + ")";
    ring.style.strokeDashoffset = String(len - len * Math.min(100, overall) / 100);

    var vt = $("verdictT");
    vt.textContent = s.verdict || "—";
    vt.style.color = "var(" + levelVar(level) + ")";

    var crit = s.critical || 0, high = s.high || 0, med = s.medium || 0;
    $("verdictD").textContent = crit
      ? "发现 " + crit + " 项致命证据，这家不建议长期使用。"
      : (high ? "发现 " + high + " 项高危问题，敏感项目别走这里。"
              : (med ? "有几处值得注意，常规问答问题不大。" : "没扫到明显掺水或降级的痕迹。"));

    $("counts").innerHTML =
      '<div class="count is-crit"><b>' + crit + "</b><span>致命</span></div>" +
      '<div class="count is-high"><b>' + high + "</b><span>高危</span></div>" +
      '<div class="count"><b>' + med + "</b><span>疑点</span></div>";

    renderBars(s.by_category || {});
    renderIssues();
    renderTable();
  }

  function renderBars(byCat) {
    $("bars").innerHTML = state.cats.map(function (c) {
      var v = byCat[c.key];
      if (v == null) return "";
      var color = v >= 85 ? "--success" : (v >= 70 ? "--info" : (v >= 55 ? "--warning" : "--danger"));
      return '<div class="bar"><span class="bar-l">' + esc(c.name) + "</span>" +
        '<span class="bar-track"><i style="width:' + v + "%;background:var(" + color + ')"></i></span>' +
        '<span class="bar-v">' + Number(v).toFixed(1) + "</span></div>";
    }).join("");
  }

  function renderIssues() {
    var out = [];
    state.results.forEach(function (r) {
      (r.findings || []).forEach(function (f) {
        if (f.ok || f.severity === "info" || f.severity === "low") return;
        out.push({ id: r.id, name: r.name, f: f });
      });
    });
    var W = { critical: 0, high: 1, medium: 2, low: 3, info: 4 };
    out.sort(function (a, b) { return (W[a.f.severity] || 9) - (W[b.f.severity] || 9); });

    if (!out.length) { $("issuesWrap").hidden = true; return; }
    $("issuesWrap").hidden = false;
    $("issues").innerHTML = out.slice(0, 10).map(function (o) {
      var sev = o.f.severity === "critical" ? "" : " sev-" + o.f.severity;
      return '<div class="issue' + sev + '">' +
        '<div class="issue-id">' + esc(o.id) + "</div>" +
        "<div><p class=\"issue-t\">" + esc(o.f.title) + "</p>" +
        (o.f.detail ? '<p class="issue-d">' + esc(o.f.detail) + "</p>" : "") +
        "</div></div>";
    }).join("");
  }

  function renderTable() {
    var rows = state.results.filter(function (r) {
      var f = state.filter;
      if (f === "all") return true;
      if (f === "bad") return r.status === "fail" || r.status === "warn" || r.status === "error";
      return r.status === f;
    });
    state.rows = rows;
    var body = $("tblBody");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="4" class="hint">没有符合筛选条件的检测项</td></tr>';
      return;
    }
    body.innerHTML = rows.map(function (r, i) {
      return '<tr class="tbl-row" tabindex="0" data-i="' + i + '" aria-expanded="false">' +
        '<td class="c-id">' + esc(r.id) + "</td>" +
        '<td class="c-name">' + esc(r.name) + "</td>" +
        '<td class="c-st"><span class="mark ' + markOf(r.status) + '">' + labelOf(r.status) + "</span></td>" +
        '<td class="c-ms">' + fmtMs(r.ms) + "</td></tr>";
    }).join("");
  }

  function toggleRow(tr) {
    var r = state.rows[parseInt(tr.dataset.i, 10)];
    if (!r) return;
    var next = tr.nextElementSibling;
    if (next && next.classList.contains("tbl-detail")) {
      next.remove();
      tr.setAttribute("aria-expanded", "false");
      return;
    }
    var items = (r.findings || []).map(function (f) {
      return "<li><b>" + (f.ok ? "OK" : "问题") + "</b> · " + esc(f.title) +
        (f.detail ? " — " + esc(f.detail) : "") + "</li>";
    }).join("");
    var det = document.createElement("tr");
    det.className = "tbl-detail";
    det.innerHTML = '<td colspan="4">' +
      (r.error ? '<p class="err">' + esc(r.error) + "</p>" : "") +
      (items ? "<ul>" + items + "</ul>" : '<p class="hint">这一项没有额外证据</p>') +
      (r.data && Object.keys(r.data).length
        ? '<details><summary class="hint">原始数据</summary><pre class="issue-d">' +
          esc(JSON.stringify(r.data, null, 2).slice(0, 2400)) + "</pre></details>" : "") +
      "</td>";
    tr.parentNode.insertBefore(det, tr.nextSibling);
    tr.setAttribute("aria-expanded", "true");
  }

  /* ---------------- report / publish / verify ---------------- */

  function openReport() {
    if (!state.job) return;
    window.open("/api/report?job=" + encodeURIComponent(state.job) + "&format=html",
                "_blank", "noopener");
  }

  function downloadJson() {
    if (!state.job) return;
    var a = document.createElement("a");
    a.href = "/api/report?job=" + encodeURIComponent(state.job) + "&format=json";
    a.download = "yeyuanflow-" + state.job + ".json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    toast("已开始下载 JSON 证据包");
  }

  function publish() {
    if (!state.job) return;
    var btn = $("btnPublish");
    btn.disabled = true;
    btn.textContent = "生成中…";
    api("/api/publish", { method: "POST", timeout: 30000, body: { job: state.job } })
      .then(function (d) {
        var out = $("publishOut");
        out.hidden = false;
        if (d && d.ok) {
          out.innerHTML = '<div class="vres is-ok"><span class="vres-ico">✓</span><div>' +
            '<p class="vres-t">报告已存档，核验码已生成</p>' +
            '<p class="vres-d">把下面这串流水号给需要的人，他在本页「报告核验」里输入，就能确认这份报告没被改过。</p>' +
            '<div class="serial-box"><code>' + esc(d.serial) + "</code>" +
            '<button class="btn btn-sm" type="button" id="copySerial">复制</button></div></div></div>';
          $("copySerial").addEventListener("click", function () {
            var btn = this, code = btn.previousElementSibling, t = d.serial;
            copyText(t).then(function (ok) {
              if (ok) {
                toast("已复制 " + t, "ok");
                btn.textContent = "已复制";
                setTimeout(function () { btn.textContent = "复制"; }, 1600);
              } else {
                selectNode(code);
                toast("浏览器不让写剪贴板，已帮你选中，按 Ctrl+C 即可", "warn");
              }
            });
          });
        } else {
          out.innerHTML = '<div class="vres is-bad"><span class="vres-ico">!</span><div>' +
            '<p class="vres-t">没能存档</p><p class="vres-d">' +
            esc((d && d.error) || "未知原因") + "</p></div></div>";
        }
      }, function (e) {
        toast("生成失败：" + e.message, "danger");
      })
      .then(function () { btn.disabled = false; btn.textContent = "上报并生成核验码"; });
  }

  function verify(e) {
    if (e) e.preventDefault();
    var serial = $("serial").value.trim().toUpperCase();
    var out = $("verifyOut");
    if (!serial) { $("serial").focus(); return; }
    if (serial.indexOf("YS-") !== 0) {
      out.hidden = false;
      out.innerHTML = '<div class="vres is-bad"><span class="vres-ico">!</span><div>' +
        '<p class="vres-t">流水号格式不对</p><p class="vres-d">应该是 YS-年月日-8位校验码，例如 YS-20261210-640724D1。</p></div></div>';
      return;
    }
    var btn = $("verifyBtn");
    btn.disabled = true; btn.textContent = "核验中…";
    api("/api/verify?serial=" + encodeURIComponent(serial), { timeout: 20000 })
      .then(function (d) {
        out.hidden = false;
        if (!d || !d.found) {
          out.innerHTML = '<div class="vres is-bad"><span class="vres-ico">?</span><div>' +
            '<p class="vres-t">没有这串流水号</p><p class="vres-d">' +
            "要么编号输错了，要么这份报告不是本工具出的、或不是这台机器生成的。</p></div></div>";
        } else if (d.intact) {
          out.innerHTML = '<div class="vres is-ok"><span class="vres-ico">✓</span><div>' +
            '<p class="vres-t">报告真实且完整</p><p class="vres-d">站点 <b>' + esc(d.site || "—") +
            "</b> · 模型 <b>" + esc(d.model || "—") + "</b> · 可信度 <b>" + esc(d.overall) +
            "</b>（" + esc(d.verdict || "") + "）<br>出具时间：" + esc(d.created_at || "—") +
            "<br>内容指纹：" + esc(d.hash_actual || "") + "</p></div></div>";
        } else {
          out.innerHTML = '<div class="vres is-bad"><span class="vres-ico">✗</span><div>' +
            '<p class="vres-t">编号对得上，但内容被改过</p><p class="vres-d">' +
            "存档指纹 <code>" + esc(d.hash_expected || "") + "</code>，这份是 <code>" +
            esc(d.hash_actual || "") + "</code></p></div></div>";
        }
      }, function (err) {
        out.hidden = false;
        out.innerHTML = '<div class="vres is-bad"><span class="vres-ico">!</span><div>' +
          '<p class="vres-t">核验失败</p><p class="vres-d">' + esc(err.message) + "</p></div></div>";
      })
      .then(function () { btn.disabled = false; btn.textContent = "核验"; });
  }

  /* ---------------- help ---------------- */

  function help() {
    var dlg = document.createElement("dialog");
    dlg.className = "helpdlg";
    dlg.innerHTML =
      "<h2>三步拿到结论</h2>" +
      "<ol><li><b>填地址</b>：中转站文档里给的 Base URL，通常以 <code>/v1</code> 结尾。</li>" +
      "<li><b>填 Key</b>：你自己的 key，只存在这台电脑上。</li>" +
      "<li><b>点开始</b>：结果、证据、报告、核验码都在右边这一页。</li></ol>" +
      '<p class="hint">检测会真实消耗少量额度。拿不准就先跑「快速筛查」，一分钟出结论。</p>' +
      '<form method="dialog"><button class="btn btn-primary btn-block">知道了</button></form>';
    document.body.appendChild(dlg);
    dlg.addEventListener("close", function () { dlg.remove(); });
    dlg.showModal();
  }

  /* ---------------- 剪贴板 ---------------- */

  // 复制失败不能装作成功：先试异步剪贴板，被拒就退回 execCommand，再不行就选中让用户自己按 Ctrl+C
  function legacyCopy(text) {
    try {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.top = "-1000px";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      ta.setSelectionRange(0, text.length);
      var ok = document.execCommand("copy");
      ta.remove();
      return !!ok;
    } catch (e) { return false; }
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).then(
        function () { return true; },
        function () { return legacyCopy(text); }
      );
    }
    return Promise.resolve(legacyCopy(text));
  }

  function selectNode(node) {
    try {
      var r = document.createRange();
      r.selectNodeContents(node);
      var sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(r);
    } catch (e) {}
  }

  /* ---------------- 主题：跟随系统 / 浅色 / 深色 ---------------- */

  var THEME_KEY = "yf-theme";
  var THEME_MODES = ["auto", "light", "dark"];
  var THEME_LABEL = { auto: "跟随系统", light: "浅色", dark: "深色" };
  var THEME_ICON = {
    auto: '<rect x="3" y="4.5" width="18" height="12" rx="2.2" stroke="currentColor" stroke-width="1.6"/>' +
          '<path d="M9.5 20h5M12 16.5V20" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>',
    light: '<circle cx="12" cy="12" r="4.4" stroke="currentColor" stroke-width="1.6"/>' +
           '<path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.1 5.1l1.6 1.6M17.3 17.3l1.6 1.6' +
           'M18.9 5.1l-1.6 1.6M6.7 17.3l-1.6 1.6" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>',
    dark: '<path d="M20 13.6A8.3 8.3 0 019.4 4a8.6 8.6 0 1010.6 9.6z" stroke="currentColor" ' +
          'stroke-width="1.6" stroke-linejoin="round"/>'
  };

  function themeMode() {
    try {
      var t = localStorage.getItem(THEME_KEY);
      return THEME_MODES.indexOf(t) >= 0 ? t : "auto";
    } catch (e) { return "auto"; }
  }

  function applyTheme(mode) {
    var root = document.documentElement;
    if (mode === "auto") root.removeAttribute("data-theme");
    else root.setAttribute("data-theme", mode);
    var ico = $("themeIcon");
    if (ico) ico.innerHTML = THEME_ICON[mode];
    var label = "主题：" + THEME_LABEL[mode] + "（点击切换）";
    var b = $("btnTheme");
    b.setAttribute("aria-label", label);
    b.title = label;
    try { localStorage.setItem(THEME_KEY, mode); } catch (e) {}
  }

  function cycleTheme() {
    var m = themeMode();
    applyTheme(THEME_MODES[(THEME_MODES.indexOf(m) + 1) % THEME_MODES.length]);
  }

  /* ---------------- 版本与更新提示 ---------------- */

  function checkUpdate() {
    var cur = state.version || "0";
    api("/api/update?current=" + encodeURIComponent(cur), { timeout: 9000 })
      .then(function (d) {
        if (!d || !d.ok || !d.newer || !d.latest) return;
        $("updateText").textContent = "新版本 " + d.latest;
        var p = $("updatePill");
        p.hidden = false;
        p.addEventListener("click", function () { updateDialog(d); });
      }, function () { /* 查不到就算了，不打扰 */ });
  }

  function updateDialog(d) {
    var dlg = document.createElement("dialog");
    dlg.className = "helpdlg";
    dlg.innerHTML =
      "<h2>有新版本 " + esc(d.latest) + "</h2>" +
      "<p class=\"vres-d\">当前 " + esc(state.version || "—") + "。新版本改了什么、修了什么，都在发布页里。</p>" +
      "<p class=\"hint\">更新不会自己动手：点下面的按钮去下载新包，解压覆盖旧的 <code>yeyuanflow.exe</code> 即可，" +
      "配置和报告存在 <code>%USERPROFILE%\\.yeyuanflow\\</code>，不会丢。</p>" +
      "<form method=\"dialog\" class=\"row\" style=\"margin-top:var(--s4)\">" +
      "<a class=\"btn btn-primary\" href=\"" + esc(d.url || "#") + "\" target=\"_blank\" rel=\"noopener\">去下载</a>" +
      "<button class=\"btn\" value=\"ok\">以后再说</button></form>";
    document.body.appendChild(dlg);
    dlg.addEventListener("close", function () { dlg.remove(); });
    dlg.showModal();
  }

  /* ---------------- bind ---------------- */

  function bind() {
    $("form").addEventListener("submit", startRun);
    $("btnProbe").addEventListener("click", probeModels);
    $("btnHelp").addEventListener("click", help);
    $("btnTheme").addEventListener("click", cycleTheme);
    $("errRetry").addEventListener("click", function () { show("stateEmpty"); });
    $("btnReport").addEventListener("click", openReport);
    $("btnJson").addEventListener("click", downloadJson);
    $("btnPublish").addEventListener("click", publish);
    $("verifyForm").addEventListener("submit", verify);

    $("stop").addEventListener("click", function () {
      if (!state.job) return;
      $("stop").disabled = true;
      api("/api/stop", { method: "POST", timeout: 8000, body: { job: state.job } })
        .then(function () { toast("已请求停止，正在收尾…", "warn"); },
              function (e) { toast("停止失败：" + e.message, "danger"); })
        .then(function () { $("stop").disabled = false; });
    });

    $("eye").addEventListener("click", function () {
      var k = $("key"), on = k.type === "password";
      k.type = on ? "text" : "password";
      this.setAttribute("aria-pressed", on ? "true" : "false");
      this.setAttribute("aria-label", on ? "隐藏密钥" : "显示密钥");
      k.focus();
    });

    $("filter").addEventListener("click", function (e) {
      var b = e.target.closest(".fbtn");
      if (!b) return;
      [].slice.call(this.querySelectorAll(".fbtn")).forEach(function (x) {
        x.setAttribute("aria-pressed", x === b ? "true" : "false");
      });
      state.filter = b.dataset.f;
      renderTable();
    });

    $("tblBody").addEventListener("click", function (e) {
      var tr = e.target.closest(".tbl-row");
      if (tr) toggleRow(tr);
    });
    $("tblBody").addEventListener("keydown", function (e) {
      if (e.key !== "Enter" && e.key !== " ") return;
      var tr = e.target.closest(".tbl-row");
      if (!tr) return;
      e.preventDefault();
      toggleRow(tr);
    });

    ["base", "key", "model"].forEach(function (k) {
      $(k).addEventListener("input", function () { setErr(k + "Err", "", k); });
    });

    window.addEventListener("offline", function () { $("offlineBanner").hidden = false; });
    window.addEventListener("online", function () {
      $("offlineBanner").hidden = true;
      health().catch(function () {});
    });
  }

  function boot() {
    applyTheme(themeMode());
    bind();
    health().then(function (d) {
      loadConfig();
      checkUpdate();
      return d;
    }).catch(function () {
      setTimeout(function () { health().catch(function () {}); }, 2500);
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
