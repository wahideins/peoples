/* Buffer frame deteksi: jam server, interpolasi antar frame, dan jejak gerak.
 *
 * Deteksi tiba lebih cepat daripada video HLS yang tertunda. Karena itu frame disimpan
 * dengan cap waktu server dan overlay digambar untuk waktu (sekarang - tunda), bukan
 * frame terbaru, supaya kotak menempel pada orang yang sedang terlihat di video.
 */
(function () {
  const RETAIN_S = 40;   // lama frame disimpan (harus > tunda maksimum di slider)
  const STALE_S = 2;     // data lebih tua dari ini dianggap putus
  const EARLY_S = 0.5;   // toleransi saat waktu tampil mendahului frame pertama

  const lerp = (a, b, k) => a + (b - a) * k;

  function FrameBuffer() {
    this.frames = [];
    this.offset = null; // selisih jam server - jam browser (detik)
  }

  FrameBuffer.prototype.clear = function () {
    this.frames = [];
    this.offset = null;
  };

  FrameBuffer.prototype.last = function () {
    return this.frames[this.frames.length - 1] || null;
  };

  FrameBuffer.prototype.push = function (frame, sentAt, recvAt) {
    const off = (frame.now !== undefined ? frame.now : frame.ts) - (sentAt + recvAt) / 2;
    const tail = this.frames[this.frames.length - 1];
    if (tail && frame.ts < tail.ts - 5) this.frames = []; // worker deteksi dimulai ulang: jam frame mundur
    this.offset = this.offset === null ? off : this.offset * 0.8 + off * 0.2;
    const last = this.last();
    if (last && frame.ts <= last.ts) return;
    this.frames.push(frame);
    const cut = frame.ts - RETAIN_S;
    while (this.frames.length > 2 && this.frames[0].ts < cut) this.frames.shift();
  };

  FrameBuffer.prototype.serverNow = function () {
    return Date.now() / 1000 + (this.offset || 0);
  };

  /** Daftar orang pada waktu server t (interpolasi bbox untuk ID yang sama). */
  FrameBuffer.prototype.sample = function (t) {
    const f = this.frames;
    if (!f.length) return { persons: [], empty: true };
    if (t < f[0].ts - EARLY_S) return { persons: [], empty: true };
    if (t <= f[0].ts) return { persons: f[0].detections };
    const last = f[f.length - 1];
    if (t - last.ts > STALE_S) return { persons: [], stale: true };
    if (t >= last.ts) return { persons: last.detections };

    let lo = 0, hi = f.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (f[mid].ts <= t) lo = mid; else hi = mid;
    }
    const a = f[lo], b = f[hi];
    const k = (t - a.ts) / (b.ts - a.ts);
    const before = new Map(a.detections.map((d) => [d.id, d]));
    const persons = [];
    b.detections.forEach((d) => {
      const p = before.get(d.id);
      if (p) {
        persons.push(Object.assign({}, d, { bbox: p.bbox.map((v, i) => lerp(v, d.bbox[i], k)) }));
        before.delete(d.id);
      } else if (k >= 0.5) {
        persons.push(d); // baru muncul
      }
    });
    if (k < 0.5) before.forEach((d) => persons.push(d)); // baru menghilang
    return { persons };
  };

  /** Jejak titik kaki tiap ID dalam `span` detik sebelum waktu t: Map id -> [[x, y], ...]. */
  FrameBuffer.prototype.trails = function (t, span) {
    const out = new Map();
    for (let i = this.frames.length - 1; i >= 0; i--) {
      const fr = this.frames[i];
      if (fr.ts > t) continue;
      if (fr.ts < t - span) break;
      fr.detections.forEach((d) => {
        if (!out.has(d.id)) out.set(d.id, []);
        out.get(d.id).push([d.bbox[0] + d.bbox[2] / 2, d.bbox[1] + d.bbox[3]]);
      });
    }
    out.forEach((pts) => pts.reverse());
    return out;
  };

  window.PS = window.PS || {};
  window.PS.live = window.PS.live || {};
  window.PS.live.FrameBuffer = FrameBuffer;
})();
