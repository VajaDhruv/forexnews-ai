// Interactive SVG Cross-Currency Impact Network

export function renderCrossCurrencyGraph(container, networkData, onPairClick) {
  if (!networkData || !networkData.nodes || !networkData.nodes.length) {
    container.innerHTML = `<div class="state-box">No network data available.</div>`;
    return;
  }

  const width = 720;
  const height = 400;
  const cx = width / 2;
  const cy = height / 2;
  const radius = 148;

  const primary = networkData.primary_currency;
  const others = networkData.nodes.filter((n) => n.id !== primary);
  const positions = {};

  const primaryNode = networkData.nodes.find((n) => n.id === primary) || networkData.nodes[0];
  positions[primaryNode.id] = { x: cx, y: cy, node: primaryNode };

  others.forEach((n, idx) => {
    const angle = (idx / others.length) * Math.PI * 2 - Math.PI / 2;
    positions[n.id] = {
      x: cx + radius * Math.cos(angle),
      y: cy + radius * Math.sin(angle),
      node: n,
    };
  });

  const edgesSvg = networkData.edges
    .map((e) => {
      const p1 = positions[e.source];
      const p2 = positions[e.target];
      if (!p1 || !p2) return "";
      const isCausal = e.evidence_type === "CAUSAL_DIRECT";
      const color = isCausal ? "#22d3ee" : e.evidence_type === "INDIRECT_CORRELATION" ? "#f59e0b" : "#475569";
      const dash = isCausal ? "" : `stroke-dasharray="5 4"`;
      const sw = Math.max(1.2, e.impact_intensity * 3.5);
      const mx = (p1.x + p2.x) / 2;
      const my = (p1.y + p2.y) / 2;
      return `
        <g class="net-edge" data-pair="${e.pair_symbol}" style="cursor:pointer;">
          <line x1="${p1.x}" y1="${p1.y}" x2="${p2.x}" y2="${p2.y}" stroke="${color}" stroke-width="${sw}" ${dash} opacity="0.75" />
          <rect x="${mx - 28}" y="${my - 9}" width="56" height="18" rx="4" fill="#0b1120" stroke="${color}" stroke-width="0.8" />
          <text x="${mx}" y="${my + 3}" text-anchor="middle" fill="#e2e8f0" font-size="9.5" font-family="monospace">${e.pair_symbol}</text>
        </g>
      `;
    })
    .join("");

  const nodesSvg = Object.values(positions)
    .map(({ x, y, node }) => {
      const r = node.id === primary ? 28 : 21;
      const fill =
        node.role === "DIRECT_PRIMARY"
          ? "#06b6d4"
          : node.role === "DIRECT_SECONDARY"
          ? "#10b981"
          : node.role === "INDIRECT_SPILLOVER"
          ? "#f59e0b"
          : "#334155";
      const textCol = node.role === "DIRECT_PRIMARY" ? "#041019" : "#f8fafc";
      return `
        <g>
          <circle cx="${x}" cy="${y}" r="${r}" fill="${fill}" stroke="#0b1120" stroke-width="3" />
          <text x="${x}" y="${y + 4}" text-anchor="middle" fill="${textCol}" font-size="12" font-weight="700" font-family="monospace">${node.id}</text>
        </g>
      `;
    })
    .join("");

  container.innerHTML = `
    <svg viewBox="0 0 ${width} ${height}" style="width:100%;height:auto;background:var(--bg-panel);border-radius:8px;border:1px solid var(--border-subtle);">
      ${edgesSvg}
      ${nodesSvg}
    </svg>
    <div style="display:flex;gap:16px;margin-top:8px;font-size:11.5px;color:var(--text-secondary);">
      <span><span class="text-cyan">━━</span> Direct Causal Exposure</span>
      <span><span class="text-amber">┄┄</span> Indirect Historical Correlation</span>
      <span>Click any pair badge to open detailed prediction analysis.</span>
    </div>
  `;

  container.querySelectorAll(".net-edge").forEach((el) => {
    el.addEventListener("click", () => {
      const pair = el.getAttribute("data-pair");
      if (pair && onPairClick) onPairClick(pair);
    });
  });
}
