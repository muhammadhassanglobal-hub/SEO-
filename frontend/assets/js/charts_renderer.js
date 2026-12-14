/* ==========================================================================
   ZERO-DEPENDENCY SVG & CANVAS CHARTS RENDERER (RANKINGS & TECHNICAL HEALTH)
   ========================================================================== */

(function () {
  window.SEOAgent = window.SEOAgent || {};

  function renderTrafficTrendSVG(containerId, points) {
    const el = document.getElementById(containerId);
    if (!el) return;
    if (!points || !points.length) {
      el.innerHTML = `<div class="card-subtitle">No GSC trend data loaded yet.</div>`;
      return;
    }

    const w = 560;
    const h = 190;
    const padX = 36;
    const padY = 24;
    const maxClicks = Math.max(...points.map((p) => p.clicks), 10);

    const coords = points.map((p, idx) => {
      const x = padX + (idx / Math.max(1, points.length - 1)) * (w - padX * 2);
      const y = h - padY - (p.clicks / maxClicks) * (h - padY * 2);
      return { x: Math.round(x), y: Math.round(y), label: p.day, clicks: p.clicks };
    });

    const polyPoints = coords.map((c) => `${c.x},${c.y}`).join(" ");
    const areaPoints = `${coords[0].x},${h - padY} ${polyPoints} ${coords[coords.length - 1].x},${h - padY}`;

    const dotsSvg = coords
      .map(
        (c) =>
          `<g>` +
          `<circle cx="${c.x}" cy="${c.y}" r="4" fill="#10b981" />` +
          `<text x="${c.x}" y="${h - 6}" fill="#94a3b8" font-size="10" text-anchor="middle">${c.label}</text>` +
          `</g>`
      )
      .join("");

    el.innerHTML = `
      <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:195px;display:block;">
        <defs>
          <linearGradient id="seoClicksGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#10b981" stop-opacity="0.36"/>
            <stop offset="100%" stop-color="#10b981" stop-opacity="0.0"/>
          </linearGradient>
        </defs>
        <line x1="${padX}" y1="${h - padY}" x2="${w - padX}" y2="${h - padY}" stroke="rgba(148,163,184,0.2)" />
        <polygon points="${areaPoints}" fill="url(#seoClicksGrad)" />
        <polyline fill="none" stroke="#10b981" stroke-width="2.6" points="${polyPoints}" />
        ${dotsSvg}
      </svg>
    `;
  }

  function renderAuditBreakdownBars(containerId, summary) {
    const el = document.getElementById(containerId);
    if (!el) return;

    const rows = [
      { label: "Broken Links (404)", count: summary.broken || 0, color: "#f43f5e" },
      { label: "Redirect Chains (301/302)", count: summary.redirects || 0, color: "#f59e0b" },
      { label: "Missing Image Alt Tags", count: summary.missingAlts || 0, color: "#06b6d4" },
      { label: "Duplicate / Missing Metas", count: summary.dupMetas || 0, color: "#818cf8" },
      { label: "JSON-LD Schemas Ready", count: summary.schemas || 0, color: "#10b981" },
    ];
    const maxCount = Math.max(...rows.map((r) => r.count), 1);

    el.innerHTML = rows
      .map((r) => {
        const pct = Math.min(100, Math.round((r.count / maxCount) * 100));
        return `
          <div style="margin-bottom:11px;">
            <div style="display:flex;justify-content:space-between;font-size:12.5px;margin-bottom:4px;">
              <span>${r.label}</span>
              <strong style="color:${r.color};">${r.count}</strong>
            </div>
            <div style="height:7px;background:#090d16;border-radius:999px;overflow:hidden;">
              <div style="width:${pct}%;height:100%;background:${r.color};border-radius:999px;"></div>
            </div>
          </div>
        `;
      })
      .join("");
  }

  window.SEOAgent.charts = {
    renderTrafficTrendSVG,
    renderAuditBreakdownBars,
  };
})();
