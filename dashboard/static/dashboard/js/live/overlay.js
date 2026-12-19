/* Lapisan hasil deteksi di atas video: zona, garis hitung, jejak, kotak + label. */
(function () {
  const COLORS = { pria: '#60a5fa', wanita: '#fbbf24', other: '#94a3b8' };
  const FONT = '600 11px system-ui, -apple-system, "Segoe UI", sans-serif';
  const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : '');

  function chip(ctx, text, x, y, bg, fg) {
    ctx.font = FONT;
    const w = ctx.measureText(text).width + 10;
    ctx.fillStyle = bg;
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(x, y, w, 16, 4); else ctx.rect(x, y, w, 16);
    ctx.fill();
    ctx.fillStyle = fg;
    ctx.textBaseline = 'middle';
    ctx.fillText(text, x + 5, y + 8.5);
    return w;
  }

  function drawZones(ctx, zones, w, h) {
    zones.forEach((z) => {
      ctx.beginPath();
      z.polygon.forEach(([x, y], i) => (i ? ctx.lineTo(x * w, y * h) : ctx.moveTo(x * w, y * h)));
      ctx.closePath();
      ctx.fillStyle = 'rgba(96,165,250,0.07)';
      ctx.fill();
      ctx.setLineDash([6, 4]);
      ctx.lineWidth = 1;
      ctx.strokeStyle = 'rgba(255,255,255,0.45)';
      ctx.stroke();
      ctx.setLineDash([]);
      const [lx, ly] = z.polygon[0]; // sudut kiri-atas zona
      chip(ctx, z.name, Math.max(4, lx * w + 4), ly * h + 4, 'rgba(8,15,30,0.6)', '#e5edf9');
    });
  }

  function drawLine(ctx, line, w, h) {
    const [x1, y1] = [line.p1[0] * w, line.p1[1] * h];
    const [x2, y2] = [line.p2[0] * w, line.p2[1] * h];
    ctx.strokeStyle = '#38bdf8';
    ctx.lineWidth = 3;
    ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
    if (line.inside) { // panah kecil dari tengah garis menuju sisi "dalam"
      const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
      const nx = line.inside[0] * w - mx, ny = line.inside[1] * h - my;
      const len = Math.hypot(nx, ny) || 1;
      const dx = line.p2[0] * w - line.p1[0] * w, dy = line.p2[1] * h - line.p1[1] * h;
      const dl = Math.hypot(dx, dy) || 1;
      let px = -dy / dl, py = dx / dl;               // normal garis
      if (px * nx + py * ny < 0) { px = -px; py = -py; } // arahkan ke sisi dalam
      ctx.beginPath();
      ctx.moveTo(mx, my); ctx.lineTo(mx + px * 26, my + py * 26);
      ctx.moveTo(mx + px * 26, my + py * 26);
      ctx.lineTo(mx + px * 18 - py * 5, my + py * 18 + px * 5);
      ctx.moveTo(mx + px * 26, my + py * 26);
      ctx.lineTo(mx + px * 18 + py * 5, my + py * 18 - px * 5);
      ctx.lineWidth = 2; ctx.stroke();
    }
    chip(ctx, line.inside ? `${line.label} · panah = arah masuk` : `${line.label} · ▲ masuk · ▼ keluar`, Math.max(4, x1), Math.max(2, y1 - 22), 'rgba(8,15,30,0.7)', '#7dd3fc');
  }

  function drawTrails(ctx, trails, persons, w, h) {
    persons.forEach((p) => {
      const pts = trails.get(p.id);
      if (!pts || pts.length < 2) return;
      const [nx, ny, nw, nh] = p.bbox;
      const color = COLORS[p.gender] || COLORS.other;
      ctx.strokeStyle = color;
      ctx.lineWidth = 2;
      ctx.lineJoin = 'round';
      ctx.globalAlpha = 0.6;
      ctx.beginPath();
      pts.forEach(([x, y], i) => (i ? ctx.lineTo(x * w, y * h) : ctx.moveTo(x * w, y * h)));
      ctx.lineTo((nx + nw / 2) * w, (ny + nh) * h);
      ctx.stroke();
      ctx.globalAlpha = 1;
    });
  }

  function drawBox(ctx, p, flags, selectedId, w, h) {
    const [nx, ny, nw, nh] = p.bbox;
    const x = nx * w, y = ny * h, bw = nw * w, bh = nh * h;
    const color = COLORS[p.gender] || COLORS.other;
    const selected = p.id === selectedId;
    ctx.globalAlpha = selectedId != null && !selected ? 0.55 : 1;

    ctx.strokeStyle = color;
    ctx.lineWidth = selected ? 3 : 2;
    ctx.shadowColor = selected ? color : 'transparent';
    ctx.shadowBlur = selected ? 12 : 0;
    ctx.globalAlpha *= 0.35;
    ctx.strokeRect(x, y, bw, bh);
    ctx.globalAlpha = selectedId != null && !selected ? 0.55 : 1;
    const c = Math.min(14, bw / 3, bh / 3);
    ctx.beginPath();
    [[x, y, 1, 1], [x + bw, y, -1, 1], [x, y + bh, 1, -1], [x + bw, y + bh, -1, -1]].forEach(([cx, cy, dx, dy]) => {
      ctx.moveTo(cx + dx * c, cy); ctx.lineTo(cx, cy); ctx.lineTo(cx, cy + dy * c);
    });
    ctx.stroke();
    ctx.shadowBlur = 0;

    const parts = ['#' + p.id];
    if (flags.labels && bw >= 36 && (p.gender || p.age)) parts.push(`${cap(p.gender)} ${p.age || ''}`.trim());
    if (flags.labels && bw >= 52) parts.push(Math.round(p.conf * 100) + '%');
    const text = parts.join(' · ');
    ctx.font = FONT;
    const ly = y - 19 >= 0 ? y - 19 : y + 3;
    chip(ctx, text, Math.min(x, w - ctx.measureText(text).width - 12), ly, color, '#0b1220');
    ctx.globalAlpha = 1;
  }

  /** ctx sudah di-translate ke area video. state: {cfg, flags, persons, trails, selectedId}. */
  function render(ctx, view, state) {
    const { w, h } = view;
    const { cfg, flags, persons, trails, selectedId } = state;
    ctx.textBaseline = 'alphabetic';
    if (flags.zones && cfg.zones) drawZones(ctx, cfg.zones, w, h);
    if (flags.line && cfg.line) drawLine(ctx, cfg.line, w, h);
    if (flags.boxes) {
      if (flags.trails && trails) drawTrails(ctx, trails, persons, w, h);
      [...persons]
        .sort((a, b) => a.bbox[1] + a.bbox[3] - (b.bbox[1] + b.bbox[3]))
        .forEach((p) => drawBox(ctx, p, flags, selectedId, w, h));
    }
  }

  window.PS = window.PS || {};
  window.PS.live = window.PS.live || {};
  window.PS.live.overlay = { render };
})();
