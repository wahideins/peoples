/* Heatmap pergerakan di denah lantai (canvas, tanpa pustaka tambahan). */
(function () {
  // Skala warna: transparan-biru → cyan → kuning → oranye → merah
  const STOPS = [
    [0.0, [37, 99, 235, 0]],
    [0.25, [37, 99, 235, 90]],
    [0.5, [56, 189, 248, 170]],
    [0.72, [250, 204, 21, 200]],
    [0.88, [249, 115, 22, 225]],
    [1.0, [220, 38, 38, 240]],
  ];

  function ramp(v) {
    v = Math.max(0, Math.min(1, v));
    for (let i = 1; i < STOPS.length; i++) {
      if (v <= STOPS[i][0]) {
        const [t0, c0] = STOPS[i - 1];
        const [t1, c1] = STOPS[i];
        const k = (v - t0) / (t1 - t0 || 1);
        return c0.map((x, j) => x + (c1[j] - x) * k);
      }
    }
    return STOPS[STOPS.length - 1][1];
  }

  const wrap = document.getElementById('heat-wrap');
  const canvas = document.getElementById('heat-canvas');
  const tip = document.getElementById('heat-tip');
  const css = getComputedStyle(document.documentElement);
  const cssVar = (n) => css.getPropertyValue(n).trim();

  let last = null;

  function draw() {
    if (!last) return;
    const { cols, rows, values, zones } = last;
    const aspect = last.aspect || 1.6;
    const dpr = window.devicePixelRatio || 1;
    const w = wrap.clientWidth;
    const h = Math.round(w / aspect);

    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    canvas.style.height = h + 'px';

    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    // Latar denah + isi tiap zona
    ctx.fillStyle = cssVar('--floor');
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = cssVar('--zone-fill');
    zones.forEach((z) => {
      const [x, y, zw, zh] = z.rect;
      ctx.fillRect(x * w, y * h, zw * w, zh * h);
    });

    // Heat: gambar grid kecil lalu diperbesar dengan smoothing (interpolasi bilinear)
    const off = document.createElement('canvas');
    off.width = cols;
    off.height = rows;
    const octx = off.getContext('2d');
    const img = octx.createImageData(cols, rows);
    for (let i = 0; i < values.length; i++) {
      const [r, g, b, a] = ramp(values[i]);
      img.data[i * 4] = r;
      img.data[i * 4 + 1] = g;
      img.data[i * 4 + 2] = b;
      img.data[i * 4 + 3] = a;
    }
    octx.putImageData(img, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(off, 0, 0, w, h);

    // Garis batas & label zona
    ctx.strokeStyle = cssVar('--zone-line');
    ctx.lineWidth = 1;
    ctx.setLineDash([5, 4]);
    ctx.font = '600 12px ' + getComputedStyle(document.body).fontFamily;
    ctx.textBaseline = 'top';
    zones.forEach((z) => {
      const [x, y, zw, zh] = z.rect;
      ctx.strokeRect(x * w + 0.5, y * h + 0.5, zw * w - 1, zh * h - 1);
      ctx.fillStyle = cssVar('--zone-text');
      ctx.fillText(z.name, x * w + 8, y * h + 7);
    });
    ctx.setLineDash([]);
  }

  function zoneAt(nx, ny) {
    if (!last) return null;
    return last.zones.find((z) => {
      const [x, y, zw, zh] = z.rect;
      return nx >= x && nx < x + zw && ny >= y && ny < y + zh;
    });
  }

  canvas.addEventListener('mousemove', (e) => {
    const box = canvas.getBoundingClientRect();
    const nx = (e.clientX - box.left) / box.width;
    const ny = (e.clientY - box.top) / box.height;
    const z = zoneAt(nx, ny);
    if (!z) { tip.hidden = true; return; }
    tip.textContent = z.name + ' · kepadatan ' + Math.round(z.density * 100) + '%';
    tip.hidden = false;
    tip.style.left = Math.min(e.clientX - box.left + 12, box.width - tip.offsetWidth - 4) + 'px';
    tip.style.top = Math.max(e.clientY - box.top - 34, 4) + 'px';
  });
  canvas.addEventListener('mouseleave', () => { tip.hidden = true; });

  let raf = 0;
  new ResizeObserver(() => {
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(draw);
  }).observe(wrap);

  function render(data) {
    last = data;
    draw();
  }

  window.PS = window.PS || {};
  window.PS.heatmap = { render };
})();
