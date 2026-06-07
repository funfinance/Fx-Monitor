const VAPID_PUBLIC_KEY = window.__VAPID_PUBLIC_KEY__;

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
async function loadChart() {
  const base   = document.getElementById("base").value;
  const quote  = document.getElementById("quote").value;
  const start  = document.getElementById("start").value;
  const end    = document.getElementById("end").value || new Date().toISOString().slice(0, 10);
  const source   = document.getElementById("source").value;
  const interval = document.getElementById("interval").value;

  const res  = await fetch(`/api/history?base=${base}&quote=${quote}&start=${start}&end=${end}&source=${source}&interval=${interval}`);
  if (!res.ok) { console.error("History fetch failed:", res.status); return; }
  const data = await res.json();
  if (!data.length) { console.warn("No data returned"); return; }

  const dates = data.map(d => d.date);
  const rates = data.map(d => d.rate);

  const rateRes = await fetch(`/api/rate?base=${base}&quote=${quote}&source=${source}`);
  const { rate: currentRate } = await rateRes.json();
  document.getElementById("current-rate").textContent = currentRate.toFixed(4);
  document.getElementById("pair-label").textContent = `${base} / ${quote}`;

  const isDark = document.documentElement.dataset.theme !== "light";
  const gridColor  = isDark ? "#2e3450" : "#e2e8f0";
  const axisColor  = isDark ? "#64748b" : "#94a3b8";
  const fontColor  = isDark ? "#94a3b8" : "#475569";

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

// ── Subscribe ─────────────────────────────────────────────────────────────────
async function subscribe() {
  try {
    const target = parseFloat(document.getElementById("target-rate").value);
    if (isNaN(target)) { alert("Please enter a valid target rate."); return; }

    const base   = document.getElementById("base").value;
    const quote  = document.getElementById("quote").value;
    const dir    = document.getElementById("direction").value;
    const source = document.getElementById("source").value;
    const confirmed = confirm(
      `Set alert:\n\n${base}/${quote} ${dir} ${target}\nSource: ${source}\n\nBrowser notification permission is required. Click OK to continue.`
    );
    if (!confirmed) return;

    const reg = await registerSW();
    if (!reg) { alert("Push notifications not supported in this browser."); return; }

    const permission = await Notification.requestPermission();
    console.log("Notification permission:", permission);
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

    document.getElementById("sub-status").textContent =
      `✓ Alert set: notify when ${base}/${quote} is ${dir} ${target}`;
    await loadMyAlerts();
  } catch (e) {
    console.error("Subscribe error:", e);
    alert("Failed to subscribe: " + e.message);
  }
}

// ── My Alerts ─────────────────────────────────────────────────────────────────
async function loadMyAlerts() {
  const reg = await navigator.serviceWorker.getRegistration("/sw.js");
  if (!reg) return;
  const sub = await reg.pushManager.getSubscription();
  if (!sub) {
    document.getElementById("alerts-list").innerHTML = '<div id="alerts-empty">No active alerts</div>';
    return;
  }
  const keys = sub.toJSON().keys;
  const res = await fetch("/api/my-alerts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ endpoint: sub.endpoint, p256dh: keys.p256dh, auth: keys.auth }),
  });
  const alerts = await res.json();
  const list = document.getElementById("alerts-list");
  if (!alerts.length) {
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
      status.textContent = `Notified: ${new Date(a.last_notified_at + "Z").toLocaleString()}`;
      info.appendChild(status);
    }
    const actions = document.createElement("div");
    actions.style.display = "flex"; actions.style.gap = "4px";
    if (a.last_notified_at) {
      const reactivate = document.createElement("button");
      reactivate.className = "alert-reactivate";
      reactivate.title = "Reactivate alert";
      reactivate.textContent = "↺";
      reactivate.addEventListener("click", async () => {
        await fetch(`/api/alerts/${a.id}/reactivate`, { method: "POST" });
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
      await fetch(`/api/alerts/${a.id}`, { method: "DELETE" });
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

(async () => {
  document.getElementById("load-btn").addEventListener("click", loadChart);
  document.getElementById("sub-btn").addEventListener("click", subscribe);

  const sourceEl = document.getElementById("source");
  const sources  = await (await fetch("/api/sources")).json();
  sources.forEach(s => {
    const opt = document.createElement("option"); opt.value = s; opt.textContent = s;
    sourceEl.appendChild(opt);
  });

  await loadCurrencies(sourceEl.value);
  await loadMyAlerts();

  sourceEl.addEventListener("change", async () => {
    const cur = document.getElementById("base").value;
    const quot = document.getElementById("quote").value;
    await loadCurrencies(sourceEl.value, cur, quot);
  });

  try {
    await loadChart();
  } catch (e) {
    console.error("Initial chart load failed:", e);
  }
})();
