const VAPID_PUBLIC_KEY = window.__VAPID_PUBLIC_KEY__;
let lastChartState = null;

// ── Helpers ───────────────────────────────────────────────────────────────────
function localDateStr(d = new Date()) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function formatUtcTimestamp(ts) {
  if (!ts) return "";
  const normalized = ts.includes("T") ? ts : ts.replace(" ", "T");
  const d = new Date(normalized.endsWith("Z") ? normalized : normalized + "Z");
  return Number.isNaN(d.getTime()) ? ts : d.toLocaleString();
}

function setChartMsg(msg, isError = false) {
  const el = document.getElementById("chart-msg");
  if (!el) return;
  if (!msg) {
    el.textContent = "";
    el.style.display = "none";
    return;
  }
  el.textContent = msg;
  el.style.color = isError ? "#ef4444" : "var(--text-2)";
  el.style.display = "block";
}

function setSubStatus(msg, isError = false) {
  const el = document.getElementById("sub-status");
  if (!el) return;
  el.textContent = msg;
  el.style.color = isError ? "#ef4444" : "var(--positive)";
}

async function readErrorDetail(res, fallback) {
  try {
    const body = await res.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail) && body.detail[0]?.msg) return body.detail[0].msg;
  } catch (e) {}
  return `${fallback} (HTTP ${res.status})`;
}

// ── Service Worker ────────────────────────────────────────────────────────────
async function registerSW() {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
    console.warn("Push not supported");
    return null;
  }
  const reg = await navigator.serviceWorker.register("/sw.js");
  await navigator.serviceWorker.ready;
  return reg;
}

function urlBase64ToUint8Array(base64String) {
  const padding = "=".repeat((4 - base64String.length % 4) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(base64);
  return Uint8Array.from([...raw].map(c => c.charCodeAt(0)));
}

// ── Chart ─────────────────────────────────────────────────────────────────────
function renderPlot(state) {
  const { base, quote, dates, rates, currentRate } = state;
  const isDark = document.documentElement.dataset.theme !== "light";
  const gridColor = isDark ? "#2e3450" : "#e2e8f0";
  const axisColor = isDark ? "#64748b" : "#94a3b8";
  const fontColor = isDark ? "#94a3b8" : "#475569";

  Plotly.newPlot("chart", [{
    x: dates, y: rates, type: "scatter", mode: "lines",
    line: { color: "#4f6ef7", width: 1.8 },
    name: `${base}/${quote}`,
  }, {
    x: [dates[0], dates[dates.length - 1]],
    y: [currentRate, currentRate],
    type: "scatter", mode: "lines",
    line: { color: axisColor, width: 1, dash: "dot" },
    name: "Current",
  }], {
    margin: { t: 16, b: 40, l: 60, r: 24 },
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    font: { color: fontColor, size: 11 },
    xaxis: { showgrid: false, zeroline: false, color: axisColor },
    yaxis: { gridcolor: gridColor, zeroline: false, color: axisColor },
    legend: { orientation: "h", x: 0, y: 1.08, font: { size: 11 } },
  }, { responsive: true });
}

window.restyleChart = function () {
  if (lastChartState) renderPlot(lastChartState);
};

async function loadChart() {
  const base     = document.getElementById("base").value;
  const quote    = document.getElementById("quote").value;
  const start    = document.getElementById("start").value;
  const end      = document.getElementById("end").value || localDateStr();
  const source   = document.getElementById("source").value;
  const interval = document.getElementById("interval").value;

  if (!base || !quote) return;
  if (start && start > end) {
    setChartMsg("Start date must not be after end date.", true);
    return;
  }

  setChartMsg("Loading chart…");
  const qs = new URLSearchParams({ base, quote, start, end, source, interval });
  const res = await fetch(`/api/history?${qs.toString()}`);
  if (!res.ok) {
    const msg = await readErrorDetail(res, "History fetch failed");
    setChartMsg(msg, true);
    return;
  }
  const data = await res.json();
  if (!Array.isArray(data) || !data.length) {
    setChartMsg(`No data available for ${base}/${quote} in this date range.`);
    return;
  }

  const dates = data.map(d => d.date);
  const rates = data.map(d => d.rate);

  const rateQs = new URLSearchParams({ base, quote, source });
  const rateRes = await fetch(`/api/rate?${rateQs.toString()}`);
  let currentRate = rates[rates.length - 1];
  if (rateRes.ok) {
    const rateData = await rateRes.json();
    if (Number.isFinite(rateData.rate)) currentRate = rateData.rate;
  }

  document.getElementById("current-rate").textContent = currentRate.toFixed(4);
  document.getElementById("pair-label").textContent = `${base} / ${quote}`;
  setChartMsg("");

  lastChartState = { base, quote, dates, rates, currentRate };
  renderPlot(lastChartState);
}

// ── Subscribe ─────────────────────────────────────────────────────────────────
async function subscribe() {
  try {
    const target = parseFloat(document.getElementById("target-rate").value);
    if (!Number.isFinite(target) || target <= 0 || target > 1_000_000) {
      alert("Please enter a valid positive target rate.");
      return;
    }

    const base   = document.getElementById("base").value;
    const quote  = document.getElementById("quote").value;
    const dir    = document.getElementById("direction").value;
    const source = document.getElementById("source").value;
    if (base === quote) {
      alert("Base and quote currencies must be different.");
      return;
    }

    const confirmed = confirm(
      `Set alert:\n\n${base}/${quote} ${dir} ${target}\nSource: ${source}\n\nBrowser notification permission is required. Click OK to continue.`
    );
    if (!confirmed) return;

    const reg = await registerSW();
    if (!reg) { alert("Push notifications not supported in this browser (HTTPS required)."); return; }

    const permission = await Notification.requestPermission();
    if (permission !== "granted") { alert("Notification permission denied."); return; }

    const sub = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(VAPID_PUBLIC_KEY),
    });

    const keys = sub.toJSON().keys;
    const res = await fetch("/api/subscribe", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        endpoint: sub.endpoint,
        p256dh: keys.p256dh,
        auth: keys.auth,
        base, quote,
        direction: dir,
        target_rate: target,
        source,
      }),
    });

    if (!res.ok) {
      const msg = await readErrorDetail(res, "Failed to subscribe");
      setSubStatus(msg, true);
      return;
    }

    setSubStatus(`✓ Alert set: notify when ${base}/${quote} is ${dir} ${target}`);
    await loadMyAlerts();
  } catch (e) {
    console.error("Subscribe error:", e);
    setSubStatus("Failed to subscribe: " + e.message, true);
  }
}

// ── My Alerts ─────────────────────────────────────────────────────────────────
async function loadMyAlerts() {
  const list = document.getElementById("alerts-list");
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
    list.innerHTML = '<div id="alerts-empty">Push alerts require HTTPS</div>';
    return;
  }
  const reg = await navigator.serviceWorker.getRegistration("/sw.js");
  if (!reg) {
    list.innerHTML = '<div id="alerts-empty">No active alerts</div>';
    return;
  }
  const sub = await reg.pushManager.getSubscription();
  if (!sub) {
    list.innerHTML = '<div id="alerts-empty">No active alerts</div>';
    return;
  }
  const keys = sub.toJSON().keys;
  const res = await fetch("/api/my-alerts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ endpoint: sub.endpoint, p256dh: keys.p256dh, auth: keys.auth }),
  });
  if (!res.ok) {
    list.innerHTML = '<div id="alerts-empty">Failed to load alerts</div>';
    return;
  }
  const alerts = await res.json();
  if (!Array.isArray(alerts) || !alerts.length) {
    list.innerHTML = '<div id="alerts-empty">No active alerts</div>';
    return;
  }
  list.innerHTML = "";
  alerts.forEach(a => {
    const item = document.createElement("div");
    item.className = "alert-item";
    const info = document.createElement("div");
    info.className = "alert-item-info";
    const pair = document.createElement("div");
    pair.className = "alert-item-pair";
    pair.textContent = `${a.base}/${a.quote}`;
    const rule = document.createElement("div");
    rule.className = "alert-item-rule";
    rule.textContent = `${a.direction} ${a.target_rate} · ${a.source}`;
    info.appendChild(pair);
    info.appendChild(rule);
    if (a.last_notified_at) {
      const status = document.createElement("div");
      status.className = "alert-status-notified";
      status.textContent = `Notified: ${formatUtcTimestamp(a.last_notified_at)}`;
      info.appendChild(status);
    }
    const actions = document.createElement("div");
    actions.style.display = "flex";
    actions.style.gap = "4px";
    if (a.last_notified_at) {
      const reactivate = document.createElement("button");
      reactivate.className = "alert-reactivate";
      reactivate.title = "Reactivate alert";
      reactivate.textContent = "↺";
      reactivate.addEventListener("click", async () => {
        const r = await fetch(`/api/alerts/${encodeURIComponent(a.id)}/reactivate`, {
          method: "POST",
          headers: { "X-Push-Endpoint": sub.endpoint },
        });
        if (!r.ok) {
          setSubStatus(await readErrorDetail(r, "Failed to reactivate alert"), true);
          return;
        }
        await loadMyAlerts();
      });
      actions.appendChild(reactivate);
    }
    const del = document.createElement("button");
    del.className = "alert-delete";
    del.title = "Delete alert";
    del.textContent = "✕";
    del.addEventListener("click", async () => {
      if (!confirm(`Delete alert: ${a.base}/${a.quote} ${a.direction} ${a.target_rate}?`)) return;
      const r = await fetch(`/api/alerts/${encodeURIComponent(a.id)}`, {
        method: "DELETE",
        headers: { "X-Push-Endpoint": sub.endpoint },
      });
      if (!r.ok) {
        setSubStatus(await readErrorDetail(r, "Failed to delete alert"), true);
        return;
      }
      await loadMyAlerts();
    });
    actions.appendChild(del);
    item.appendChild(info);
    item.appendChild(actions);
    list.appendChild(item);
  });
}

// ── Init ──────────────────────────────────────────────────────────────────────
async function loadCurrencies(source, defaultBase = "USD", defaultQuote = "JPY") {
  let res = await fetch(`/api/currencies?source=${encodeURIComponent(source)}`);
  if (!res.ok && source !== "Yahoo Finance") {
    res = await fetch(`/api/currencies?source=Yahoo%20Finance`);
  }
  if (!res.ok) return;
  const currencies = await res.json();
  ["base", "quote"].forEach((id, i) => {
    const sel = document.getElementById(id);
    const def = i === 0 ? defaultBase : defaultQuote;
    sel.innerHTML = "";
    currencies.forEach(c => {
      const opt = document.createElement("option");
      opt.value = c.code;
      opt.textContent = `${c.flag} ${c.code} – ${c.name}`;
      if (c.code === def) opt.selected = true;
      sel.appendChild(opt);
    });
  });
}

function applyRange(rangeKey) {
  const end = new Date();
  const start = new Date(end);
  if (rangeKey === "1m") start.setMonth(start.getMonth() - 1);
  else if (rangeKey === "3m") start.setMonth(start.getMonth() - 3);
  else if (rangeKey === "6m") start.setMonth(start.getMonth() - 6);
  else if (rangeKey === "1y") start.setFullYear(start.getFullYear() - 1);
  else if (rangeKey === "ytd") { start.setMonth(0, 1); }
  document.getElementById("start").value = localDateStr(start);
  document.getElementById("end").value = localDateStr(end);
  loadChart();
}

(async () => {
  document.getElementById("load-btn").addEventListener("click", loadChart);
  document.getElementById("sub-btn").addEventListener("click", subscribe);
  document.getElementById("swap-btn")?.addEventListener("click", () => {
    const baseEl = document.getElementById("base");
    const quoteEl = document.getElementById("quote");
    const tmp = baseEl.value;
    baseEl.value = quoteEl.value;
    quoteEl.value = tmp;
    loadChart();
  });
  document.querySelectorAll("[data-range]").forEach(btn => {
    btn.addEventListener("click", () => applyRange(btn.dataset.range));
  });

  const sourceEl = document.getElementById("source");
  try {
    const sRes = await fetch("/api/sources");
    if (!sRes.ok) {
      setChartMsg(await readErrorDetail(sRes, "Failed to load sources"), true);
      return;
    }
    const sources = await sRes.json();
    sources.forEach(s => {
      const opt = document.createElement("option");
      opt.value = s;
      opt.textContent = s;
      sourceEl.appendChild(opt);
    });
  } catch (e) {
    setChartMsg("Failed to connect to server.", true);
    return;
  }

  await loadCurrencies(sourceEl.value);
  try {
    await loadMyAlerts();
  } catch (e) {
    console.warn("Alert load skipped:", e);
  }

  sourceEl.addEventListener("change", async () => {
    const cur = document.getElementById("base").value;
    const quot = document.getElementById("quote").value;
    await loadCurrencies(sourceEl.value, cur, quot);
  });

  try {
    await loadChart();
  } catch (e) {
    console.error("Initial chart load failed:", e);
    setChartMsg("Failed to load chart.", true);
  }
})();
