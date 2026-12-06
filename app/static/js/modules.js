import { renderCandlestickChart, renderConfusionMatrix, renderCurrencyStrengthBars, renderReactionLineChart } from "./charts.js?v=2.6";
import { renderCrossCurrencyGraph } from "./network.js";

const PAIRS = ["EUR/USD", "GBP/USD", "USD/JPY", "USD/CHF", "USD/CAD", "AUD/USD", "NZD/USD", "EUR/JPY", "GBP/JPY", "XAU/USD", "BTC/USD"];
const CURRENCIES = ["ALL", "USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"];
const CATEGORIES = ["ALL", "INFLATION", "INTEREST_RATE", "EMPLOYMENT", "GDP_GROWTH", "CENTRAL_BANK_SPEECH", "GEOPOLITICAL", "MANUFACTURING_PMI", "RETAIL_SALES"];
const HORIZONS = ["5m", "15m", "1h", "4h", "24h"];

function formatIST(isoStr) {
  if (!isoStr) return "--";
  try {
    return new Date(isoStr).toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: true,
    }) + " IST";
  } catch (_) {
    return isoStr.slice(0, 16);
  }
}

function badgeForImpact(imp) {
  if (imp === "HIGH") return `<span class="pill pill-red">HIGH</span>`;
  if (imp === "MEDIUM") return `<span class="pill pill-amber">MEDIUM</span>`;
  return `<span class="pill">LOW</span>`;
}

function badgeForDir(dir) {
  if (dir === "BULLISH") return `<span class="pill pill-green">BULLISH</span>`;
  if (dir === "BEARISH") return `<span class="pill pill-red">BEARISH</span>`;
  if (dir === "ABSTAIN") return `<span class="pill pill-amber">NO RELIABLE PREDICTION</span>`;
  return `<span class="pill">NEUTRAL</span>`;
}

export async function renderCommandCenter(ws, ctx) {
  const [data, upcoming] = await Promise.all([
    ctx.api("/api/dashboard/overview"),
    ctx.api("/api/news/upcoming"),
  ]);
  ctx.updateTopbar(data);

  const accPct = data.kpis.ai_accuracy !== null ? `${(data.kpis.ai_accuracy * 100).toFixed(1)}%` : "N/A";
  const covPct = `${(data.kpis.coverage * 100).toFixed(1)}%`;

  ws.innerHTML = `
    <div class="simple-callout">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;">
        <div>
          <strong class="text-cyan">Quick Ask ForexNews AI:</strong>
          <span class="text-muted" style="font-size:12.5px;">Ask anything about live market hours, news impact, currency pairs, or AI accuracy.</span>
        </div>
        <div class="toolbar" style="flex:1;max-width:520px;">
          <input class="input" id="cc-quick-q" style="flex:1;min-width:180px;" placeholder="e.g. Is the market open? Why is EUR/USD bearish?" />
          <button class="btn btn-primary btn-sm" id="cc-quick-ask">Ask AI</button>
        </div>
      </div>
      <div id="cc-quick-ans" style="display:none;margin-top:10px;font-size:13px;padding-top:8px;border-top:1px solid var(--border-subtle);"></div>
    </div>

    <div class="grid-4">
      <div class="card card-clickable" id="kpi-acc-card">
        <div class="card-title">Verified AI Accuracy</div>
        <div class="kpi-value text-cyan">${accPct}</div>
        <div class="kpi-sub">${data.kpis.evaluated_predictions} evaluated predictions (Coverage ${covPct})</div>
      </div>
      <div class="card card-clickable" id="kpi-total-card">
        <div class="card-title">Total Predictions</div>
        <div class="kpi-value">${data.kpis.total_predictions}</div>
        <div class="kpi-sub">Model: ${data.kpis.active_model_version}</div>
      </div>
      <div class="card card-clickable" id="kpi-sent-card">
        <div class="card-title">Avg News Sentiment</div>
        <div class="kpi-value ${data.kpis.avg_news_sentiment >= 0 ? "text-green" : "text-red"}">${data.kpis.avg_news_sentiment >= 0 ? "+" : ""}${data.kpis.avg_news_sentiment}</div>
        <div class="kpi-sub">Across latest macro intelligence feed</div>
      </div>
      <div class="card card-clickable" id="kpi-health-card">
        <div class="card-title">System & Brier Score</div>
        <div class="kpi-value text-green">${data.system_status}</div>
        <div class="kpi-sub">Test Brier: ${data.kpis.test_brier_score ?? "N/A"} | Mode: ${data.app_mode}</div>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <span class="card-title">Live Candlestick Chart & SMC Trade Setup (SL / Target)</span>
        <div class="toolbar">
          <button class="btn btn-sm btn-primary" id="btn-mode-tv">TradingView Pro Chart</button>
          <button class="btn btn-sm" id="btn-mode-smc">AI SMC/ICT Chart</button>
          <select class="select" id="live-chart-pair" style="padding:4px 8px;font-size:12px;">
            ${PAIRS.map((p) => `<option value="${p}" ${p === ctx.state.selectedPair ? "selected" : ""}>${p}</option>`).join("")}
          </select>
          <span class="pill pill-cyan mono" id="live-chart-price">--</span>
        </div>
      </div>
      <div id="tv-widget-wrap" style="height:460px;border-radius:8px;overflow:hidden;border:1px solid var(--border-subtle);margin-bottom:10px;">
        <div id="tv-pro-container" style="height:100%;width:100%;"></div>
      </div>
      <div id="smc-chart-wrap" style="display:none;">
        <div class="toolbar" id="tf-buttons" style="margin-bottom:8px;gap:5px;">
          ${["1m", "5m", "15m", "30m", "1h", "2h", "4h", "1d", "1w", "1M"]
            .map((tf) => `<button class="btn btn-sm tf-btn ${tf === (ctx.state.selectedInterval || "1h") ? "btn-primary" : ""}" data-tf="${tf}">${tf}</button>`)
            .join("")}
        </div>
        <div class="toolbar" id="tv-tools-bar" style="margin-bottom:10px;gap:5px;">
          <button class="btn btn-sm tv-tool btn-primary" data-tool="crosshair">Crosshair</button>
          <button class="btn btn-sm tv-tool" data-tool="hline">H-Line</button>
          <button class="btn btn-sm tv-tool" data-tool="trend">Trendline</button>
          <button class="btn btn-sm tv-tool" data-tool="long">Long Position</button>
          <button class="btn btn-sm tv-tool" data-tool="short">Short Position</button>
          <button class="btn btn-sm" id="tv-zoom-in">Zoom +</button>
          <button class="btn btn-sm" id="tv-zoom-out">Zoom -</button>
          <button class="btn btn-sm" id="tv-toggle-smc">SMC Overlay: ON</button>
          <button class="btn btn-sm" id="tv-clear-draw">Clear Drawings</button>
        </div>
        <div id="candle-chart-box"><div class="state-box">Loading candles & SMC/ICT setup...</div></div>
      </div>
      <div id="candle-setup-bar" style="margin-top:10px;display:flex;flex-wrap:wrap;gap:8px;align-items:center;"></div>
      <div id="live-1s-chart" style="margin-top:10px;"><div class="state-box">Waiting for live 1-second ticks...</div></div>
    </div>

    <div class="grid-4">
      ${data.volatility_cards
        .map(
          (v) => `
        <div class="card card-clickable vol-card" data-pair="${v.pair_symbol}">
          <div class="card-header">
            <span class="mono" style="font-weight:700;font-size:15px;">${v.pair_symbol}</span>
            <span class="pill pill-cyan">${v.regime.split("_")[0]}</span>
          </div>
          <div class="mono live-card-price" style="font-size:20px;font-weight:700;">${v.last_price}</div>
          <div class="kpi-sub">ATR(14): ${v.atr_14_pips} pips | Vol: ${v.volatility_pct}% | 24h: <span class="${v.momentum_24h >= 0 ? "text-green" : "text-red"}">${v.momentum_24h >= 0 ? "+" : ""}${v.momentum_24h}%</span></div>
        </div>`
        )
        .join("")}
    </div>

    <div class="grid-2-1">
      <div class="card">
        <div class="card-header">
          <span class="card-title">Market Intelligence Feed</span>
          <button class="btn btn-sm" id="btn-goto-news">Open News Center</button>
        </div>
        <div class="feed-list">
          ${data.market_feed
            .map(
              (f) => `
            <div class="feed-item news-click" data-article="${f.article_id}" data-event="${f.event_id}">
              <div class="feed-meta">
                ${badgeForImpact(f.impact_level)}
                <span class="pill pill-cyan">${f.primary_currency}</span>
                <span class="pill">${f.event_category}</span>
                <span class="pill">${f.data_mode}</span>
                <span class="text-muted mono">${formatIST(f.published_at)}</span>
              </div>
              <div style="font-weight:600;margin-bottom:4px;">${f.title}</div>
              <div class="text-muted" style="font-size:12px;">${f.summary.slice(0, 140)}...</div>
            </div>`
            )
            .join("")}
        </div>
      </div>

      <div style="display:flex;flex-direction:column;gap:16px;">
        <div class="card">
          <div class="card-header">
            <span class="card-title">G8 Currency Strength</span>
          </div>
          <div id="cc-strength-bars"></div>
        </div>

        <div class="card">
          <div class="card-header">
            <span class="card-title">Intelligence Alerts (High Impact)</span>
          </div>
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${data.high_impact_alerts
              .map(
                (a) => `
              <div class="feed-item news-click" data-article="${a.article_id}" data-event="${a.event_id}" style="padding:9px;">
                <div style="font-size:12px;font-weight:600;">${a.title}</div>
                <div class="text-muted" style="font-size:11px;">${a.primary_currency} | Policy: ${a.monetary_policy_implication}</div>
              </div>`
              )
              .join("")}
          </div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <span class="card-title">Future News Timetable & AI Pre-Predictions (IST)</span>
        <span class="pill pill-cyan">${upcoming.count} Upcoming Releases</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Future Event</th><th>Schedule (IST)</th><th>Pair</th><th>AI Forecast</th><th>Exp. Move</th><th>Consensus / Prev</th><th>Action</th></tr></thead>
          <tbody>
            ${upcoming.items
              .map(
                (u) => `
              <tr>
                <td><strong>${u.title}</strong><div class="text-muted" style="font-size:11px;">${u.note}</div></td>
                <td class="mono" style="font-size:11.5px;">${u.scheduled_ist}</td>
                <td class="mono text-cyan" style="font-weight:700;">${u.target_pair}</td>
                <td>${badgeForDir(u.predicted_direction)} <span class="mono" style="font-size:11px;">(${(u.confidence * 100).toFixed(0)}%)</span></td>
                <td class="mono">${u.expected_move}</td>
                <td class="mono">${u.consensus} / ${u.previous}</td>
                <td><button class="btn btn-sm btn-primary pre-predict-btn" data-title="${u.title}" data-pair="${u.target_pair}" data-note="${u.note}">Analyze SMC</button></td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <span class="card-title">Recent AI Predictions (Immutable Out-of-Sample & Live Records)</span>
        <button class="btn btn-sm" id="btn-goto-audit">Open Audit Lab</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Headline</th>
              <th>Pair</th>
              <th>Horizon</th>
              <th>Prediction</th>
              <th>Confidence</th>
              <th>Outcome</th>
              <th>Return (Pips)</th>
            </tr>
          </thead>
          <tbody>
            ${data.recent_predictions
              .map(
                (p) => `
              <tr class="pred-row" data-event="${p.event_id}" data-pair="${p.pair_symbol}" style="cursor:pointer;">
                <td>${p.headline.slice(0, 62)}...</td>
                <td class="mono">${p.pair_symbol}</td>
                <td class="mono">${p.horizon}</td>
                <td>${badgeForDir(p.predicted_direction)}</td>
                <td class="mono">${(p.confidence_score * 100).toFixed(0)}% (${p.confidence_tier.split(" ")[0]})</td>
                <td><span class="pill ${p.outcome_status === "CORRECT" ? "pill-green" : p.outcome_status === "INCORRECT" ? "pill-red" : "pill-amber"}">${p.outcome_status}</span></td>
                <td class="mono ${p.actual_return_pips >= 0 ? "text-green" : "text-red"}">${p.actual_return_pips !== null ? `${p.actual_return_pips >= 0 ? "+" : ""}${p.actual_return_pips}` : "--"}</td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  renderCurrencyStrengthBars(document.getElementById("cc-strength-bars"), data.currency_strength);

  document.getElementById("kpi-acc-card").onclick = () => ctx.navigate("audit-lab");
  document.getElementById("cc-quick-ask").onclick = async () => {
    const q = document.getElementById("cc-quick-q").value.trim();
    if (!q) return;
    const ansBox = document.getElementById("cc-quick-ans");
    ansBox.style.display = "block";
    ansBox.innerHTML = "Thinking...";
    const res = await ctx.api("/api/explainer/ask", {
      method: "POST",
      body: JSON.stringify({ question: q, pair_symbol: ctx.state.selectedPair }),
    });
    ansBox.innerHTML = `
      <strong>AI Answer:</strong> ${res.answer}
      ${res.video_url ? `<video src="${res.video_url}" controls autoplay playsinline style="max-width:340px;width:100%;border-radius:10px;border:1px solid var(--border-cyan);margin-top:10px;display:block;"></video>` : ""}
      ${res.image_url ? `<img src="${res.image_url}" alt="Off-topic response" style="max-width:260px;width:100%;border-radius:10px;border:1px solid var(--border-cyan);margin-top:10px;display:block;" />` : ""}
      ${res.audio_url ? `<audio src="${res.audio_url}" autoplay controls style="margin-top:8px;width:100%;max-width:280px;display:block;"></audio>` : ""}
    `;
  };
  document.getElementById("kpi-total-card").onclick = () => ctx.navigate("audit-lab");
  document.getElementById("kpi-sent-card").onclick = () => ctx.navigate("news-intelligence");
  document.getElementById("kpi-health-card").onclick = () => ctx.navigate("system-health");
  const chartPairSel = document.getElementById("live-chart-pair");
  if (!ctx.state.tvState) {
    ctx.state.tvState = { tool: "crosshair", drawings: [], showSmc: true, zoomCount: 50, pendingTrend: null };
  }
  let lastChartData = null;

  async function loadCandleChart() {
    const pair = ctx.state.selectedPair || "EUR/USD";
    const tf = ctx.state.selectedInterval || "1h";
    const cData = await ctx.api(`/api/chart/candles/${encodeURIComponent(pair)}?interval=${encodeURIComponent(tf)}`);
    lastChartData = cData;
    renderCandlestickChart(document.getElementById("candle-chart-box"), cData, ctx.state.tvState);
    const s = cData.trade_setup || {};
    const wr = cData.verified_win_rate !== null ? `${(cData.verified_win_rate * 100).toFixed(1)}%` : "N/A";
    const sigPill = s.signal === "LONG" ? "pill-green" : s.signal === "SHORT" ? "pill-red" : "pill-amber";
    document.getElementById("candle-setup-bar").innerHTML = `
      <span class="pill ${sigPill}">SMC Signal: ${s.signal || "WAIT"}</span>
      <span class="pill mono">Entry: ${s.entry ?? "--"}</span>
      <span class="pill pill-red mono">SL: ${s.sl ?? "--"}</span>
      <span class="pill pill-green mono">Target: ${s.tp ?? "--"}</span>
      <span class="pill mono">R:R ${s.risk_reward || "N/A"}</span>
      <span class="pill pill-cyan mono">Verified Test Win Rate: ${wr} (Educational SMC/ICT)</span>
    `;
  }
  function mountTradingViewWidget(pair) {
    const tvBox = document.getElementById("tv-pro-container");
    if (!tvBox || typeof window.TradingView === "undefined") return;
    tvBox.innerHTML = "";
    const tvSym = pair === "BTC/USD" ? "BITSTAMP:BTCUSD" : "OANDA:" + pair.replace("/", "");
    new window.TradingView.widget({
      autosize: true,
      symbol: tvSym,
      interval: "60",
      timezone: "Asia/Kolkata",
      theme: "dark",
      style: "1",
      locale: "en",
      toolbar_bg: "#0b1120",
      enable_publishing: false,
      allow_symbol_change: false,
      hide_side_toolbar: false,
      container_id: "tv-pro-container",
    });
  }

  document.getElementById("btn-mode-tv").onclick = () => {
    document.getElementById("tv-widget-wrap").style.display = "block";
    document.getElementById("smc-chart-wrap").style.display = "none";
    document.getElementById("btn-mode-tv").classList.add("btn-primary");
    document.getElementById("btn-mode-smc").classList.remove("btn-primary");
  };
  document.getElementById("btn-mode-smc").onclick = () => {
    document.getElementById("tv-widget-wrap").style.display = "none";
    document.getElementById("smc-chart-wrap").style.display = "block";
    document.getElementById("btn-mode-smc").classList.add("btn-primary");
    document.getElementById("btn-mode-tv").classList.remove("btn-primary");
  };

  mountTradingViewWidget(ctx.state.selectedPair || "EUR/USD");
  loadCandleChart().catch(() => {});

  ws.querySelectorAll(".tv-tool").forEach((b) => {
    b.onclick = () => {
      ctx.state.tvState.tool = b.dataset.tool;
      ctx.state.tvState.pendingTrend = null;
      ws.querySelectorAll(".tv-tool").forEach((x) => x.classList.toggle("btn-primary", x.dataset.tool === b.dataset.tool));
      if (lastChartData) renderCandlestickChart(document.getElementById("candle-chart-box"), lastChartData, ctx.state.tvState);
    };
  });
  document.getElementById("tv-zoom-in").onclick = () => {
    ctx.state.tvState.zoomCount = Math.max(15, ctx.state.tvState.zoomCount - 10);
    if (lastChartData) renderCandlestickChart(document.getElementById("candle-chart-box"), lastChartData, ctx.state.tvState);
  };
  document.getElementById("tv-zoom-out").onclick = () => {
    ctx.state.tvState.zoomCount = Math.min(60, ctx.state.tvState.zoomCount + 10);
    if (lastChartData) renderCandlestickChart(document.getElementById("candle-chart-box"), lastChartData, ctx.state.tvState);
  };
  document.getElementById("tv-toggle-smc").onclick = (e) => {
    ctx.state.tvState.showSmc = !ctx.state.tvState.showSmc;
    e.target.textContent = `SMC Overlay: ${ctx.state.tvState.showSmc ? "ON" : "OFF"}`;
    if (lastChartData) renderCandlestickChart(document.getElementById("candle-chart-box"), lastChartData, ctx.state.tvState);
  };
  document.getElementById("tv-clear-draw").onclick = () => {
    ctx.state.tvState.drawings = [];
    ctx.state.tvState.pendingTrend = null;
    if (lastChartData) renderCandlestickChart(document.getElementById("candle-chart-box"), lastChartData, ctx.state.tvState);
  };

  if (chartPairSel) {
    chartPairSel.onchange = () => {
      ctx.state.selectedPair = chartPairSel.value;
      ctx.state.liveHistory = [];
      mountTradingViewWidget(chartPairSel.value);
      loadCandleChart().catch(() => {});
    };
  }
  ws.querySelectorAll(".tf-btn").forEach((b) => {
    b.onclick = () => {
      ctx.state.selectedInterval = b.dataset.tf;
      ws.querySelectorAll(".tf-btn").forEach((x) => x.classList.toggle("btn-primary", x.dataset.tf === b.dataset.tf));
      function mountTradingViewWidget(pair) {
    const tvBox = document.getElementById("tv-pro-container");
    if (!tvBox || typeof window.TradingView === "undefined") return;
    tvBox.innerHTML = "";
    const tvSym = pair === "BTC/USD" ? "BITSTAMP:BTCUSD" : "OANDA:" + pair.replace("/", "");
    new window.TradingView.widget({
      autosize: true,
      symbol: tvSym,
      interval: "60",
      timezone: "Asia/Kolkata",
      theme: "dark",
      style: "1",
      locale: "en",
      toolbar_bg: "#0b1120",
      enable_publishing: false,
      allow_symbol_change: false,
      hide_side_toolbar: false,
      container_id: "tv-pro-container",
    });
  }

  document.getElementById("btn-mode-tv").onclick = () => {
    document.getElementById("tv-widget-wrap").style.display = "block";
    document.getElementById("smc-chart-wrap").style.display = "none";
    document.getElementById("btn-mode-tv").classList.add("btn-primary");
    document.getElementById("btn-mode-smc").classList.remove("btn-primary");
  };
  document.getElementById("btn-mode-smc").onclick = () => {
    document.getElementById("tv-widget-wrap").style.display = "none";
    document.getElementById("smc-chart-wrap").style.display = "block";
    document.getElementById("btn-mode-smc").classList.add("btn-primary");
    document.getElementById("btn-mode-tv").classList.remove("btn-primary");
  };

  mountTradingViewWidget(ctx.state.selectedPair || "EUR/USD");
  loadCandleChart().catch(() => {});
    };
  });
  document.getElementById("btn-goto-news").onclick = () => ctx.navigate("news-intelligence");
  document.getElementById("btn-goto-audit").onclick = () => ctx.navigate("audit-lab");

  ws.querySelectorAll(".vol-card").forEach((el) => {
    el.onclick = () => {
      ctx.state.selectedPair = el.dataset.pair;
      ctx.navigate("prediction-studio");
    };
  });
  ws.querySelectorAll(".news-click").forEach((el) => {
    el.onclick = () => ctx.openNewsModal(Number(el.dataset.article));
  });
  ws.querySelectorAll(".pred-row").forEach((el) => {
    el.onclick = () => {
      ctx.state.selectedEventId = Number(el.dataset.event);
      ctx.state.selectedPair = el.dataset.pair;
      ctx.navigate("erfe-lab");
    };
  });
  ws.querySelectorAll(".pre-predict-btn").forEach((btn) => {
    btn.onclick = async () => {
      const res = await ctx.api("/api/news/ingest", {
        method: "POST",
        body: JSON.stringify({
          title: `${btn.dataset.title} — Upcoming Consensus Scenario`,
          summary: btn.dataset.note,
          source_name: "Upcoming Macro Calendar",
          data_mode: "DEMO",
        }),
      });
      ctx.state.selectedEventId = res.event_id;
      ctx.state.selectedPair = btn.dataset.pair || "XAU/USD";
      ctx.navigate("prediction-studio");
    };
  });
}

export async function renderNewsIntelligence(ws, ctx) {
  ws.innerHTML = `
    <div class="card">
      <div class="card-header">
        <span class="card-title">Global News Intelligence & Ingest</span>
        <button class="btn btn-sm btn-primary" id="btn-toggle-ingest">+ Analyze Custom Headline</button>
      </div>
      <div id="ingest-box" style="display:none;margin-bottom:14px;padding:12px;background:var(--bg-panel);border-radius:8px;border:1px solid var(--border-cyan);">
        <div class="toolbar" style="margin-bottom:8px;">
          <input class="input" id="ingest-title" style="flex:1;min-width:260px;" placeholder="Enter headline, e.g.: US inflation comes in above consensus expectations" />
          <button class="btn btn-primary" id="btn-submit-ingest">Ingest & Extract Event</button>
        </div>
        <input class="input" id="ingest-summary" style="width:100%;" placeholder="Optional summary context..." />
      </div>
      <div class="toolbar">
        <input class="input" id="news-q" placeholder="Search headlines or keywords..." style="min-width:220px;flex:1;" />
        <select class="select" id="news-ccy">${CURRENCIES.map((c) => `<option value="${c}">Currency: ${c}</option>`).join("")}</select>
        <select class="select" id="news-cat">${CATEGORIES.map((c) => `<option value="${c}">Category: ${c}</option>`).join("")}</select>
        <select class="select" id="news-imp"><option value="ALL">Impact: ALL</option><option value="HIGH">HIGH</option><option value="MEDIUM">MEDIUM</option><option value="LOW">LOW</option></select>
        <button class="btn btn-primary" id="btn-news-filter">Filter</button>
      </div>
    </div>
    <div id="news-results" class="card"><div class="state-box">Loading news intelligence...</div></div>
  `;

  document.getElementById("btn-toggle-ingest").onclick = () => {
    const box = document.getElementById("ingest-box");
    box.style.display = box.style.display === "none" ? "block" : "none";
  };

  document.getElementById("btn-submit-ingest").onclick = async () => {
    const title = document.getElementById("ingest-title").value.trim();
    const summary = document.getElementById("ingest-summary").value.trim();
    if (!title) return;
    const res = await ctx.api("/api/news/ingest", {
      method: "POST",
      body: JSON.stringify({ title, summary, data_mode: "DEMO" }),
    });
    ctx.state.selectedEventId = res.event_id;
    await loadNews();
  };

  async function loadNews() {
    const q = document.getElementById("news-q").value;
    const ccy = document.getElementById("news-ccy").value;
    const cat = document.getElementById("news-cat").value;
    const imp = document.getElementById("news-imp").value;
    const params = new URLSearchParams({ q, currency: ccy, category: cat, impact: imp, limit: "50" });
    const data = await ctx.api(`/api/news?${params.toString()}`);
    const container = document.getElementById("news-results");
    if (!data.items.length) {
      container.innerHTML = `<div class="state-box">No news articles match the selected filters.</div>`;
      return;
    }
    container.innerHTML = `
      <div class="card-header"><span class="card-title">Matched Events (${data.count})</span></div>
      <div class="feed-list" style="max-height:600px;">
        ${data.items
          .map(
            (n) => `
          <div class="feed-item news-row" data-article="${n.article_id}" data-event="${n.event_id}">
            <div class="feed-meta">
              ${badgeForImpact(n.impact_level)}
              <span class="pill pill-cyan">${n.primary_currency}</span>
              <span class="pill">${n.event_category}</span>
              <span class="pill">${n.monetary_policy_implication}</span>
              <span class="pill">Surprise: ${n.surprise_magnitude >= 0 ? "+" : ""}${n.surprise_magnitude}</span>
              <span class="pill">${n.data_mode}</span>
              <span class="text-muted mono">${formatIST(n.published_at)}</span>
            </div>
            <div style="font-weight:600;margin-bottom:4px;">${n.title}</div>
            <div class="text-muted" style="font-size:12px;">${n.summary}</div>
          </div>`
          )
          .join("")}
      </div>
    `;
    container.querySelectorAll(".news-row").forEach((el) => {
      el.onclick = () => ctx.openNewsModal(Number(el.dataset.article));
    });
  }

  document.getElementById("btn-news-filter").onclick = loadNews;
  await loadNews();
}

export async function renderErfeLab(ws, ctx) {
  const newsData = await ctx.api("/api/news?limit=40");
  const defaultEv = ctx.state.selectedEventId || (newsData.items[0] ? newsData.items[0].event_id : null);

  ws.innerHTML = `
    <div class="card">
      <div class="card-header">
        <span class="card-title">Event Reaction DNA Lab (ERFE Core Innovation)</span>
      </div>
      <div class="toolbar">
        <select class="select" id="erfe-event" style="flex:1;min-width:280px;">
          ${newsData.items.map((n) => `<option value="${n.event_id}" ${n.event_id === defaultEv ? "selected" : ""}>[#${n.event_id}] ${n.title}</option>`).join("")}
        </select>
        <select class="select" id="erfe-pair">${PAIRS.map((p) => `<option value="${p}" ${p === ctx.state.selectedPair ? "selected" : ""}>${p}</option>`).join("")}</select>
        <select class="select" id="erfe-horizon">${HORIZONS.map((h) => `<option value="${h}" ${h === "1h" ? "selected" : ""}>Horizon: ${h}</option>`).join("")}</select>
        <button class="btn btn-primary" id="btn-gen-fp">GENERATE EVENT FINGERPRINT</button>
      </div>
    </div>
    <div id="erfe-output"><div class="state-box">Select an event and click <strong>GENERATE EVENT FINGERPRINT</strong> to inspect historical DNA matches.</div></div>
  `;

  async function runErfe() {
    const evId = Number(document.getElementById("erfe-event").value);
    const pair = document.getElementById("erfe-pair").value;
    const horizon = document.getElementById("erfe-horizon").value;
    ctx.state.selectedEventId = evId;
    ctx.state.selectedPair = pair;

    const out = document.getElementById("erfe-output");
    out.innerHTML = `<div class="state-box">Computing semantic + structured Event Fingerprint and searching historical analogues...</div>`;
    const res = await ctx.api(`/api/erfe/fingerprint/${evId}?pair_symbol=${encodeURIComponent(pair)}&horizon=${horizon}`, { method: "POST" });
    const ev = res.event;
    const fp = res.fingerprint;
    const ha = res.historical_analysis;
    const rs = ha.reaction_summary;

    out.innerHTML = `
      <div class="grid-2">
        <div class="card">
          <div class="card-header">
            <span class="card-title">Step 1: Extracted Event Intelligence</span>
            ${badgeForImpact(ev.impact_level)}
          </div>
          <div style="font-weight:600;margin-bottom:8px;">${ev.headline}</div>
          <div class="grid-2" style="gap:8px;font-size:12.5px;">
            <div><span class="text-muted">Category:</span> <strong class="text-cyan">${ev.event_category}</strong></div>
            <div><span class="text-muted">Primary CCY:</span> <strong>${ev.primary_currency}</strong></div>
            <div><span class="text-muted">Indicator:</span> ${ev.economic_indicator}</div>
            <div><span class="text-muted">Central Bank:</span> ${ev.central_bank}</div>
            <div><span class="text-muted">Policy Bias:</span> ${ev.monetary_policy_implication}</div>
            <div><span class="text-muted">Surprise Z:</span> <span class="mono">${ev.surprise_magnitude >= 0 ? "+" : ""}${ev.surprise_magnitude}</span></div>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <span class="card-title">Step 2: Event Reaction Fingerprint</span>
            <span class="pill pill-cyan">${fp.regime_tag}</span>
          </div>
          <div class="text-muted" style="font-size:12px;margin-bottom:6px;">Keywords: ${fp.keywords.map((k) => `<span class="pill">${k}</span>`).join(" ")}</div>
          <div class="text-muted" style="font-size:11.5px;margin-bottom:6px;">26-Dim Structured Feature Vector:</div>
          <div class="mono" style="font-size:11px;background:var(--bg-panel);padding:8px;border-radius:6px;word-break:break-all;">[${fp.vector.join(", ")}]</div>
        </div>
      </div>

      <div class="card" style="border-color:var(--border-cyan);margin-top:16px;">
        <div class="card-header">
          <span class="card-title">ERFE Historical Reaction Synthesis (${pair} — ${horizon})</span>
          <span class="pill pill-cyan">${rs.total_matches} Analogues</span>
        </div>
        <p style="font-size:14px;margin-bottom:10px;">${rs.narrative}</p>
        <div class="toolbar">
          <span class="pill pill-green">Bullish: ${rs.bullish_count}</span>
          <span class="pill pill-red">Bearish: ${rs.bearish_count}</span>
          <span class="pill pill-amber">Neutral: ${rs.neutral_count}</span>
          <span class="pill">Avg Move: ${rs.avg_move_pips >= 0 ? "+" : ""}${rs.avg_move_pips} pips</span>
          <span class="pill">Avg Range: ${rs.avg_volatility_pips} pips</span>
        </div>
      </div>

      <div class="card" style="margin-top:16px;">
        <div class="card-header">
          <span class="card-title">Step 3 & 4: Side-by-Side Historical Event Matches</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Historical Headline</th>
                <th>Date</th>
                <th>Similarity</th>
                <th>Regime</th>
                <th>${horizon} Move</th>
                <th>Volatility</th>
                <th>Evidence</th>
              </tr>
            </thead>
            <tbody>
              ${ha.matches
                .map(
                  (m) => `
                <tr>
                  <td>
                    <div style="font-weight:600;">${m.headline}</div>
                    <div class="text-muted" style="font-size:11px;">${m.explanation}</div>
                  </td>
                  <td class="mono">${m.published_at.slice(0, 10)}</td>
                  <td class="mono text-cyan">${(m.similarity_score * 100).toFixed(1)}%</td>
                  <td class="mono" style="font-size:11px;">${m.regime_tag.split("_")[0]} ${m.regime_match ? "✓" : "≠"}</td>
                  <td class="mono ${m.actual_move_pips >= 0 ? "text-green" : "text-red"}">${m.actual_move_pips >= 0 ? "+" : ""}${m.actual_move_pips}p</td>
                  <td class="mono">${m.historical_volatility_pips}p</td>
                  <td><span class="pill ${m.supports_prediction ? "pill-green" : "pill-amber"}">${m.supports_prediction ? "SUPPORTS" : "CONTRADICTS"}</span></td>
                </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  document.getElementById("btn-gen-fp").onclick = runErfe;
  if (defaultEv) await runErfe();
}

export async function renderCrossCurrency(ws, ctx) {
  const newsData = await ctx.api("/api/news?limit=25");
  const defaultEv = ctx.state.selectedEventId || (newsData.items[0] ? newsData.items[0].event_id : null);

  ws.innerHTML = `
    <div class="card">
      <div class="card-header">
        <span class="card-title">Cross-Currency Impact Network</span>
      </div>
      <div class="toolbar">
        <select class="select" id="net-event" style="flex:1;min-width:260px;">
          ${newsData.items.map((n) => `<option value="${n.event_id}" ${n.event_id === defaultEv ? "selected" : ""}>[#${n.event_id}] ${n.title}</option>`).join("")}
        </select>
        <button class="btn btn-primary" id="btn-net-refresh">Update Network</button>
      </div>
    </div>
    <div class="grid-2-1">
      <div class="card"><div id="net-graph-box"></div></div>
      <div class="card">
        <div class="card-header"><span class="card-title">Pair Exposure & Correlation vs Causality</span></div>
        <div id="net-table-box"></div>
      </div>
    </div>
  `;

  async function loadNetwork() {
    const evId = document.getElementById("net-event").value;
    ctx.state.selectedEventId = Number(evId);
    const data = await ctx.api(`/api/network/cross-currency?event_id=${evId}`);
    renderCrossCurrencyGraph(document.getElementById("net-graph-box"), data, (pair) => {
      ctx.state.selectedPair = pair;
      ctx.navigate("prediction-studio");
    });

    document.getElementById("net-table-box").innerHTML = `
      <div class="table-wrap" style="max-height:420px;overflow-y:auto;">
        <table>
          <thead><tr><th>Pair</th><th>Linkage</th><th>Intensity</th><th>120h Corr</th></tr></thead>
          <tbody>
            ${data.pair_analyses
              .map(
                (p) => `
              <tr class="net-pair-row" data-pair="${p.pair_symbol}" style="cursor:pointer;">
                <td class="mono" style="font-weight:700;">${p.pair_symbol}</td>
                <td><span class="pill ${p.evidence_type === "CAUSAL_DIRECT" ? "pill-cyan" : "pill-amber"}">${p.evidence_type === "CAUSAL_DIRECT" ? "CAUSAL" : "CORR"}</span></td>
                <td class="mono">${(p.impact_intensity * 100).toFixed(0)}%</td>
                <td class="mono">${p.historical_correlation >= 0 ? "+" : ""}${p.historical_correlation}</td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    `;
    document.querySelectorAll(".net-pair-row").forEach((r) => {
      r.onclick = () => {
        ctx.state.selectedPair = r.dataset.pair;
        ctx.navigate("prediction-studio");
      };
    });
  }

  document.getElementById("btn-net-refresh").onclick = loadNetwork;
  await loadNetwork();
}

export async function renderPredictionStudio(ws, ctx) {
  const newsData = await ctx.api("/api/news?limit=35");
  const defaultEv = ctx.state.selectedEventId || (newsData.items[0] ? newsData.items[0].event_id : null);

  ws.innerHTML = `
    <div class="card">
      <div class="card-header"><span class="card-title">AI Prediction Studio & Reaction Timeline AI</span></div>
      <div class="toolbar">
        <select class="select" id="pred-event" style="flex:1;min-width:260px;">
          ${newsData.items.map((n) => `<option value="${n.event_id}" ${n.event_id === defaultEv ? "selected" : ""}>[#${n.event_id}] ${n.title}</option>`).join("")}
        </select>
        <select class="select" id="pred-pair">${PAIRS.map((p) => `<option value="${p}" ${p === ctx.state.selectedPair ? "selected" : ""}>${p}</option>`).join("")}</select>
        <select class="select" id="pred-horizon">${HORIZONS.map((h) => `<option value="${h}" ${h === "1h" ? "selected" : ""}>${h}</option>`).join("")}</select>
        <button class="btn btn-primary" id="btn-run-pred">Generate Prediction</button>
        <button class="btn" id="btn-run-timeline">Multi-Horizon Timeline</button>
      </div>
    </div>
    <div id="pred-output"><div class="state-box">Select an event, pair, and horizon, then click Generate Prediction.</div></div>
  `;

  async function runSingle() {
    const event_id = Number(document.getElementById("pred-event").value);
    const pair_symbol = document.getElementById("pred-pair").value;
    const horizon = document.getElementById("pred-horizon").value;
    ctx.state.selectedEventId = event_id;
    ctx.state.selectedPair = pair_symbol;

    const p = await ctx.api("/api/predictions/generate", {
      method: "POST",
      body: JSON.stringify({ event_id, pair_symbol, horizon, save_to_db: true }),
    });

    document.getElementById("pred-output").innerHTML = `
      <div class="grid-2">
        <div class="card">
          <div class="card-header">
            <span class="card-title">Probabilistic Forecast (${p.pair_symbol} — ${p.horizon})</span>
            ${badgeForDir(p.predicted_direction)}
          </div>
          <div class="kpi-value">${p.confidence_tier}</div>
          <div class="kpi-sub">Confidence Score: ${(p.confidence_score * 100).toFixed(1)}% | Regime: ${p.regime.regime_label}</div>
          <div class="prob-bar">
            <div class="prob-bull" style="width:${p.bullish_prob * 100}%"></div>
            <div class="prob-neut" style="width:${p.neutral_prob * 100}%"></div>
            <div class="prob-bear" style="width:${p.bearish_prob * 100}%"></div>
          </div>
          <div class="toolbar mono" style="font-size:12px;">
            <span class="text-green">Bullish: ${(p.bullish_prob * 100).toFixed(1)}%</span>
            <span class="text-amber">Neutral: ${(p.neutral_prob * 100).toFixed(1)}%</span>
            <span class="text-red">Bearish: ${(p.bearish_prob * 100).toFixed(1)}%</span>
          </div>
          <div style="margin-top:12px;font-size:12.5px;">
            <div>Expected Move: <strong class="mono">${p.expected_move_pips} pips</strong> | Expected Volatility: <strong class="mono">${p.expected_volatility_pips} pips</strong></div>
            <p class="text-muted" style="margin-top:8px;">${p.explanation}</p>
          </div>
        </div>

        <div class="card">
          <div class="card-header"><span class="card-title">Evidence & Contradiction Engine</span></div>
          <div style="margin-bottom:12px;">
            <div class="text-green" style="font-weight:600;margin-bottom:4px;">Supporting Evidence</div>
            ${p.supporting_evidence.length ? `<ul style="padding-left:18px;font-size:12.5px;">${p.supporting_evidence.map((s) => `<li>${s}</li>`).join("")}</ul>` : `<div class="text-muted">None identified.</div>`}
          </div>
          <div>
            <div class="text-amber" style="font-weight:600;margin-bottom:4px;">Contradictory Evidence & Uncertainty</div>
            ${p.contradictory_evidence.length ? `<ul style="padding-left:18px;font-size:12.5px;">${p.contradictory_evidence.map((c) => `<li>${c}</li>`).join("")}</ul>` : `<div class="text-muted">No major contradictions detected.</div>`}
          </div>
        </div>
      </div>

      ${
        p.smc_ict && p.smc_ict.available
          ? `
      <div class="card" style="margin-top:16px;">
        <div class="card-header">
          <span class="card-title">SMC / ICT Institutional Confluence (${p.pair_symbol})</span>
          ${badgeForDir(p.smc_ict.smc_bias)}
        </div>
        <div class="grid-4" style="gap:10px;font-size:12.5px;margin-bottom:10px;">
          <div><span class="text-muted">Structure:</span> <strong class="text-cyan">${p.smc_ict.structure}</strong></div>
          <div><span class="text-muted">FVGs (Bull/Bear):</span> <strong class="mono">${p.smc_ict.bullish_fvg_count} / ${p.smc_ict.bearish_fvg_count}</strong></div>
          <div><span class="text-muted">Support:</span> <span class="mono">${p.smc_ict.support_levels.join(", ") || "--"}</span></div>
          <div><span class="text-muted">Resistance:</span> <span class="mono">${p.smc_ict.resistance_levels.join(", ") || "--"}</span></div>
        </div>
        <div class="text-muted" style="font-size:12px;">
          Bullish OB: <span class="mono">${p.smc_ict.nearest_bullish_ob ? `${p.smc_ict.nearest_bullish_ob.low}–${p.smc_ict.nearest_bullish_ob.high}` : "None"}</span> |
          Bearish OB: <span class="mono">${p.smc_ict.nearest_bearish_ob ? `${p.smc_ict.nearest_bearish_ob.low}–${p.smc_ict.nearest_bearish_ob.high}` : "None"}</span> |
          Confluence Score: <strong class="mono text-cyan">${p.smc_ict.confluence_score}</strong>
        </div>
      </div>`
          : ""
      }
    `;
  }

  async function runTimeline() {
    const event_id = Number(document.getElementById("pred-event").value);
    const pair_symbol = document.getElementById("pred-pair").value;
    const res = await ctx.api("/api/predictions/multi-horizon", {
      method: "POST",
      body: JSON.stringify({ event_id, pair_symbol, horizons: HORIZONS }),
    });
    document.getElementById("pred-output").innerHTML = `
      <div class="card">
        <div class="card-header"><span class="card-title">Reaction Timeline AI (${res.pair_symbol})</span></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Horizon</th><th>Direction</th><th>Confidence Tier</th><th>Bull / Neut / Bear</th><th>Exp. Move</th><th>Regime</th></tr></thead>
            <tbody>
              ${res.timeline
                .map(
                  (t) => `
                <tr>
                  <td class="mono" style="font-weight:700;">${t.horizon}</td>
                  <td>${badgeForDir(t.predicted_direction)}</td>
                  <td class="mono">${t.confidence_tier} (${(t.confidence_score * 100).toFixed(0)}%)</td>
                  <td class="mono">${(t.bullish_prob * 100).toFixed(0)}% / ${(t.neutral_prob * 100).toFixed(0)}% / ${(t.bearish_prob * 100).toFixed(0)}%</td>
                  <td class="mono">${t.expected_move_pips}p</td>
                  <td class="mono" style="font-size:11px;">${t.regime.regime_label}</td>
                </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  document.getElementById("btn-run-pred").onclick = runSingle;
  document.getElementById("btn-run-timeline").onclick = runTimeline;
  if (defaultEv) await runSingle();
}

export async function renderReactionReplay(ws, ctx) {
  const newsData = await ctx.api("/api/news?limit=35");
  const defaultEv = ctx.state.selectedEventId || (newsData.items[0] ? newsData.items[0].event_id : null);

  ws.innerHTML = `
    <div class="card">
      <div class="card-header"><span class="card-title">Market Reaction Replay (Timestamped Pre/Post Event Price Action)</span></div>
      <div class="toolbar">
        <select class="select" id="rep-event" style="flex:1;min-width:260px;">
          ${newsData.items.map((n) => `<option value="${n.event_id}" ${n.event_id === defaultEv ? "selected" : ""}>[#${n.event_id}] ${n.title}</option>`).join("")}
        </select>
        <select class="select" id="rep-pair">${PAIRS.map((p) => `<option value="${p}" ${p === ctx.state.selectedPair ? "selected" : ""}>${p}</option>`).join("")}</select>
        <button class="btn btn-primary" id="btn-rep-load">Replay Reaction</button>
      </div>
    </div>
    <div id="rep-output"><div class="state-box">Loading replay...</div></div>
  `;

  async function loadReplay() {
    const evId = document.getElementById("rep-event").value;
    const pair = document.getElementById("rep-pair").value;
    const data = await ctx.api(`/api/replay/${evId}?pair_symbol=${encodeURIComponent(pair)}`);
    const rep = data.replay;
    if (!rep.available) {
      document.getElementById("rep-output").innerHTML = `<div class="state-box">No timestamped price data available for this event.</div>`;
      return;
    }

    const hRows = HORIZONS.map((h) => {
      const info = rep.horizons[h];
      if (!info) return `<tr><td class="mono">${h}</td><td colspan="5" class="text-muted">Interval not supported by stored bars</td></tr>`;
      return `
        <tr>
          <td class="mono" style="font-weight:700;">${h}</td>
          <td>${badgeForDir(info.direction)}</td>
          <td class="mono ${info.move_pips >= 0 ? "text-green" : "text-red"}">${info.move_pips >= 0 ? "+" : ""}${info.move_pips} pips</td>
          <td class="mono text-green">+${info.mfe_pips}p</td>
          <td class="mono text-red">-${info.mae_pips}p</td>
          <td class="mono">${info.volatility_pips}p</td>
        </tr>
      `;
    }).join("");

    document.getElementById("rep-output").innerHTML = `
      <div class="card">
        <div class="card-header">
          <span class="card-title">${data.headline}</span>
          <span class="pill pill-cyan">${data.data_mode} | Entry: ${rep.entry_price}</span>
        </div>
        <div id="rep-chart"></div>
        <div class="toolbar" style="margin-top:10px;font-size:12px;">
          <span class="pill">Pre-Event Vol: ${rep.pre_event_volatility_pips}p</span>
          <span class="pill pill-cyan">Post-Event Vol: ${rep.post_event_volatility_pips}p</span>
        </div>
      </div>
      <div class="card" style="margin-top:16px;">
        <div class="card-header"><span class="card-title">Multi-Horizon Actual Reaction Breakdown</span></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Horizon</th><th>Direction</th><th>Net Move</th><th>MFE</th><th>MAE</th><th>Range Vol</th></tr></thead>
            <tbody>${hRows}</tbody>
          </table>
        </div>
      </div>
    `;
    renderReactionLineChart(document.getElementById("rep-chart"), rep.series, pair);
  }

  document.getElementById("btn-rep-load").onclick = loadReplay;
  if (defaultEv) await loadReplay();
}

export async function renderAuditLab(ws, ctx) {
  const data = await ctx.api("/api/audit/predictions?limit=120");
  const m = data.live_audit_metrics;

  ws.innerHTML = `
    <div class="simple-callout">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;">
        <div>
          <strong class="text-cyan">Quick Ask ForexNews AI:</strong>
          <span class="text-muted" style="font-size:12.5px;">Ask anything about live market hours, news impact, currency pairs, or AI accuracy.</span>
        </div>
        <div class="toolbar" style="flex:1;max-width:520px;">
          <input class="input" id="cc-quick-q" style="flex:1;min-width:180px;" placeholder="e.g. Is the market open? Why is EUR/USD bearish?" />
          <button class="btn btn-primary btn-sm" id="cc-quick-ask">Ask AI</button>
        </div>
      </div>
      <div id="cc-quick-ans" style="display:none;margin-top:10px;font-size:13px;padding-top:8px;border-top:1px solid var(--border-subtle);"></div>
    </div>

    <div class="grid-4">
      <div class="card">
        <div class="card-title">Directional Accuracy</div>
        <div class="kpi-value text-cyan">${m.status === "OK" ? `${(m.directional_accuracy * 100).toFixed(1)}%` : "INSUFFICIENT"}</div>
        <div class="kpi-sub">${m.evaluated_predictions ?? 0} evaluated / ${data.counts.total} total</div>
      </div>
      <div class="card">
        <div class="card-title">Decisive Win Rate</div>
        <div class="kpi-value text-green">${m.status === "OK" ? `${(m.decisive_win_rate * 100).toFixed(1)}%` : "N/A"}</div>
        <div class="kpi-sub">Bullish & Bearish calls only</div>
      </div>
      <div class="card">
        <div class="card-title">Prediction Coverage</div>
        <div class="kpi-value">${m.status === "OK" ? `${(m.coverage * 100).toFixed(1)}%` : "N/A"}</div>
        <div class="kpi-sub">Abstained on low-evidence events</div>
      </div>
      <div class="card">
        <div class="card-title">Macro F1 / Brier Score</div>
        <div class="kpi-value">${m.status === "OK" ? `${(m.f1_macro * 100).toFixed(1)}%` : "N/A"}</div>
        <div class="kpi-sub">Brier Score: ${m.brier_score ?? "N/A"}</div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header"><span class="card-title">Model Comparison (Untouched Chronological Test Set)</span></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Model</th><th>Test Accuracy</th><th>Decisive Win Rate</th><th>Macro F1</th><th>Brier</th></tr></thead>
            <tbody>
              ${(data.model_comparison || [])
                .map(
                  (mc) => `
                <tr>
                  <td class="mono" style="font-weight:600;">${mc.model_name}</td>
                  <td class="mono text-cyan">${(mc.test.directional_accuracy * 100).toFixed(1)}%</td>
                  <td class="mono">${(mc.test.decisive_win_rate * 100).toFixed(1)}%</td>
                  <td class="mono">${(mc.test.f1_macro * 100).toFixed(1)}%</td>
                  <td class="mono">${mc.test.brier_score}</td>
                </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><span class="card-title">Confusion Matrix (Evaluated Predictions)</span></div>
        <div id="audit-cm"></div>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <span class="card-title">Evaluated Prediction Ledger (Immutable Forecasts vs Actual Outcomes)</span>
        <span class="pill">Correct: ${data.counts.correct} | Incorrect: ${data.counts.incorrect} | Neutral: ${data.counts.neutral} | Abstained: ${data.counts.inconclusive_or_pending}</span>
      </div>
      <div class="table-wrap" style="max-height:380px;overflow-y:auto;">
        <table>
          <thead><tr><th>Headline</th><th>Pair</th><th>Predicted</th><th>Confidence</th><th>Actual</th><th>Move</th><th>Net (Spread)</th><th>Status</th></tr></thead>
          <tbody>
            ${data.records
              .map(
                (r) => `
              <tr>
                <td>${r.headline.slice(0, 54)}...</td>
                <td class="mono">${r.pair_symbol}</td>
                <td>${badgeForDir(r.predicted_direction)}</td>
                <td class="mono">${(r.confidence_score * 100).toFixed(0)}%</td>
                <td class="mono">${r.actual_direction ?? "--"}</td>
                <td class="mono">${r.actual_return_pips !== null ? `${r.actual_return_pips >= 0 ? "+" : ""}${r.actual_return_pips}p` : "--"}</td>
                <td class="mono">${r.net_return_after_spread_pips !== null ? `${r.net_return_after_spread_pips >= 0 ? "+" : ""}${r.net_return_after_spread_pips}p` : "--"}</td>
                <td><span class="pill ${r.outcome_status === "CORRECT" ? "pill-green" : r.outcome_status === "INCORRECT" ? "pill-red" : "pill-amber"}">${r.outcome_status}</span></td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  if (m.confusion_matrix) {
    renderConfusionMatrix(document.getElementById("audit-cm"), m.confusion_matrix);
  }
}

export async function renderNewsExplainer(ws, ctx) {
  const newsData = await ctx.api("/api/news?limit=25");
  const defaultEv = ctx.state.selectedEventId || (newsData.items[0] ? newsData.items[0].event_id : null);

  ws.innerHTML = `
    <div class="card">
      <div class="card-header"><span class="card-title">AI News Explainer (Evidence-Grounded Assistant)</span></div>
      <div class="toolbar" style="margin-bottom:10px;">
        <select class="select" id="exp-event" style="flex:1;min-width:260px;">
          ${newsData.items.map((n) => `<option value="${n.event_id}" ${n.event_id === defaultEv ? "selected" : ""}>[#${n.event_id}] ${n.title}</option>`).join("")}
        </select>
        <select class="select" id="exp-pair">${PAIRS.map((p) => `<option value="${p}" ${p === ctx.state.selectedPair ? "selected" : ""}>${p}</option>`).join("")}</select>
      </div>
      <div class="toolbar" style="margin-bottom:10px;">
        <button class="btn btn-sm quick-q">Why could this news affect EUR/USD?</button>
        <button class="btn btn-sm quick-q">What happened in similar historical events?</button>
        <button class="btn btn-sm quick-q">Why is the USD prediction bearish despite positive news?</button>
        <button class="btn btn-sm quick-q">Which currencies are indirectly affected?</button>
      </div>
      <div class="toolbar">
        <input class="input" id="exp-q" style="flex:1;" placeholder="Ask any question grounded in stored news, prices & predictions..." />
        <button class="btn btn-primary" id="btn-exp-ask">Ask AI Explainer</button>
      </div>
    </div>
    <div id="exp-answer" class="card"><div class="state-box">Ask a question above to receive an evidence-cited explanation.</div></div>
  `;

  async function ask() {
    const question = document.getElementById("exp-q").value.trim();
    if (!question) return;
    const event_id = Number(document.getElementById("exp-event").value);
    const pair_symbol = document.getElementById("exp-pair").value;
    const res = await ctx.api("/api/explainer/ask", {
      method: "POST",
      body: JSON.stringify({ question, event_id, pair_symbol }),
    });
    document.getElementById("exp-answer").innerHTML = `
      <div class="card-header"><span class="card-title">Grounded Explanation</span></div>
      <p style="font-size:14.5px;margin-bottom:12px;">${res.answer}</p>
      ${res.video_url ? `<video src="${res.video_url}" controls autoplay playsinline style="max-width:360px;width:100%;border-radius:10px;border:1px solid var(--border-cyan);margin-bottom:12px;display:block;"></video>` : ""}
      ${res.image_url ? `<img src="${res.image_url}" alt="Off-topic response" style="max-width:300px;width:100%;border-radius:10px;border:1px solid var(--border-cyan);margin-bottom:12px;display:block;" />` : ""}
      ${res.audio_url ? `<audio src="${res.audio_url}" autoplay controls style="margin-bottom:12px;width:100%;max-width:300px;display:block;"></audio>` : ""}
      ${res.citations && res.citations.length ? `<div class="card-title" style="margin-bottom:6px;">Citations</div><ul style="padding-left:18px;font-size:12px;color:var(--text-secondary);">${res.citations.map((c) => `<li>${c}</li>`).join("")}</ul>` : ""}
    `;
  }

  document.getElementById("btn-exp-ask").onclick = ask;
  ws.querySelectorAll(".quick-q").forEach((b) => {
    b.onclick = () => {
      document.getElementById("exp-q").value = b.textContent;
      ask();
    };
  });
}

export async function renderWatchlist(ws, ctx) {
  const data = await ctx.api("/api/watchlist");
  ws.innerHTML = `
    <div class="grid-2">
      <div class="card">
        <div class="card-header"><span class="card-title">Watchlists</span></div>
        <div class="toolbar" style="margin-bottom:12px;">
          <input class="input" id="wl-name" placeholder="New Watchlist Name" />
          <button class="btn btn-primary" id="btn-add-wl">Create</button>
        </div>
        ${data.watchlists
          .map(
            (w) => `
          <div class="feed-item" style="margin-bottom:8px;">
            <div style="font-weight:600;">${w.name}</div>
            <div class="text-muted" style="font-size:12px;">Pairs: ${w.pairs.join(", ")} | Currencies: ${w.currencies.join(", ")}</div>
          </div>`
          )
          .join("")}
      </div>

      <div class="card">
        <div class="card-header"><span class="card-title">Alert Rules</span></div>
        <div class="toolbar" style="margin-bottom:12px;">
          <input class="input" id="al-name" placeholder="Alert Rule Name" />
          <select class="select" id="al-pair"><option value="ALL">ALL</option>${PAIRS.map((p) => `<option value="${p}">${p}</option>`).join("")}</select>
          <button class="btn btn-primary" id="btn-add-al">Add Alert</button>
        </div>
        ${data.alerts
          .map(
            (a) => `
          <div class="feed-item" style="margin-bottom:8px;display:flex;justify-content:space-between;align-items:center;">
            <div>
              <div style="font-weight:600;">${a.name}</div>
              <div class="text-muted" style="font-size:12px;">Pair: ${a.pair_symbol} | Min Impact: ${a.min_impact} | Min Conf: ${(a.min_confidence * 100).toFixed(0)}%</div>
            </div>
            <button class="btn btn-sm del-alert" data-id="${a.id}">Delete</button>
          </div>`
          )
          .join("")}
      </div>
    </div>

    <div class="card">
      <div class="card-header"><span class="card-title">Saved Events (${data.saved_events.length})</span></div>
      ${data.saved_events.length ? data.saved_events.map((s) => `<div class="feed-item" style="margin-bottom:8px;"><strong>${s.title}</strong><div class="text-muted" style="font-size:12px;">${s.notes || "Saved for review"}</div></div>`).join("") : `<div class="state-box">No saved events yet. Click any news headline to save it.</div>`}
    </div>
  `;

  document.getElementById("btn-add-wl").onclick = async () => {
    const name = document.getElementById("wl-name").value.trim();
    if (!name) return;
    await ctx.api("/api/watchlist", { method: "POST", body: JSON.stringify({ name, pairs: ["EUR/USD", "USD/JPY"], currencies: ["USD", "EUR"] }) });
    renderWatchlist(ws, ctx);
  };
  document.getElementById("btn-add-al").onclick = async () => {
    const name = document.getElementById("al-name").value.trim();
    const pair_symbol = document.getElementById("al-pair").value;
    if (!name) return;
    await ctx.api("/api/alerts", { method: "POST", body: JSON.stringify({ name, pair_symbol }) });
    renderWatchlist(ws, ctx);
  };
  ws.querySelectorAll(".del-alert").forEach((b) => {
    b.onclick = async () => {
      await ctx.api(`/api/alerts/${b.dataset.id}`, { method: "DELETE" });
      renderWatchlist(ws, ctx);
    };
  });
}

export async function renderSystemHealth(ws, ctx) {
  const h = await ctx.api("/api/health/system");
  ws.innerHTML = `
    <div class="grid-3">
      <div class="card">
        <div class="card-title">Database Status</div>
        <div class="kpi-value text-green">${h.database.status}</div>
        <div class="kpi-sub">${h.database.engine} | ${h.database.articles} articles | ${h.database.price_bars} bars</div>
      </div>
      <div class="card">
        <div class="card-title">Active ML Model</div>
        <div class="kpi-value text-cyan" style="font-size:18px;">${h.model.version_tag || "Untrained"}</div>
        <div class="kpi-sub">Train/Val/Test: ${h.model.train_samples}/${h.model.val_samples}/${h.model.test_samples}</div>
      </div>
      <div class="card">
        <div class="card-title">Data Freshness</div>
        <div class="kpi-value" style="font-size:16px;">${h.app_mode} MODE</div>
        <div class="kpi-sub">Latest News: ${h.data_freshness.latest_news_at?.slice(0, 16) || "--"}</div>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <span class="card-title">External Data Adapters</span>
        <button class="btn btn-sm btn-primary" id="btn-sync-live">Sync Live Feeds</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Adapter</th><th>Configured</th><th>Status</th><th>Detail</th></tr></thead>
          <tbody>
            ${h.adapters.map((a) => `<tr><td style="font-weight:600;">${a.name}</td><td class="mono">${a.configured ? "YES" : "NO"}</td><td><span class="pill pill-cyan">${a.status}</span></td><td class="text-muted">${a.detail}</td></tr>`).join("")}
          </tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <div class="card-header"><span class="card-title">Recent System Logs</span></div>
      <div class="mono" style="font-size:11.5px;max-height:240px;overflow-y:auto;background:var(--bg-panel);padding:10px;border-radius:8px;">
        ${h.recent_logs.length ? h.recent_logs.map((l) => `<div>[${l.level}] ${l.message}</div>`).join("") : "No recent log entries."}
      </div>
    </div>
  `;

  document.getElementById("btn-sync-live").onclick = async () => {
    const res = await ctx.api("/api/health/sync-live", { method: "POST" });
    alert(`Sync complete (${res.app_mode}): fetched ${res.fetched}, inserted ${res.synced} new articles.`);
    renderSystemHealth(ws, ctx);
  };
}
