/* Adegan simulasi untuk mode demo: lantai berperspektif + sosok orang di posisi bbox.
 * Tidak dipakai untuk stream sungguhan. */
(function () {
  const SKIN = ['#e0b894', '#c99a74', '#a87654', '#f0cfb0'];
  let cfg = null;

  function setup(config) { cfg = config; }

  // Interpolasi bilinear pada segi empat [KiriAtas, KananAtas, KananBawah, KiriBawah], u,v di 0..1
  function bilinear(q, u, v) {
    const ax = q[0][0] + (q[1][0] - q[0][0]) * u, ay = q[0][1] + (q[1][1] - q[0][1]) * u;
    const bx = q[3][0] + (q[2][0] - q[3][0]) * u, by = q[3][1] + (q[2][1] - q[3][1]) * u;
    return [ax + (bx - ax) * v, ay + (by - ay) * v];
  }

  function rrect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(x, y, w, h, r); else ctx.rect(x, y, w, h);
    ctx.fill();
  }

  function figure(ctx, p, w, h, t) {
    const [nx, ny, nw, nh] = p.bbox;
    const bx = nx * w, by = ny * h, bw = nw * w, bh = nh * h;
    const cx = bx + bw / 2, foot = by + bh;
    const swing = p.state === 'moving' ? Math.sin(t * 7 + p.id) : 0;
    const hue = (p.id * 47) % 360;

    ctx.fillStyle = 'rgba(0,0,0,0.28)';
    ctx.beginPath();
    ctx.ellipse(cx, foot, bw * 0.55, Math.max(2, bh * 0.035), 0, 0, Math.PI * 2);
    ctx.fill();

    const legW = bw * 0.3, legTop = by + bh * 0.56;
    ctx.fillStyle = '#27324d';
    rrect(ctx, cx - legW - bw * 0.02 + swing * bw * 0.08, legTop, legW, foot - legTop, legW / 3);
    rrect(ctx, cx + bw * 0.02 - swing * bw * 0.08, legTop, legW, foot - legTop, legW / 3);

    const torsoTop = by + bh * 0.17;
    ctx.fillStyle = `hsl(${hue} 38% 36%)`;
    rrect(ctx, cx - bw * 0.5, torsoTop + bh * 0.02, bw * 0.16, bh * 0.34, bw * 0.08);
    rrect(ctx, cx + bw * 0.34, torsoTop + bh * 0.02, bw * 0.16, bh * 0.34, bw * 0.08);
    ctx.fillStyle = `hsl(${hue} 38% 48%)`;
    rrect(ctx, cx - bw * 0.38, torsoTop, bw * 0.76, bh * 0.41, bw * 0.16);

    const r = bh * 0.075, hy = by + bh * 0.09;
    ctx.fillStyle = SKIN[p.id % SKIN.length];
    ctx.beginPath(); ctx.arc(cx, hy, r, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = '#1f2937';
    ctx.beginPath(); ctx.arc(cx, hy - r * 0.15, r * 1.02, Math.PI, Math.PI * 2); ctx.fill();
    if (p.gender === 'wanita') rrect(ctx, cx - r * 1.05, hy - r * 0.2, r * 2.1, r * 1.5, r * 0.7);
  }

  /** ctx sudah di-translate ke area video; view = {w, h} ukuran area tersebut. */
  function render(ctx, view, persons, t) {
    if (!cfg || !cfg.floor) return;
    const { w, h } = view;
    const q = cfg.floor.map(([x, y]) => [x * w, y * h]);
    const horizon = q[0][1];

    const wall = ctx.createLinearGradient(0, 0, 0, horizon);
    wall.addColorStop(0, '#141c33'); wall.addColorStop(1, '#222d4a');
    ctx.fillStyle = wall;
    ctx.fillRect(0, 0, w, h);

    const floor = ctx.createLinearGradient(0, horizon, 0, h);
    floor.addColorStop(0, '#2b3858'); floor.addColorStop(1, '#3a4a72');
    ctx.fillStyle = floor;
    ctx.beginPath();
    q.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    ctx.closePath();
    ctx.fill();

    ctx.strokeStyle = 'rgba(255,255,255,0.07)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let i = 0; i <= 10; i++) {
      const s = i / 10;
      const [ax, ay] = bilinear(q, s, 0), [bx, by] = bilinear(q, s, 1);
      ctx.moveTo(ax, ay); ctx.lineTo(bx, by);
      const [cx, cy] = bilinear(q, 0, s), [dx, dy] = bilinear(q, 1, s);
      ctx.moveTo(cx, cy); ctx.lineTo(dx, dy);
    }
    ctx.stroke();

    [...persons]
      .sort((a, b) => a.bbox[1] + a.bbox[3] - (b.bbox[1] + b.bbox[3]))
      .forEach((p) => figure(ctx, p, w, h, t));

    ctx.fillStyle = 'rgba(229,237,249,0.55)';
    ctx.font = '600 11px system-ui, sans-serif';
    ctx.textAlign = 'right';
    ctx.fillText('DEMO · video simulasi', w - 10, h - 10);
    ctx.textAlign = 'left';
  }

  window.PS = window.PS || {};
  window.PS.live = window.PS.live || {};
  window.PS.live.scene = { setup, render };
})();
