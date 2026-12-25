/* Orkestrasi: ambil data, perbarui KPI/grafik/tabel, dan polling berkala. */
(function () {
  const { api, charts, heatmap } = window.PS;

  const LIVE = ['summary', 'queue', 'heatmap', 'dwell'];        // diperbarui tiap 5 detik
  const SLOW = ['traffic', 'demographics'];   // diperbarui tiap 30 detik
  const state = { period: 'today' };

  const $ = (id) => document.getElementById(id);
  const nf = new Intl.NumberFormat('id-ID');
  const dec = (v, d = 1) =>
    Number(v).toLocaleString('id-ID', { minimumFractionDigits: d, maximumFractionDigits: d });
  const setText = (id, v) => { $(id).textContent = v; };

  const STATUS_LABEL = { lancar: 'Lancar', sedang: 'Sedang', padat: 'Padat' };

  function deltaHTML(pct, label, neutral) {
    const up = pct >= 0;
    const cls = neutral ? '' : up ? 'delta--up' : 'delta--down';
    return `<span class="${cls}">${up ? '▲' : '▼'} ${dec(Math.abs(pct))}%</span> ${label}`;
  }

  // ---------- renderer ----------
  function renderSummary(s) {
    setText('kpi-in', nf.format(s.total_in));
    setText('kpi-out', nf.format(s.total_out));
    setText('kpi-inside', nf.format(s.inside));
    setText('kpi-queue', nf.format(s.queue_total));
    setText('kpi-peak', s.peak_label);
    setText('kpi-peak-label', s.peak_kind);
    $('kpi-in-sub').innerHTML = deltaHTML(s.in_delta_pct, s.compare_label, false);
    $('kpi-out-sub').innerHTML = deltaHTML(s.out_delta_pct, s.compare_label, true);
    setText('kpi-queue-sub', 'Rata-rata tunggu ' + dec(s.avg_wait) + ' menit');
    setText('kpi-peak-sub', nf.format(s.peak_value) + ' pengunjung masuk');
  }

  function renderTraffic(t) {
    setText('traffic-sub', t.unit === 'hari'
      ? 'Total per hari, 7 hari terakhir'
      : 'Total per jam, hari ini');
    charts.traffic(t);
  }

  function renderDemographics(d) {
    charts.gender(d.gender);
    charts.age(d.age);

    const sum = d.gender.values.reduce((a, b) => a + b, 0) || 1;
    const colors = [charts.color('--accent'), charts.color('--cat-2'), charts.color('--cat-3')];
    const list = $('gender-legend');
    list.innerHTML = '';
    d.gender.labels.forEach((label, i) => {
      const li = document.createElement('li');
      const left = document.createElement('span');
      const dot = document.createElement('span');
      dot.className = 'swatch';
      dot.style.background = colors[i];
      left.append(dot, label);
      const strong = document.createElement('strong');
      strong.textContent = dec((d.gender.values[i] / sum) * 100) + '%';
      li.append(left, strong);
      list.append(li);
    });

    setText('demo-sub', nf.format(d.total) + ' pengunjung terdeteksi');
    setText('demo-note',
      d.note + ' Rata-rata keyakinan model ' + Math.round(d.avg_confidence * 100) + '%.');
  }

  function renderQueue(q) {
    const wrap = $('queue-lanes');
    wrap.innerHTML = '';
    const maxLen = Math.max(12, ...q.lanes.map((l) => l.length));
    q.lanes.forEach((l) => {
      const el = document.createElement('div');
      el.className = 'lane';
      el.innerHTML =
        '<div class="lane__head"><span class="lane__name"></span>' +
        `<span class="pill pill--${l.status}">${STATUS_LABEL[l.status]}</span></div>` +
        `<div class="lane__bar"><span style="width:${Math.round((l.length / maxLen) * 100)}%"></span></div>` +
        `<div class="lane__meta"><span><strong>${l.length}</strong> orang</span>` +
        `<span><strong>${dec(l.wait_min)}</strong> menit</span></div>`;
      el.querySelector('.lane__name').textContent = l.name;
      wrap.append(el);
    });
    charts.queueHistory(q.history);
  }

  const fmtSec = (s) => (s < 60 ? dec(s, 0) + ' dtk' : Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0'));

  function renderDwell(d) {
    const real = d.source === 'model';
    const sourceTag = $('dwell-source');
    sourceTag.hidden = false;
    sourceTag.textContent = real ? 'Data nyata · ' + d.camera_name : 'Data contoh';
    sourceTag.classList.toggle('tag--live', real);
    setText('dwell-sub', real
      ? 'Lama orang berada di tiap zona, dari kunjungan yang tercatat sejak server hidup'
      : 'Lama orang berada di tiap zona (menit)');
    setText('dwell-th-visitors', real ? 'Kunjungan' : 'Pengunjung');
    setText('dwell-hint', real
      ? 'Kunjungan = satu orang berada terus-menerus di zona minimal waktu minimum zona. Data kembali ke nol saat server dihidupkan ulang. P90: 90% kunjungan lebih singkat dari nilai ini.'
      : 'Data contoh. Tambahkan zona di halaman Pengaturan (dan aktifkan PS_DETECT) untuk data nyata. P90: 90% pengunjung kurang dari waktu tersebut.');
    charts.dwell(d.zones, d.unit);
    const fmt = real ? fmtSec : (v) => dec(v);
    const body = document.querySelector('#dwell-table tbody');
    body.innerHTML = '';
    if (real && !d.zones.length) return;
    d.zones.forEach((z) => {
      const tr = document.createElement('tr');
      const name = document.createElement('td');
      name.textContent = z.name;
      tr.append(name);
      [nf.format(z.visitors), fmt(z.avg), fmt(z.median), fmt(z.p90)].forEach((v) => {
        const td = document.createElement('td');
        td.className = 'num';
        td.textContent = v;
        tr.append(td);
      });
      body.append(tr);
    });
  }

  function renderHeatmap(h) {
    heatmap.render(h);
    const list = $('zone-density');
    list.innerHTML = '';
    [...h.zones].sort((a, b) => b.density - a.density).forEach((z) => {
      const pct = Math.round(z.density * 100);
      const li = document.createElement('li');
      li.innerHTML =
        '<div class="rank__row"><span></span>' +
        `<strong>${pct}%</strong></div>` +
        `<div class="rank__bar"><span style="width:${pct}%"></span></div>`;
      li.querySelector('span').textContent = z.name;
      list.append(li);
    });
  }

  const RENDER = {
    summary: renderSummary,
    traffic: renderTraffic,
    demographics: renderDemographics,
    queue: renderQueue,
    dwell: renderDwell,
    heatmap: renderHeatmap,
  };

  // ---------- status koneksi ----------
  function setStatus(ok) {
    const box = $('live-status');
    box.classList.toggle('live--ok', ok);
    box.classList.toggle('live--err', !ok);
    setText('live-text', ok
      ? 'Live · diperbarui ' + new Date().toLocaleTimeString('id-ID')
      : 'Gagal memuat data');
  }

  async function refresh(names) {
    const results = await Promise.allSettled(
      names.map(async (name) => {
        const data = await api.get(name, { period: state.period });
        RENDER[name](data);
      })
    );
    results.forEach((r) => { if (r.status === 'rejected') console.error(r.reason); });
    setStatus(results.every((r) => r.status === 'fulfilled'));
  }

  // ---------- init ----------
  if (!charts.available) $('chart-warning').hidden = false;

  document.querySelectorAll('.segmented__btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      if (btn.dataset.period === state.period) return;
      state.period = btn.dataset.period;
      document.querySelectorAll('.segmented__btn').forEach((b) =>
        b.setAttribute('aria-pressed', String(b === btn))
      );
      refresh(api.names);
    });
  });

  refresh(api.names);
  setInterval(() => { if (!document.hidden) refresh(LIVE); }, 5000);
  setInterval(() => { if (!document.hidden) refresh(SLOW); }, 30000);
})();
