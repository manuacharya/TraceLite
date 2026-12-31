(() => {
  "use strict";

  const SERVICE_META = {
    "api-gateway": {
      color: "#2563eb",
      bg: "#dbeafe",
      icon: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9"><circle cx="12" cy="12" r="9"></circle><path d="M3 12h18"></path><path d="M12 3a14 14 0 0 1 0 18"></path><path d="M12 3a14 14 0 0 0 0 18"></path></svg>`,
    },
    "auth-service": {
      color: "#4338ca",
      bg: "#e0e7ff",
      icon: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"></path></svg>`,
    },
    "order-service": {
      color: "#b45309",
      bg: "#fef3c7",
      icon: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9"><path d="m7.5 4.27 9 5.15"></path><path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"></path><path d="m3.3 7 8.7 5 8.7-5"></path><path d="M12 22V12"></path></svg>`,
    },
    "payment-service": {
      color: "#047857",
      bg: "#dcfce7",
      icon: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9"><rect x="2" y="5" width="20" height="14" rx="2"></rect><line x1="2" y1="10" x2="22" y2="10"></line></svg>`,
    },
  };

  const FALLBACK_STYLES = [
    { color: "#1d4ed8", bg: "#dbeafe" },
    { color: "#0f766e", bg: "#ccfbf1" },
    { color: "#6d28d9", bg: "#ede9fe" },
    { color: "#b45309", bg: "#fef3c7" },
    { color: "#be123c", bg: "#ffe4e6" },
  ];

  const GENERIC_ICON = `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9"><rect x="3" y="4" width="18" height="6" rx="1.5"></rect><rect x="3" y="14" width="18" height="6" rx="1.5"></rect></svg>`;

  const VIEW_HEADERS = {
    overview: { crumb: "Command Centre", title: "Command Centre", sub: "Live distributed traces, service health, and correlated logs." },
    traces: { crumb: "Trace Explorer", title: "Trace Explorer", sub: "Filter traces, inspect span waterfalls, and read correlated logs." },
    logs: { crumb: "Log Stream", title: "Log Stream", sub: "Search structured JSON logs and jump directly into related traces." },
    metrics: { crumb: "Service Metrics", title: "Service Metrics", sub: "Request throughput, error rates, and P50 / P95 / P99 latency percentiles." },
  };

  const state = {
    activeView: "overview",
    windowMinutes: 60,
    errorTraceCount: 0,
    selectedTraceId: null,
    selectedSpanId: null,
    currentTraceDetail: null,
    autoRefreshTimer: null,
    toastTimer: null,
    isGenerating: false,
  };

  const el = (id) => document.getElementById(id);

  function escapeHtml(val) {
    return String(val ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function serviceStyle(name) {
    if (SERVICE_META[name]) return SERVICE_META[name];
    let hash = 0;
    for (let i = 0; i < name.length; i += 1) hash = (hash * 31 + name.charCodeAt(i)) >>> 0;
    const f = FALLBACK_STYLES[hash % FALLBACK_STYLES.length];
    return { color: f.color, bg: f.bg, icon: GENERIC_ICON };
  }

  function fmtMs(val) {
    const n = Number(val);
    if (!Number.isFinite(n)) return "—";
    if (n >= 1000) return `${(n / 1000).toFixed(2)} s`;
    return `${n.toFixed(n < 10 ? 1 : 0)} ms`;
  }

  function fmtClock(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    const p = (n) => String(n).padStart(2, "0");
    return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
  }

  function fmtClockMs(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    const p = (n, w = 2) => String(n).padStart(w, "0");
    return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}.${p(d.getMilliseconds(), 3)}`;
  }

  const statusPill = (s) => `<span class="status-pill ${s === "ERROR" ? "pill-error" : "pill-ok"}">${s === "ERROR" ? "Error" : "OK"}</span>`;

  function levelPill(level) {
    const u = String(level || "INFO").toUpperCase();
    const cls = u === "ERROR" ? "pill-error" : u === "WARN" ? "pill-warn" : u === "DEBUG" ? "pill-debug" : "pill-info";
    return `<span class="status-pill ${cls}">${escapeHtml(u)}</span>`;
  }

  function serviceChip(name) {
    const st = serviceStyle(name);
    return `<span class="service-chip"><i class="svc-dot" style="background:${st.color}"></i>${escapeHtml(name)}</span>`;
  }

  function windowLabel(mins) {
    if (mins < 60) return `Last ${mins}m`;
    if (mins < 1440) return `Last ${mins / 60}h`;
    return `Last ${mins / 1440}d`;
  }

  function showError(msg) {
    const banner = el("global-error");
    banner.textContent = msg || "";
    banner.classList.toggle("hidden", !msg);
  }

  function showToast(msg) {
    const banner = el("global-toast");
    if (state.toastTimer) clearTimeout(state.toastTimer);
    banner.textContent = msg || "";
    banner.classList.toggle("hidden", !msg);
    if (msg) {
      state.toastTimer = setTimeout(() => {
        banner.classList.add("hidden");
        banner.textContent = "";
      }, 3800);
    }
  }

  async function apiRequest(path, options = {}) {
    const res = await fetch(path, options);
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        if (body.detail) detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      } catch (_) {}
      throw new Error(detail);
    }
    return res.json();
  }

  const apiGet = (path) => apiRequest(path);

  function syncServiceDropdowns(names) {
    ["trace-service-filter", "log-service-filter"].forEach((id) => {
      const select = el(id);
      const current = select.value;
      const merged = Array.from(new Set([...names, ...(current ? [current] : [])])).sort();
      select.innerHTML = `<option value="">All services</option>` + merged.map((s) => `<option value="${escapeHtml(s)}">${escapeHtml(s)}</option>`).join("");
      select.value = current;
    });
  }

  function updateErrorShortcut(count) {
    state.errorTraceCount = count;
    el("header-error-count").textContent = count >= 200 ? "200+" : String(count);
    el("header-error-pill").classList.toggle("has-errors", count > 0);
    el("activity-review-label").textContent = count > 0 ? `Inspect error traces (${count}) →` : "Browse all traces →";
  }

  async function triggerDemoTraffic() {
    if (state.isGenerating) return;
    const btn = el("generate-traffic-btn");
    const label = el("generate-traffic-label");
    state.isGenerating = true;
    btn.disabled = true;
    label.textContent = "Generating…";
    showError("");

    try {
      const data = await apiRequest("/api/v1/demo/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ traces: 10, window_minutes: 10, error_rate: 0.2, slow_rate: 0.2 }),
      });
      await refreshActive();
      showToast(
        `Generated ${data.traces_created} traces (ok=${data.ok_traces}, slow=${data.slow_traces}, error=${data.error_traces}) — ingested ${data.ingested_spans} spans and ${data.ingested_logs} logs.`
      );
    } catch (err) {
      showError(`Traffic generation failed: ${err.message}`);
    } finally {
      state.isGenerating = false;
      btn.disabled = false;
      label.textContent = "Generate traffic";
    }
  }

  function drawTopologyPaths() {
    const canvas = el("topo-canvas");
    const svg = el("topo-svg");
    const cards = Array.from(canvas.querySelectorAll(".topo-service-card"));
    const rect = canvas.getBoundingClientRect();
    if (!rect.width || !rect.height || !cards.length) {
      svg.innerHTML = "";
      return;
    }

    svg.setAttribute("viewBox", `0 0 ${rect.width} ${rect.height}`);
    const lr = el("topo-left-node").getBoundingClientRect();
    const rr = el("topo-right-node").getBoundingClientRect();
    const lx = lr.right - rect.left;
    const ly = lr.top + lr.height / 2 - rect.top;
    const rx = rr.left - rect.left;
    const ry = rr.top + rr.height / 2 - rect.top;

    const parts = [];
    cards.forEach((card) => {
      const cr = card.getBoundingClientRect();
      const cx1 = cr.left - rect.left;
      const cx2 = cr.right - rect.left;
      const cy = cr.top + cr.height / 2 - rect.top;
      const hasErr = card.dataset.hasError === "true";
      const stroke = hasErr ? "#fb7185" : "#64748b";
      const dotFill = hasErr ? "#fda4af" : "#93c5fd";
      const m1 = lx + (cx1 - lx) * 0.55;
      const m2 = cx2 + (rx - cx2) * 0.45;

      parts.push(`<path d="M ${lx.toFixed(1)} ${ly.toFixed(1)} C ${m1.toFixed(1)} ${ly.toFixed(1)}, ${m1.toFixed(1)} ${cy.toFixed(1)}, ${cx1.toFixed(1)} ${cy.toFixed(1)}" fill="none" stroke="${stroke}" stroke-opacity="0.72" stroke-width="1.5" />`);
      parts.push(`<path d="M ${cx2.toFixed(1)} ${cy.toFixed(1)} C ${m2.toFixed(1)} ${cy.toFixed(1)}, ${m2.toFixed(1)} ${ry.toFixed(1)}, ${rx.toFixed(1)} ${ry.toFixed(1)}" fill="none" stroke="${stroke}" stroke-opacity="0.72" stroke-width="1.5" />`);
      parts.push(`<circle cx="${cx1.toFixed(1)}" cy="${cy.toFixed(1)}" r="2.8" fill="${dotFill}" />`);
      parts.push(`<circle cx="${cx2.toFixed(1)}" cy="${cy.toFixed(1)}" r="2.8" fill="${dotFill}" />`);
    });
    svg.innerHTML = parts.join("");
  }

  function renderTopology(rows) {
    const col = el("topo-services-col");
    const totalSpans = rows.reduce((a, r) => a + r.request_count, 0);
    const totalErrors = rows.reduce((a, r) => a + r.error_count, 0);
    const healthyPct = totalSpans ? ((totalSpans - totalErrors) * 100) / totalSpans : 100;
    const ratePerMin = totalSpans / Math.max(state.windowMinutes, 1);

    const gateway = rows.find((r) => r.service_name === "api-gateway");
    const displayServices = gateway && rows.length > 1 ? rows.filter((r) => r.service_name !== "api-gateway") : rows;

    el("topo-left-sub").textContent = gateway ? `${gateway.request_count} root req` : `${totalSpans} spans`;
    el("topo-right-sub").textContent = rows.length ? `${healthyPct.toFixed(healthyPct === 100 ? 0 : 1)}% ok` : "No data";
    el("topo-throughput").textContent = `${ratePerMin < 10 ? ratePerMin.toFixed(1) : Math.round(ratePerMin)} spans/min`;
    el("topo-window-label").textContent = `Window: ${windowLabel(state.windowMinutes)}`;

    const healthCircle = el("topo-right-node");
    healthCircle.classList.remove("warn", "err");
    if (rows.length && healthyPct < 85) healthCircle.classList.add("err");
    else if (rows.length && totalErrors > 0) healthCircle.classList.add("warn");

    if (!displayServices.length) {
      col.innerHTML = `<div class="topo-empty"><span>No spans in this window.</span><button type="button" class="btn btn-primary btn-xs" id="topo-generate-btn">Generate sample traffic</button></div>`;
      el("topo-svg").innerHTML = "";
      el("topo-generate-btn")?.addEventListener("click", triggerDemoTraffic);
      return;
    }

    col.innerHTML = displayServices.slice(0, 5).map((s) => {
      const st = serviceStyle(s.service_name);
      const errPart = s.error_count > 0 ? ` · ${s.error_count} err` : "";
      return `
        <button type="button" class="topo-service-card" data-service="${escapeHtml(s.service_name)}" data-has-error="${s.error_count > 0}">
          <span class="topo-svc-icon" style="background:${st.bg};color:${st.color}">${st.icon}</span>
          <span class="topo-svc-body">
            <div class="topo-svc-name">${escapeHtml(s.service_name)}</div>
            <div class="topo-svc-meta mono">${s.request_count} spans${errPart} · P95 ${fmtMs(s.p95_ms)}</div>
          </span>
          <span class="topo-svc-chev">›</span>
        </button>`;
    }).join("");

    col.querySelectorAll(".topo-service-card").forEach((card) => {
      card.addEventListener("click", () => openTracesFor({ service: card.dataset.service, status: "" }));
    });
    requestAnimationFrame(drawTopologyPaths);
  }

  function renderMetricsTable(rows) {
    el("metrics-count").textContent = String(rows.length);
    const tbody = el("metrics-tbody");
    if (!rows.length) {
      tbody.innerHTML = `<tr><td colspan="9" class="empty-cell">No span metrics in this time window. Click <strong>Generate traffic</strong> to populate sample data.</td></tr>`;
      return;
    }
    const scaleMax = Math.max(...rows.map((r) => r.p99_ms), 1);
    tbody.innerHTML = rows.map((r) => {
      const w50 = Math.max(2, (r.p50_ms / scaleMax) * 100);
      const w95 = Math.max(w50, (r.p95_ms / scaleMax) * 100);
      const w99 = Math.max(w95, (r.p99_ms / scaleMax) * 100);
      const errCls = r.error_rate_pct >= 15 ? "text-error" : r.error_rate_pct > 0 ? "text-warn" : "";
      return `
        <tr class="clickable-row" data-service="${escapeHtml(r.service_name)}">
          <td>${serviceChip(r.service_name)}</td>
          <td class="num">${r.request_count.toLocaleString()}</td>
          <td class="num ${r.error_count > 0 ? "text-error" : ""}">${r.error_count.toLocaleString()}</td>
          <td class="num ${errCls}">${r.error_rate_pct.toFixed(2)}%</td>
          <td class="num">${fmtMs(r.p50_ms)}</td>
          <td class="num">${fmtMs(r.p95_ms)}</td>
          <td class="num">${fmtMs(r.p99_ms)}</td>
          <td class="dist-col"><div class="latency-track" title="P50 ${fmtMs(r.p50_ms)} · P95 ${fmtMs(r.p95_ms)} · P99 ${fmtMs(r.p99_ms)}">
            <span class="latency-seg p99" style="width:${w99.toFixed(1)}%"></span>
            <span class="latency-seg p95" style="width:${w95.toFixed(1)}%"></span>
            <span class="latency-seg p50" style="width:${w50.toFixed(1)}%"></span>
          </div></td>
          <td class="col-chev">›</td>
        </tr>`;
    }).join("");
    tbody.querySelectorAll("tr[data-service]").forEach((row) => {
      row.addEventListener("click", () => openTracesFor({ service: row.dataset.service, status: "" }));
    });
  }

  async function loadHealth() {
    const dot = el("engine-dot");
    const status = el("engine-status");
    try {
      const data = await apiGet("/health");
      el("app-version").textContent = `v${data.version}`;
      dot.className = "engine-dot ok";
      status.textContent = "Connected";
    } catch (err) {
      dot.className = "engine-dot err";
      status.textContent = "Unreachable";
      showError(`Health check failed: ${err.message}`);
    }
  }

  async function loadMetrics() {
    const rows = await apiGet(`/api/v1/metrics/services?since_minutes=${state.windowMinutes}`);
    syncServiceDropdowns(rows.map((r) => r.service_name));
    const totalSpans = rows.reduce((a, r) => a + r.request_count, 0);
    const totalErrors = rows.reduce((a, r) => a + r.error_count, 0);
    const healthyPct = totalSpans ? ((totalSpans - totalErrors) * 100) / totalSpans : 100;
    const peakP95 = rows.reduce((best, r) => (!best || r.p95_ms > best.p95_ms ? r : best), null);

    el("kpi-spans").textContent = totalSpans.toLocaleString();
    el("kpi-services").textContent = String(rows.length);
    el("kpi-healthy-rate").textContent = totalSpans ? `${healthyPct.toFixed(1)}%` : "—";
    el("kpi-errors").textContent = totalErrors.toLocaleString();
    el("kpi-p95").textContent = peakP95 ? fmtMs(peakP95.p95_ms) : "—";
    el("kpi-p95-label").textContent = peakP95 ? `Peak P95 (${peakP95.service_name})` : "Peak P95";

    renderTopology(rows);
    renderMetricsTable(rows);
  }

  async function loadOverviewData() {
    const [recentTraces, recentLogs, errTraces] = await Promise.all([
      apiGet(`/api/v1/traces?since_minutes=${state.windowMinutes}&limit=8`),
      apiGet(`/api/v1/logs?since_minutes=${state.windowMinutes}&limit=6`),
      apiGet(`/api/v1/traces?since_minutes=${state.windowMinutes}&status=ERROR&limit=200`),
    ]);
    updateErrorShortcut(errTraces.length);

    const feed = el("activity-feed");
    if (!recentLogs.length) {
      feed.innerHTML = `<div class="empty-state">No recent log events.</div>`;
    } else {
      feed.innerHTML = recentLogs.map((log) => {
        const dotCls = log.level === "ERROR" ? "error" : log.level === "WARN" ? "warn" : log.level === "DEBUG" ? "debug" : "";
        return `
          <div class="activity-item" data-trace-id="${escapeHtml(log.trace_id || "")}">
            <span class="act-dot ${dotCls}"></span>
            <div class="act-body">
              <div class="act-top"><span class="act-svc">${escapeHtml(log.service_name)}</span><span class="act-time">${fmtClock(log.timestamp)}</span></div>
              <div class="act-msg" title="${escapeHtml(log.message)}">${escapeHtml(log.message)}</div>
            </div>
          </div>`;
      }).join("");
      feed.querySelectorAll(".activity-item").forEach((item) => {
        item.addEventListener("click", () => {
          if (item.dataset.traceId) {
            switchView("traces");
            selectTrace(item.dataset.traceId).catch((err) => showError(err.message));
          } else {
            switchView("logs");
            loadLogs().catch((err) => showError(err.message));
          }
        });
      });
    }

    const tbody = el("recent-traces-tbody");
    if (!recentTraces.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="empty-cell">No traces recorded in this window. Click <strong>Generate traffic</strong> above to start seeing live traces.</td></tr>`;
    } else {
      tbody.innerHTML = recentTraces.map((t) => {
        const st = serviceStyle(t.root_service);
        return `
          <tr class="clickable-row" data-trace-id="${escapeHtml(t.trace_id)}">
            <td><div class="op-cell"><span class="op-icon" style="background:${st.bg};color:${st.color}">${st.icon}</span><span class="mono">${escapeHtml(t.root_operation)}</span></div></td>
            <td class="mono text-muted">${escapeHtml(t.trace_id)}</td>
            <td>${serviceChip(t.root_service)}</td>
            <td>${statusPill(t.status)}</td>
            <td class="mono text-muted">${fmtClock(t.start_time)}</td>
            <td class="num">${fmtMs(t.total_duration_ms)}</td>
            <td class="col-chev">›</td>
          </tr>`;
      }).join("");
      tbody.querySelectorAll("tr[data-trace-id]").forEach((row) => {
        row.addEventListener("click", () => {
          switchView("traces");
          selectTrace(row.dataset.traceId).catch((err) => showError(err.message));
        });
      });
    }
  }

  async function loadTraces() {
    const params = new URLSearchParams({ since_minutes: String(state.windowMinutes), limit: el("trace-limit").value });
    const svc = el("trace-service-filter").value;
    const status = el("trace-status-filter").value;
    const minDur = el("trace-min-duration").value.trim();
    if (svc) params.set("service", svc);
    if (status) params.set("status", status);
    if (minDur !== "" && Number(minDur) >= 0) params.set("min_duration_ms", minDur);

    const traces = await apiGet(`/api/v1/traces?${params.toString()}`);
    el("trace-count").textContent = String(traces.length);
    const list = el("trace-list");
    if (!traces.length) {
      list.innerHTML = `<div class="empty-state">No traces match the current filters.</div>`;
      return;
    }

    list.innerHTML = traces.map((t) => `
      <div class="trace-item ${t.trace_id === state.selectedTraceId ? "selected" : ""}" data-trace-id="${escapeHtml(t.trace_id)}">
        <div class="trace-item-top"><span class="trace-op" title="${escapeHtml(t.root_operation)}">${escapeHtml(t.root_operation)}</span><span class="trace-dur">${fmtMs(t.total_duration_ms)}</span></div>
        <div class="trace-item-mid">${serviceChip(t.root_service)}${statusPill(t.status)}</div>
        <div class="trace-item-bot"><span>${escapeHtml(t.trace_id)}</span><span>${t.span_count} spans · ${fmtClock(t.start_time)}</span></div>
      </div>`).join("");

    list.querySelectorAll(".trace-item").forEach((item) => {
      item.addEventListener("click", () => selectTrace(item.dataset.traceId).catch((err) => showError(err.message)));
    });
    if (!state.selectedTraceId || !traces.some((t) => t.trace_id === state.selectedTraceId)) {
      await selectTrace(traces[0].trace_id);
    }
  }

  function buildSpanTree(spans) {
    const byId = new Map();
    spans.forEach((s) => byId.set(s.span_id, { span: s, children: [] }));
    const roots = [];
    spans.forEach((s) => {
      const node = byId.get(s.span_id);
      if (s.parent_span_id && byId.has(s.parent_span_id)) byId.get(s.parent_span_id).children.push(node);
      else roots.push(node);
    });
    const sortNodes = (nodes) => {
      nodes.sort((a, b) => new Date(a.span.start_time) - new Date(b.span.start_time));
      nodes.forEach((n) => sortNodes(n.children));
    };
    sortNodes(roots);
    const ordered = [];
    const visited = new Set();
    const walk = (node, depth) => {
      if (visited.has(node.span.span_id)) return;
      visited.add(node.span.span_id);
      ordered.push({ span: node.span, depth });
      node.children.forEach((c) => walk(c, depth + 1));
    };
    roots.forEach((r) => walk(r, 0));
    return ordered;
  }

  function renderTraceDetail(detail) {
    el("trace-detail-empty").classList.add("hidden");
    el("trace-detail-content").classList.remove("hidden");
    const errCount = detail.spans.filter((s) => s.status === "ERROR").length;
    el("detail-trace-id").textContent = detail.trace_id;
    const badge = el("detail-status-badge");
    badge.className = `status-pill ${errCount > 0 ? "pill-error" : "pill-ok"}`;
    badge.textContent = errCount > 0 ? `Error (${errCount})` : "OK";
    el("detail-meta").textContent = `${detail.spans.length} span${detail.spans.length === 1 ? "" : "s"} · ${detail.logs.length} correlated log${detail.logs.length === 1 ? "" : "s"} · Started ${detail.start_time ? fmtClockMs(detail.start_time) : "—"}`;
    el("detail-duration").textContent = fmtMs(detail.total_duration_ms);

    const wf = el("waterfall-container");
    if (!detail.spans.length) {
      wf.innerHTML = `<div class="empty-state">No spans found for this trace ID (logs only).</div>`;
    } else {
      const startMs = detail.start_time ? new Date(detail.start_time).getTime() : Math.min(...detail.spans.map((s) => new Date(s.start_time).getTime()));
      const totalMs = Math.max(detail.total_duration_ms || 0, 0.1);
      const ticks = [0, 0.25, 0.5, 0.75, 1].map((p) => `<span>${fmtMs(totalMs * p)}</span>`).join("");
      wf.innerHTML = `<div class="wf-ruler"><div>Service / Operation</div><div class="wf-ticks">${ticks}</div></div>` + buildSpanTree(detail.spans).map(({ span, depth }) => {
        const offsetMs = Math.max(0, new Date(span.start_time).getTime() - startMs);
        const leftPct = Math.min(99.2, (offsetMs / totalMs) * 100);
        const widthPct = Math.max(0.8, Math.min(100 - leftPct, (span.duration_ms / totalMs) * 100));
        const st = serviceStyle(span.service_name);
        const isErr = span.status === "ERROR";
        const barText = fmtMs(span.duration_ms);
        const outsideStyle = leftPct > 72 ? `right: calc(${(100 - leftPct).toFixed(2)}% + 6px);` : `left: calc(${(leftPct + widthPct).toFixed(2)}% + 6px);`;
        const branch = depth > 0 ? `<span class="wf-branch" style="padding-left:${Math.min(depth * 14, 70)}px">└</span>` : "";
        return `
          <div class="wf-row ${span.span_id === state.selectedSpanId ? "selected-span" : ""}" data-span-id="${escapeHtml(span.span_id)}">
            <div class="wf-label">${branch}<div class="wf-op-wrap">
              <div class="wf-svc-line"><i class="svc-dot" style="background:${st.color}"></i><span>${escapeHtml(span.service_name)}</span>${isErr ? `<span class="wf-err-tag">ERR</span>` : ""}</div>
              <div class="wf-op-name" title="${escapeHtml(span.operation_name)}">${escapeHtml(span.operation_name)}</div>
            </div></div>
            <div class="wf-track" title="${escapeHtml(span.operation_name)} · +${fmtMs(offsetMs)} · ${barText}">
              <div class="wf-bar ${isErr ? "is-error" : ""}" style="left:${leftPct.toFixed(2)}%; width:${widthPct.toFixed(2)}%; background:${st.color};"></div>
              ${widthPct >= 18 ? `<span class="wf-bar-label inside" style="left:${(leftPct + 0.8).toFixed(2)}%">${barText}</span>` : `<span class="wf-bar-label outside" style="${outsideStyle}">${barText}</span>`}
            </div>
          </div>`;
      }).join("");
      wf.querySelectorAll(".wf-row").forEach((row) => {
        row.addEventListener("click", () => {
          state.selectedSpanId = state.selectedSpanId === row.dataset.spanId ? null : row.dataset.spanId;
          renderTraceDetail(state.currentTraceDetail);
        });
      });
    }

    const box = el("span-inspector");
    const selSpan = detail.spans.find((s) => s.span_id === state.selectedSpanId);
    if (!selSpan) {
      box.classList.add("hidden");
    } else {
      box.classList.remove("hidden");
      el("inspector-title").textContent = `${selSpan.service_name} :: ${selSpan.operation_name}`;
      el("inspector-meta").innerHTML = `
        <div class="inspector-kv"><span>Span ID</span><code>${escapeHtml(selSpan.span_id)}</code></div>
        <div class="inspector-kv"><span>Parent</span><code>${escapeHtml(selSpan.parent_span_id || "root")}</code></div>
        <div class="inspector-kv"><span>Status</span>${statusPill(selSpan.status)}</div>
        <div class="inspector-kv"><span>Duration</span><code>${fmtMs(selSpan.duration_ms)}</code></div>
        <div class="inspector-kv"><span>Start Time</span><code>${escapeHtml(selSpan.start_time)}</code></div>`;
      el("inspector-attrs").textContent = JSON.stringify(selSpan.attributes || {}, null, 2);
    }

    el("correlated-log-count").textContent = String(detail.logs.length);
    el("correlated-filter-hint").textContent = state.selectedSpanId ? `Highlighting span ${state.selectedSpanId}` : "";
    const corr = el("correlated-logs");
    corr.innerHTML = detail.logs.length ? detail.logs.map((log) => {
      const cls = state.selectedSpanId ? (log.span_id === state.selectedSpanId ? "highlight" : "dimmed") : "";
      return `
        <div class="corr-log-item ${cls}">
          <div class="corr-log-top"><span class="mono hint" title="${escapeHtml(log.timestamp)}">${fmtClockMs(log.timestamp)}</span>${levelPill(log.level)}${serviceChip(log.service_name)}${log.span_id ? `<span class="mono hint">span: ${escapeHtml(log.span_id)}</span>` : ""}</div>
          <div class="corr-log-msg">${escapeHtml(log.message)}</div>
        </div>`;
    }).join("") : `<div class="empty-state">No correlated logs for this trace.</div>`;
  }

  async function selectTrace(traceId) {
    state.selectedTraceId = traceId;
    state.selectedSpanId = null;
    document.querySelectorAll(".trace-item").forEach((item) => item.classList.toggle("selected", item.dataset.traceId === traceId));
    const detail = await apiGet(`/api/v1/traces/${encodeURIComponent(traceId)}`);
    state.currentTraceDetail = detail;
    renderTraceDetail(detail);
  }

  async function loadLogs() {
    const params = new URLSearchParams({ since_minutes: String(state.windowMinutes), limit: el("log-limit").value });
    const svc = el("log-service-filter").value;
    const level = el("log-level-filter").value;
    const traceId = el("log-trace-filter").value.trim();
    const q = el("log-query-input").value.trim();
    if (svc) params.set("service", svc);
    if (level) params.set("level", level);
    if (traceId) params.set("trace_id", traceId);
    if (q) params.set("q", q);

    const logs = await apiGet(`/api/v1/logs?${params.toString()}`);
    el("log-count").textContent = String(logs.length);
    const tbody = el("logs-tbody");
    if (!logs.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="empty-cell">No logs match the current filters.</td></tr>`;
      return;
    }
    tbody.innerHTML = logs.map((log, idx) => {
      const hasAttrs = log.attributes && Object.keys(log.attributes).length > 0;
      const attrsBtn = hasAttrs ? `<button type="button" class="log-attrs-toggle" data-target="log-attrs-${idx}">{…}</button>` : "";
      const traceCell = log.trace_id ? `<button type="button" class="trace-link" data-open-trace="${escapeHtml(log.trace_id)}">${escapeHtml(log.trace_id)}</button>` : `<span class="text-muted">—</span>`;
      return `<tr><td class="mono text-muted" title="${escapeHtml(log.timestamp)}">${fmtClockMs(log.timestamp)}</td><td>${levelPill(log.level)}</td><td>${serviceChip(log.service_name)}</td><td class="log-msg-cell">${escapeHtml(log.message)}${attrsBtn}</td><td>${traceCell}</td></tr>` +
        (hasAttrs ? `<tr id="log-attrs-${idx}" class="log-attrs-row hidden"><td colspan="5"><pre class="code-box">${escapeHtml(JSON.stringify(log.attributes, null, 2))}</pre></td></tr>` : "");
    }).join("");
    tbody.querySelectorAll(".log-attrs-toggle").forEach((btn) => btn.addEventListener("click", () => el(btn.dataset.target).classList.toggle("hidden")));
    tbody.querySelectorAll(".trace-link").forEach((btn) => btn.addEventListener("click", () => {
      switchView("traces");
      selectTrace(btn.dataset.openTrace).catch((err) => showError(err.message));
    }));
  }

  function switchView(view) {
    state.activeView = view;
    document.querySelectorAll(".nav-item").forEach((btn) => btn.classList.toggle("active", btn.dataset.view === view));
    document.querySelectorAll(".view-panel").forEach((panel) => panel.classList.toggle("active", panel.id === `view-${view}`));
    const meta = VIEW_HEADERS[view] || VIEW_HEADERS.overview;
    el("crumb-title").textContent = meta.crumb;
    el("page-title").textContent = meta.title;
    el("page-subtitle").textContent = meta.sub;
    if (view === "overview") requestAnimationFrame(drawTopologyPaths);
  }

  function openTracesFor({ service = "", status = "" }) {
    el("trace-service-filter").value = service;
    el("trace-status-filter").value = status;
    el("trace-min-duration").value = "";
    state.selectedTraceId = null;
    switchView("traces");
    loadTraces().catch((err) => showError(err.message));
  }

  async function refreshActive() {
    showError("");
    await loadHealth();
    const tasks = [loadMetrics(), loadOverviewData()];
    if (state.activeView === "traces") tasks.push(loadTraces());
    if (state.activeView === "logs") tasks.push(loadLogs());
    await Promise.all(tasks);
    el("last-updated").textContent = `Updated ${fmtClock(new Date().toISOString())}`;
  }

  function bindEvents() {
    document.querySelectorAll(".nav-item").forEach((btn) => btn.addEventListener("click", () => {
      const view = btn.dataset.view;
      switchView(view);
      if (view === "traces") loadTraces().catch((err) => showError(err.message));
      if (view === "logs") loadLogs().catch((err) => showError(err.message));
      if (view === "metrics") loadMetrics().catch((err) => showError(err.message));
    }));
    el("sidebar-toggle").addEventListener("click", () => {
      el("app-shell").classList.toggle("sidebar-collapsed");
      setTimeout(drawTopologyPaths, 180);
    });
    el("window-select").addEventListener("change", (e) => {
      state.windowMinutes = Number(e.target.value) || 60;
      refreshActive().catch((err) => showError(err.message));
    });
    el("refresh-btn").addEventListener("click", () => refreshActive().catch((err) => showError(err.message)));
    el("generate-traffic-btn").addEventListener("click", triggerDemoTraffic);
    el("auto-refresh-btn").addEventListener("click", () => {
      const btn = el("auto-refresh-btn");
      if (state.autoRefreshTimer) {
        clearInterval(state.autoRefreshTimer);
        state.autoRefreshTimer = null;
        btn.classList.remove("active-toggle");
        btn.setAttribute("aria-pressed", "false");
        btn.querySelector("span:last-child").textContent = "Auto: Off";
      } else {
        state.autoRefreshTimer = setInterval(() => refreshActive().catch((err) => showError(err.message)), 10000);
        btn.classList.add("active-toggle");
        btn.setAttribute("aria-pressed", "true");
        btn.querySelector("span:last-child").textContent = "Auto: 10s";
      }
    });
    el("header-error-pill").addEventListener("click", () => openTracesFor({ service: "", status: "ERROR" }));
    el("topo-open-traces").addEventListener("click", () => openTracesFor({ service: "", status: "" }));
    el("overview-view-traces").addEventListener("click", () => openTracesFor({ service: "", status: "" }));
    el("activity-review-link").addEventListener("click", () => openTracesFor({ service: "", status: state.errorTraceCount > 0 ? "ERROR" : "" }));
    el("trace-filter-form").addEventListener("submit", (e) => {
      e.preventDefault();
      state.selectedTraceId = null;
      loadTraces().catch((err) => showError(err.message));
    });
    el("trace-reset-btn").addEventListener("click", () => {
      el("trace-service-filter").value = "";
      el("trace-status-filter").value = "";
      el("trace-min-duration").value = "";
      el("trace-limit").value = "50";
      state.selectedTraceId = null;
      loadTraces().catch((err) => showError(err.message));
    });
    el("log-filter-form").addEventListener("submit", (e) => {
      e.preventDefault();
      loadLogs().catch((err) => showError(err.message));
    });
    el("log-reset-btn").addEventListener("click", () => {
      el("log-service-filter").value = "";
      el("log-level-filter").value = "";
      el("log-trace-filter").value = "";
      el("log-query-input").value = "";
      el("log-limit").value = "100";
      loadLogs().catch((err) => showError(err.message));
    });
    el("clear-span-btn").addEventListener("click", () => {
      state.selectedSpanId = null;
      if (state.currentTraceDetail) renderTraceDetail(state.currentTraceDetail);
    });
    el("copy-trace-id-btn").addEventListener("click", async () => {
      if (!state.selectedTraceId) return;
      const btn = el("copy-trace-id-btn");
      try {
        await navigator.clipboard.writeText(state.selectedTraceId);
        btn.textContent = "Copied!";
      } catch (_) {
        btn.textContent = "Failed";
      }
      setTimeout(() => { btn.textContent = "Copy"; }, 1200);
    });
    window.addEventListener("resize", () => {
      if (state.activeView === "overview") drawTopologyPaths();
    });
  }

  bindEvents();
  refreshActive().catch((err) => showError(err.message));
})();
