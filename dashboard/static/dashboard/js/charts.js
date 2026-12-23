/* Pembungkus Chart.js: satu fungsi per grafik, memakai ulang instance saat data diperbarui. */
(function () {
  const available = typeof Chart !== 'undefined';
  const css = getComputedStyle(document.documentElement);
  const color = (name) => css.getPropertyValue(name).trim();
  const instances = {};

  if (available) {
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.font.size = 12;
    Chart.defaults.color = color('--muted');
    Chart.defaults.borderColor = color('--border');
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.boxWidth = 8;
  }

  function upsert(key, canvasId, config) {
    if (!available) return null;
    const existing = instances[key];
    if (existing) {
      existing.data.labels = config.data.labels;
      config.data.datasets.forEach((ds, i) => {
        existing.data.datasets[i].data = ds.data;
      });
      existing.update();
      return existing;
    }
    instances[key] = new Chart(document.getElementById(canvasId), config);
    return instances[key];
  }

  const base = { responsive: true, maintainAspectRatio: false, animation: { duration: 300 } };
  const gridY = { beginAtZero: true, grid: { color: color('--border') }, border: { display: false } };
  const gridX = { grid: { display: false }, border: { display: false } };

  function traffic(data) {
    return upsert('traffic', 'chart-traffic', {
      type: 'bar',
      data: {
        labels: data.labels,
        datasets: [
          { label: 'Masuk', data: data.in, backgroundColor: color('--accent'), borderRadius: 4 },
          { label: 'Keluar', data: data.out, backgroundColor: color('--accent-2'), borderRadius: 4 },
        ],
      },
      options: {
        ...base,
        interaction: { mode: 'index', intersect: false },
        plugins: { legend: { position: 'top', align: 'end' } },
        scales: { x: gridX, y: gridY },
      },
    });
  }

  function gender(data) {
    return upsert('gender', 'chart-gender', {
      type: 'doughnut',
      data: {
        labels: data.labels,
        datasets: [
          {
            data: data.values,
            backgroundColor: [color('--accent'), color('--cat-2'), color('--cat-3')],
            borderColor: color('--surface'),
            borderWidth: 2,
          },
        ],
      },
      options: {
        ...base,
        cutout: '68%',
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label(ctx) {
                const sum = ctx.dataset.data.reduce((a, b) => a + b, 0) || 1;
                const pct = ((ctx.parsed / sum) * 100).toFixed(1).replace('.', ',');
                return ` ${ctx.label}: ${ctx.parsed.toLocaleString('id-ID')} (${pct}%)`;
              },
            },
          },
        },
      },
    });
  }

  function age(data) {
    return upsert('age', 'chart-age', {
      type: 'bar',
      data: {
        labels: data.labels,
        datasets: [
          { label: 'Pria', data: data.male, backgroundColor: color('--accent'), borderRadius: 3 },
          { label: 'Wanita', data: data.female, backgroundColor: color('--cat-2'), borderRadius: 3 },
        ],
      },
      options: {
        ...base,
        interaction: { mode: 'index', intersect: false },
        plugins: { legend: { position: 'top', align: 'end' } },
        scales: { x: { ...gridX, stacked: true }, y: { ...gridY, stacked: true } },
      },
    });
  }

  function queueHistory(history) {
    return upsert('queue', 'chart-queue', {
      type: 'line',
      data: {
        labels: history.labels,
        datasets: [
          {
            label: 'Panjang antrean (orang)',
            data: history.length,
            borderColor: color('--accent'),
            backgroundColor: color('--accent'),
            yAxisID: 'y',
            tension: 0.3,
            pointRadius: 0,
            borderWidth: 2,
          },
          {
            label: 'Waktu tunggu (menit)',
            data: history.wait,
            borderColor: color('--cat-2'),
            backgroundColor: color('--cat-2'),
            yAxisID: 'y1',
            tension: 0.3,
            pointRadius: 0,
            borderWidth: 2,
          },
        ],
      },
      options: {
        ...base,
        interaction: { mode: 'index', intersect: false },
        plugins: { legend: { position: 'top', align: 'end' } },
        scales: {
          x: { ...gridX, ticks: { maxTicksLimit: 6, maxRotation: 0 } },
          y: gridY,
          y1: { ...gridY, position: 'right', grid: { drawOnChartArea: false } },
        },
      },
    });
  }

  function dwell(zones, unit) {
    unit = unit || 'menit';
    return upsert('dwell', 'chart-dwell', {
      type: 'bar',
      data: {
        labels: zones.map((z) => z.name),
        datasets: [
          { label: 'Rata-rata (' + unit + ')', data: zones.map((z) => z.avg), backgroundColor: color('--accent'), borderRadius: 4 },
        ],
      },
      options: {
        ...base,
        indexAxis: 'y',
        plugins: { legend: { display: false } },
        scales: { x: { ...gridY, title: { display: true, text: unit } }, y: gridX },
      },
    });
  }

  window.PS = window.PS || {};
  window.PS.charts = { available, traffic, gender, age, queueHistory, dwell, color };
})();
