// Self-contained institutional SVG chart renderers + TradingView-style interactive chart

export function renderCurrencyStrengthBars(container, items) {
  if (!items || !items.length) {
    container.innerHTML = `<div class="state-box">No currency strength data available.</div>`;
    return;
  }
  container.innerHTML = items
    .map((item) => {
      const pct = Math.max(5, Math.min(95, item.strength_index));
      const cls = item.change_24h_pct >= 0 ? "var(--emerald)" : "var(--rose)";
      return `
        <div style="display:grid;grid-template-columns:46px 1fr 68px;align-items:center;gap:10px;margin-bottom:8px;">
          <span class="mono" style="font-weight:700;">${item.currency}</span>
          <div style="height:8px;background:var(--bg-panel);border-radius:999px;overflow:hidden;">
            <div style="width:${pct}%;height:100%;background:${cls};border-radius:999px;"></div>
          </div>
          <span class="mono" style="text-align:right;font-size:12px;color:${cls};">${item.strength_index} (${item.change_24h_pct >= 0 ? "+" : ""}${item.change_24h_pct}%)</span>
        </div>
      `;
    })
    .join("");
}

export function renderReactionLineChart(container, series, pairSymbol) {
  if (!series || series.length < 2) {
    container.innerHTML = `<div class="state-box">Insufficient timestamped price bars for ${pairSymbol}.</div>`;
    return;
  }
  const width = 760;
  const height = 260;
  const pad = { top: 20, right: 20, bottom: 28, left: 56 };
  const vals = series.map((s) => s.pips_from_event);
  const minV = Math.min(...vals, -5);
  const maxV = Math.max(...vals, 5);
  const span = maxV - minV || 1;

  const xAt = (i) => pad.left + (i / (series.length - 1)) * (width - pad.left - pad.right);
  const yAt = (v) => pad.top + ((maxV - v) / span) * (height - pad.top - pad.bottom);

  const eventIdx = Math.max(0, series.findIndex((s) => s.is_post_event));
  const zeroY = yAt(0);
  const evX = xAt(eventIdx);

  const points = series.map((s, i) => `${xAt(i).toFixed(1)},${yAt(s.pips_from_event).toFixed(1)}`).join(" ");
  const lastPip = vals[vals.length - 1];
  const strokeColor = lastPip >= 0 ? "#10b981" : "#f43f5e";

  container.innerHTML = `
    <svg viewBox="0 0 ${width} ${height}" style="width:100%;height:auto;background:var(--bg-panel);border-radius:8px;border:1px solid var(--border-subtle);">
      <line x1="${pad.left}" y1="${zeroY}" x2="${width - pad.right}" y2="${zeroY}" stroke="rgba(148,163,184,0.3)" stroke-dasharray="4 4" />
      <line x1="${evX}" y1="${pad.top}" x2="${evX}" y2="${height - pad.bottom}" stroke="#22d3ee" stroke-width="1.5" stroke-dasharray="4 3" />
      <text x="${evX + 6}" y="${pad.top + 12}" fill="#22d3ee" font-size="11" font-family="monospace">EVENT T=0</text>
      <text x="8" y="${yAt(maxV) + 4}" fill="#94a3b8" font-size="10" font-family="monospace">${maxV.toFixed(1)}p</text>
      <text x="8" y="${zeroY + 4}" fill="#94a3b8" font-size="10" font-family="monospace">0.0p</text>
      <text x="8" y="${yAt(minV) + 4}" fill="#94a3b8" font-size="10" font-family="monospace">${minV.toFixed(1)}p</text>
      <polyline fill="none" stroke="${strokeColor}" stroke-width="2.4" points="${points}" />
      <circle cx="${xAt(series.length - 1)}" cy="${yAt(lastPip)}" r="4" fill="${strokeColor}" />
      <text x="${width - pad.right - 110}" y="${height - 8}" fill="#94a3b8" font-size="10" font-family="monospace">${pairSymbol} Net: ${lastPip >= 0 ? "+" : ""}${lastPip.toFixed(1)} pips</text>
    </svg>
  `;
}

export function renderConfusionMatrix(container, cm) {
  if (!cm || cm.length !== 3) {
    container.innerHTML = `<div class="state-box">Confusion matrix unavailable.</div>`;
    return;
  }
  const labels = ["BEARISH", "NEUTRAL", "BULLISH"];
  const rows = cm
    .map(
      (row, i) => `
      <tr>
        <th class="mono">${labels[i]}</th>
        ${row
          .map(
            (val, j) =>
              `<td class="mono" style="text-align:center;font-weight:700;background:${
                i === j ? "rgba(34,211,238,0.16)" : "rgba(148,163,184,0.04)"
              };color:${i === j ? "var(--cyan)" : "var(--text-secondary)"};">${val}</td>`
          )
          .join("")}
      </tr>`
    )
    .join("");

  container.innerHTML = `
    <table>
      <thead>
        <tr>
          <th>Actual \\ Pred</th>
          <th style="text-align:center;">BEARISH</th>
          <th style="text-align:center;">NEUTRAL</th>
          <th style="text-align:center;">BULLISH</th>
        </tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
  `;
}

function fmtPrice(p, pair) {
  if (p === null || p === undefined) return "--";
  if (pair.includes("XAU")) return Number(p).toFixed(2);
  if (pair.includes("JPY")) return Number(p).toFixed(3);
  return Number(p).toFixed(5);
}

export function renderCandlestickChart(container, chartData, tvState) {
  const allCandles = chartData?.candles || [];
  if (allCandles.length < 2) {
    container.innerHTML = `<div class="state-box">No candle data available for ${chartData?.pair_symbol || "pair"}.</div>`;
    return;
  }

  const zoomCount = Math.max(15, Math.min(allCandles.length, tvState.zoomCount || 50));
  const candles = allCandles.slice(-zoomCount);
  const pair = chartData.pair_symbol || "EUR/USD";

  const width = 820;
  const height = 340;
  const pad = { top: 24, right: 108, bottom: 26, left: 16 };
  const setup = chartData.trade_setup || {};

  const cLows = candles.map((c) => c.low);
  const cHighs = candles.map((c) => c.high);
  let minP = Math.min(...cLows);
  let maxP = Math.max(...cHighs);
  const rawSpan = maxP - minP || (minP * 0.002) || 0.001;
  minP -= rawSpan * 0.14;
  maxP += rawSpan * 0.14;
  const span = maxP - minP || 0.001;

  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const yAt = (p) => Math.max(pad.top, Math.min(height - pad.bottom, pad.top + ((maxP - p) / span) * plotH));
  const priceAtY = (y) => maxP - ((y - pad.top) / plotH) * span;
  const stepX = plotW / candles.length;
  const bodyW = Math.max(4, Math.min(12, stepX * 0.65));

  // Grid lines
  const gridSvg = [0.2, 0.4, 0.6, 0.8]
    .map((f) => {
      const y = pad.top + f * plotH;
      const pVal = priceAtY(y);
      return `
        <line x1="${pad.left}" y1="${y.toFixed(1)}" x2="${width - pad.right}" y2="${y.toFixed(1)}" stroke="rgba(148,163,184,0.10)" />
        <text x="${width - pad.right + 6}" y="${(y + 3).toFixed(1)}" fill="#64748b" font-size="9.5" font-family="monospace">${fmtPrice(pVal, pair)}</text>
      `;
    })
    .join("");

  const candlesSvg = candles
    .map((c, i) => {
      const cx = pad.left + (i + 0.5) * stepX;
      const isUp = c.close >= c.open;
      const col = isUp ? "#10b981" : "#f43f5e";
      const yTop = yAt(Math.max(c.open, c.close));
      const yBot = yAt(Math.min(c.open, c.close));
      const h = Math.max(2, yBot - yTop);
      return `
        <line x1="${cx.toFixed(1)}" y1="${yAt(c.high).toFixed(1)}" x2="${cx.toFixed(1)}" y2="${yAt(c.low).toFixed(1)}" stroke="${col}" stroke-width="1.3" />
        <rect x="${(cx - bodyW / 2).toFixed(1)}" y="${yTop.toFixed(1)}" width="${bodyW.toFixed(1)}" height="${h.toFixed(1)}" fill="${col}" rx="1" />
      `;
    })
    .join("");

  const lineOverlay = (price, color, label) => {
    if (!price) return "";
    const y = yAt(price).toFixed(1);
    return `
      <line x1="${pad.left}" y1="${y}" x2="${width - pad.right}" y2="${y}" stroke="${color}" stroke-width="1.4" stroke-dasharray="5 3" />
      <rect x="${width - pad.right + 4}" y="${Number(y) - 9}" width="98" height="18" rx="4" fill="#0b1120" stroke="${color}" stroke-width="1" />
      <text x="${width - pad.right + 8}" y="${Number(y) + 3}" fill="${color}" font-size="9.5" font-family="monospace">${label}: ${fmtPrice(price, pair)}</text>
    `;
  };

  // User drawings (H-Lines, Trendlines, Long/Short boxes)
  const drawingsSvg = (tvState.drawings || [])
    .map((d) => {
      if (d.type === "hline") {
        return lineOverlay(d.price, "#f59e0b", "LINE");
      }
      if (d.type === "trend") {
        return `<line x1="${d.x1}" y1="${yAt(d.p1)}" x2="${d.x2}" y2="${yAt(d.p2)}" stroke="#22d3ee" stroke-width="2" />`;
      }
      if (d.type === "long" || d.type === "short") {
        const yEntry = yAt(d.entry);
        const yTp = yAt(d.tp);
        const ySl = yAt(d.sl);
        const x0 = Math.max(pad.left, d.x);
        const boxW = Math.max(80, width - pad.right - x0);
        const tpTop = Math.min(yEntry, yTp);
        const tpH = Math.max(4, Math.abs(yTp - yEntry));
        const slTop = Math.min(yEntry, ySl);
        const slH = Math.max(4, Math.abs(ySl - yEntry));
        return `
          <rect x="${x0}" y="${tpTop}" width="${boxW}" height="${tpH}" fill="rgba(16,185,129,0.18)" stroke="#10b981" stroke-width="1" />
          <rect x="${x0}" y="${slTop}" width="${boxW}" height="${slH}" fill="rgba(244,63,94,0.18)" stroke="#f43f5e" stroke-width="1" />
          <line x1="${x0}" y1="${yEntry}" x2="${x0 + boxW}" y2="${yEntry}" stroke="#22d3ee" stroke-width="1.5" />
          <text x="${x0 + 6}" y="${tpTop + 12}" fill="#10b981" font-size="9.5" font-family="monospace">${d.type.toUpperCase()} TP ${fmtPrice(d.tp, pair)} (R:R 1:2)</text>
          <text x="${x0 + 6}" y="${slTop + slH - 4}" fill="#f43f5e" font-size="9.5" font-family="monospace">SL ${fmtPrice(d.sl, pair)}</text>
        `;
      }
      return "";
    })
    .join("");

  const smcOverlay = tvState.showSmc
    ? `${lineOverlay(setup.entry, "#22d3ee", "ENTRY")}${lineOverlay(setup.sl, "#f43f5e", "SL")}${lineOverlay(setup.tp, "#10b981", "TP")}`
    : "";

  container.innerHTML = `
    <div style="position:relative;">
      <div id="tv-ohlc-hud" class="mono" style="font-size:11px;color:var(--text-secondary);margin-bottom:6px;min-height:16px;">
        Hover candles for OHLC • Tool: <strong class="text-cyan">${(tvState.tool || "crosshair").toUpperCase()}</strong>
      </div>
      <svg id="tv-svg" viewBox="0 0 ${width} ${height}" style="width:100%;height:auto;background:var(--bg-panel);border-radius:8px;border:1px solid var(--border-subtle);cursor:${tvState.tool === "crosshair" ? "crosshair" : "cell"};">
        ${gridSvg}
        ${candlesSvg}
        ${smcOverlay}
        ${drawingsSvg}
        <line id="tv-ch-x" x1="0" y1="0" x2="0" y2="0" stroke="rgba(34,211,238,0.45)" stroke-dasharray="3 3" visibility="hidden" />
        <line id="tv-ch-y" x1="0" y1="0" x2="0" y2="0" stroke="rgba(34,211,238,0.45)" stroke-dasharray="3 3" visibility="hidden" />
        <text x="${pad.left}" y="${height - 6}" fill="#94a3b8" font-size="10" font-family="monospace">${pair} (${chartData.interval}) • ${chartData.source} • ${chartData.market_status?.status_label || ""}</text>
      </svg>
    </div>
  `;

  const svg = container.querySelector("#tv-svg");
  const hud = container.querySelector("#tv-ohlc-hud");
  const chX = container.querySelector("#tv-ch-x");
  const chY = container.querySelector("#tv-ch-y");

  function getSvgCoords(evt) {
    const rect = svg.getBoundingClientRect();
    const x = ((evt.clientX - rect.left) / rect.width) * width;
    const y = ((evt.clientY - rect.top) / rect.height) * height;
    return { x, y };
  }

  svg.addEventListener("mousemove", (evt) => {
    const { x, y } = getSvgCoords(evt);
    const idx = Math.max(0, Math.min(candles.length - 1, Math.floor((x - pad.left) / stepX)));
    const c = candles[idx];
    const pHover = priceAtY(y);
    chX.setAttribute("x1", pad.left);
    chX.setAttribute("x2", width - pad.right);
    chX.setAttribute("y1", y);
    chX.setAttribute("y2", y);
    chX.setAttribute("visibility", "visible");
    chY.setAttribute("x1", x);
    chY.setAttribute("x2", x);
    chY.setAttribute("y1", pad.top);
    chY.setAttribute("y2", height - pad.bottom);
    chY.setAttribute("visibility", "visible");
    hud.innerHTML = `${c.time} | O:<strong>${fmtPrice(c.open, pair)}</strong> H:<strong>${fmtPrice(c.high, pair)}</strong> L:<strong>${fmtPrice(c.low, pair)}</strong> C:<strong>${fmtPrice(c.close, pair)}</strong> | Cursor: <span class="text-cyan">${fmtPrice(pHover, pair)}</span>`;
  });

  svg.addEventListener("mouseleave", () => {
    chX.setAttribute("visibility", "hidden");
    chY.setAttribute("visibility", "hidden");
  });

  svg.addEventListener("click", (evt) => {
    const { x, y } = getSvgCoords(evt);
    const clickedPrice = priceAtY(y);
    const tool = tvState.tool || "crosshair";
    const stepRisk = rawSpan * 0.25;

    if (tool === "hline") {
      tvState.drawings.push({ type: "hline", price: clickedPrice });
      renderCandlestickChart(container, chartData, tvState);
    } else if (tool === "trend") {
      if (!tvState.pendingTrend) {
        tvState.pendingTrend = { x1: x, p1: clickedPrice };
        hud.innerHTML = `<span class="text-cyan">Trendline: Click second point on chart...</span>`;
      } else {
        tvState.drawings.push({
          type: "trend",
          x1: tvState.pendingTrend.x1,
          p1: tvState.pendingTrend.p1,
          x2: x,
          p2: clickedPrice,
        });
        tvState.pendingTrend = null;
        renderCandlestickChart(container, chartData, tvState);
      }
    } else if (tool === "long") {
      tvState.drawings.push({
        type: "long",
        x,
        entry: clickedPrice,
        sl: clickedPrice - stepRisk,
        tp: clickedPrice + stepRisk * 2.0,
      });
      renderCandlestickChart(container, chartData, tvState);
    } else if (tool === "short") {
      tvState.drawings.push({
        type: "short",
        x,
        entry: clickedPrice,
        sl: clickedPrice + stepRisk,
        tp: clickedPrice - stepRisk * 2.0,
      });
      renderCandlestickChart(container, chartData, tvState);
    }
  });
}
