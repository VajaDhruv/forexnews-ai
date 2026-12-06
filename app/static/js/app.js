import {
  renderAuditLab,
  renderCommandCenter,
  renderCrossCurrency,
  renderErfeLab,
  renderNewsExplainer,
  renderNewsIntelligence,
  renderPredictionStudio,
  renderReactionReplay,
  renderSystemHealth,
  renderWatchlist,
} from "./modules.js?v=2.7";

const MODULE_TITLES = {
  "command-center": "AI Command Center",
  "news-intelligence": "Global News Intelligence",
  "erfe-lab": "Event Reaction DNA Lab",
  "cross-currency": "Cross-Currency Impact Network",
  "prediction-studio": "AI Prediction Studio",
  "reaction-replay": "Market Reaction Replay",
  "audit-lab": "Prediction Audit Lab",
  "news-explainer": "AI News Explainer",
  "watchlist": "Watchlist & Alerts",
  "system-health": "Data & Model Health",
};

const RENDERERS = {
  "command-center": renderCommandCenter,
  "news-intelligence": renderNewsIntelligence,
  "erfe-lab": renderErfeLab,
  "cross-currency": renderCrossCurrency,
  "prediction-studio": renderPredictionStudio,
  "reaction-replay": renderReactionReplay,
  "audit-lab": renderAuditLab,
  "news-explainer": renderNewsExplainer,
  "watchlist": renderWatchlist,
  "system-health": renderSystemHealth,
};

const state = {
  activeModule: "command-center",
  selectedEventId: null,
  selectedPair: "EUR/USD",
  demoActive: false,
  demoScenario: null,
  demoStepIdx: 0,
  liveStatus: null,
  liveHistory: [],
};

async function api(url, options = {}) {
  const resp = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!resp.ok) {
    const text = await resp.text();
    throw new Error(`API ${resp.status}: ${text}`);
  }
  return resp.json();
}

function updateTopbar(overviewData) {
  if (!overviewData) return;
  const modeEl = document.getElementById("mode-badge");
  if (modeEl) modeEl.textContent = `MODE: ${overviewData.app_mode}`;
}

function renderLiveTicker(payload) {
  if (!payload || !payload.market_status) return;
  state.liveStatus = payload;
  const mkt = payload.market_status;

  const mktBadge = document.getElementById("market-badge");
  if (mktBadge) {
    mktBadge.textContent = mkt.is_open ? "MARKET: OPEN (LIVE 1s)" : "MARKET: CLOSED";
    mktBadge.className = `pill ${mkt.is_open ? "pill-green" : "pill-red"}`;
    mktBadge.title = mkt.reason;
  }

  const sessBadge = document.getElementById("session-badge");
  if (sessBadge) {
    const sess = mkt.active_sessions.length ? mkt.active_sessions.join(" / ") : "Weekend Closure";
    sessBadge.textContent = `${mkt.ist_time || mkt.utc_time} | ${sess}`;
  }

  const bar = document.getElementById("live-ticker-bar");
  if (!bar) return;

  const closedBanner = !mkt.is_open
    ? `<span class="pill pill-red">MARKET CLOSED — ${mkt.reason}</span>`
    : `<span class="pill pill-green">LIVE 1s</span>`;

  const chips = (payload.quotes || [])
    .map((q) => {
      const cls = q.direction === "UP" ? "ticker-up text-green" : q.direction === "DOWN" ? "ticker-down text-red" : "";
      const arrow = q.direction === "UP" ? "▲" : q.direction === "DOWN" ? "▼" : "•";
      return `<span class="ticker-chip ${cls}"><strong>${q.pair_symbol}</strong> ${q.price} <span style="font-size:10px;">${arrow}</span></span>`;
    })
    .join("");

  bar.innerHTML = `${closedBanner}${chips}`;

  // Also update live price text on Command Center volatility cards if present
  document.querySelectorAll(".vol-card").forEach((card) => {
    const pair = card.dataset.pair;
    const match = (payload.quotes || []).find((q) => q.pair_symbol === pair);
    const priceEl = card.querySelector(".live-card-price");
    if (match && priceEl) {
      priceEl.textContent = match.price;
      priceEl.className = `mono live-card-price ${match.direction === "UP" ? "text-green" : match.direction === "DOWN" ? "text-red" : ""}`;
    }
  });

  // Update 1-second rolling Live Price Chart if on Command Center
  const chartBox = document.getElementById("live-1s-chart");
  const chartPriceBadge = document.getElementById("live-chart-price");
  if (chartBox) {
    const q = (payload.quotes || []).find((item) => item.pair_symbol === state.selectedPair);
    if (q) {
      if (chartPriceBadge) {
        chartPriceBadge.textContent = `${q.pair_symbol}: ${q.price} (${mkt.is_open ? "LIVE 1s" : "CLOSED"})`;
      }
      state.liveHistory.push(q.price);
      if (state.liveHistory.length > 60) state.liveHistory.shift();

      const vals = state.liveHistory;
      if (vals.length >= 2) {
        const w = 760, h = 150, pad = 16;
        const minV = Math.min(...vals);
        const maxV = Math.max(...vals);
        const span = maxV - minV || (q.price * 0.0001) || 0.0001;
        const pts = vals
          .map((v, i) => {
            const x = pad + (i / (vals.length - 1)) * (w - 2 * pad);
            const y = pad + ((maxV - v) / span) * (h - 2 * pad);
            return `${x.toFixed(1)},${y.toFixed(1)}`;
          })
          .join(" ");
        const col = !mkt.is_open ? "#94a3b8" : q.direction === "DOWN" ? "#f43f5e" : "#10b981";
        chartBox.innerHTML = `
          <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:150px;background:var(--bg-panel);border-radius:8px;border:1px solid var(--border-subtle);">
            <polyline fill="none" stroke="${col}" stroke-width="2.2" points="${pts}" />
            <text x="${pad}" y="${h - 6}" fill="#94a3b8" font-size="10" font-family="monospace">Low: ${minV.toFixed(5)} | High: ${maxV.toFixed(5)} | Last ${vals.length}s</text>
          </svg>
        `;
      } else {
        chartBox.innerHTML = `<div class="state-box">Collecting 1-second ticks for ${q.pair_symbol} (${q.price})...</div>`;
      }
    }
  }
}

function connectLiveWebSocket() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const wsUrl = `${proto}//${location.host}/ws/live`;
  const sock = new WebSocket(wsUrl);

  sock.onmessage = (evt) => {
    try {
      const data = JSON.parse(evt.data);
      renderLiveTicker(data);
    } catch (_) {}
  };

  sock.onclose = () => {
    setTimeout(connectLiveWebSocket, 3000);
  };
}

async function openNewsModal(articleId) {
  const modal = document.getElementById("modal-backdrop");
  const card = document.getElementById("modal-card");
  modal.classList.remove("hidden");
  card.innerHTML = `<div class="state-box">Loading AI Event Analysis...</div>`;
  try {
    const d = await api(`/api/news/${articleId}`);
    const ex = d.extraction;
    card.innerHTML = `
      <div class="card-header">
        <span class="card-title">AI News Event Analysis (${d.data_mode})</span>
        <button class="btn btn-sm" id="btn-close-modal">Close</button>
      </div>
      <h2 style="font-size:17px;margin-bottom:8px;">${d.title}</h2>
      <p class="text-muted" style="margin-bottom:14px;">${d.body}</p>
      <div class="simple-callout" style="margin-bottom:14px;">
        <strong>Simple Summary:</strong> This is a <strong>${ex.impact_level}</strong>-impact <strong>${ex.event_category}</strong> news event for <strong>${ex.primary_currency}</strong> with a <strong>${ex.monetary_policy_implication}</strong> tone.
      </div>
      <div class="grid-2" style="gap:8px;font-size:13px;margin-bottom:16px;">
        <div><strong>Category:</strong> ${ex.event_category}</div>
        <div><strong>Primary Currency:</strong> ${ex.primary_currency}</div>
        <div><strong>Indicator:</strong> ${ex.economic_indicator}</div>
        <div><strong>Central Bank:</strong> ${ex.central_bank}</div>
        <div><strong>Policy Bias:</strong> ${ex.monetary_policy_implication}</div>
        <div><strong>Sentiment:</strong> ${ex.sentiment_label} (${ex.sentiment_score})</div>
      </div>
      <div class="toolbar">
        <button class="btn btn-primary" id="btn-modal-erfe">Open in ERFE DNA Lab</button>
        <button class="btn" id="btn-modal-pred">Predict in Studio</button>
        <button class="btn" id="btn-modal-save">Save to Watchlist</button>
      </div>
    `;
    document.getElementById("btn-close-modal").onclick = () => modal.classList.add("hidden");
    document.getElementById("btn-modal-erfe").onclick = () => {
      state.selectedEventId = d.event_id;
      modal.classList.add("hidden");
      navigate("erfe-lab");
    };
    document.getElementById("btn-modal-pred").onclick = () => {
      state.selectedEventId = d.event_id;
      modal.classList.add("hidden");
      navigate("prediction-studio");
    };
    document.getElementById("btn-modal-save").onclick = async () => {
      await api("/api/watchlist/save-event", { method: "POST", body: JSON.stringify({ article_id: d.article_id, notes: "Saved from News Analysis" }) });
      alert("Saved to Watchlist!");
    };
  } catch (err) {
    card.innerHTML = `<div class="state-box text-red">Error: ${err.message}</div>`;
  }
}

async function navigate(moduleName) {
  state.activeModule = moduleName;
  document.getElementById("page-title").textContent = MODULE_TITLES[moduleName] || "ForexNews AI";
  document.querySelectorAll(".nav-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.module === moduleName);
  });
  document.querySelectorAll(".mobile-nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.module === moduleName);
  });

  const ws = document.getElementById("workspace");
  ws.innerHTML = `<div class="state-box">Loading ${MODULE_TITLES[moduleName]}...</div>`;
  try {
    const renderer = RENDERERS[moduleName];
    await renderer(ws, { api, state, navigate, updateTopbar, openNewsModal });
  } catch (err) {
    ws.innerHTML = `<div class="state-box text-red">Failed to load module: ${err.message}</div>`;
  }
}

function updateDemoBanner() {
  const banner = document.getElementById("demo-banner");
  if (!state.demoActive || !state.demoScenario) {
    banner.classList.add("hidden");
    return;
  }
  banner.classList.remove("hidden");
  const step = state.demoScenario.steps[state.demoStepIdx];
  document.getElementById("demo-step-title").textContent = `Professor Demo Step ${step.step}/${state.demoScenario.steps.length}: ${step.title}`;
  document.getElementById("demo-step-note").textContent = step.note;
  navigate(step.module);
}

document.getElementById("nav-list").addEventListener("click", (e) => {
  const btn = e.target.closest(".nav-item");
  if (btn) navigate(btn.dataset.module);
});

const mobileNav = document.getElementById("mobile-nav");
if (mobileNav) {
  mobileNav.addEventListener("click", (e) => {
    const btn = e.target.closest(".mobile-nav-btn");
    if (btn) navigate(btn.dataset.module);
  });
}

document.getElementById("modal-backdrop").addEventListener("click", (e) => {
  if (e.target.id === "modal-backdrop") e.target.classList.add("hidden");
});

document.getElementById("btn-demo-mode").onclick = async () => {
  const scenario = await api("/api/demo/professor-scenario");
  state.demoScenario = scenario;
  state.demoActive = true;
  state.demoStepIdx = 0;
  state.selectedEventId = scenario.event_id;
  state.selectedPair = scenario.pair_symbol;
  updateDemoBanner();
};

document.getElementById("btn-demo-next").onclick = () => {
  if (!state.demoScenario) return;
  if (state.demoStepIdx < state.demoScenario.steps.length - 1) {
    state.demoStepIdx++;
    updateDemoBanner();
  }
};

document.getElementById("btn-demo-prev").onclick = () => {
  if (!state.demoScenario) return;
  if (state.demoStepIdx > 0) {
    state.demoStepIdx--;
    updateDemoBanner();
  }
};

document.getElementById("btn-demo-exit").onclick = () => {
  state.demoActive = false;
  updateDemoBanner();
};

const qrBtn = document.getElementById("btn-show-qr");
if (qrBtn) {
  qrBtn.onclick = async () => {
    const modal = document.getElementById("modal-backdrop");
    const card = document.getElementById("modal-card");
    modal.classList.remove("hidden");
    const info = await api("/api/apk/info");
    card.innerHTML = `
      <div class="card-header">
        <span class="card-title">Scan QR to Download ForexNews AI Android APK</span>
        <button class="btn btn-sm" id="btn-close-qr">Close</button>
      </div>
      <div style="text-align:center;padding:12px;">
        <img src="/api/apk/qr?t=${Date.now()}" alt="Android APK QR Code" style="width:240px;height:240px;border-radius:10px;border:2px solid var(--cyan);background:#fff;padding:8px;" />
        <p style="margin-top:12px;font-size:13px;">1. Scan with your Android phone camera (on the same Wi-Fi).</p>
        <p class="mono text-cyan" style="font-size:12px;margin-top:4px;">${info.apk_url}</p>
        <p class="text-muted" style="font-size:12px;margin-top:6px;">2. Install the APK, tap <strong>Server URL</strong> in the app, and enter: <span class="mono">${info.server_url}</span></p>
      </div>
    `;
    document.getElementById("btn-close-qr").onclick = () => modal.classList.add("hidden");
  };
}

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/static/sw.js").catch(() => {});
}

connectLiveWebSocket();
navigate("command-center");
