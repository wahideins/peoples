/* Lapisan akses data: satu-satunya tempat yang tahu URL endpoint. */
(function () {
  const root = document.getElementById('app');
  const NAMES = ['summary', 'traffic', 'demographics', 'queue', 'dwell', 'heatmap'];

  function urlFor(name) {
    const key = 'url' + name.charAt(0).toUpperCase() + name.slice(1);
    return root.dataset[key];
  }

  async function get(name, params) {
    const qs = new URLSearchParams(params || {}).toString();
    const res = await fetch(urlFor(name) + (qs ? '?' + qs : ''), {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(name + ' → HTTP ' + res.status);
    return res.json();
  }

  window.PS = window.PS || {};
  window.PS.api = { get, names: NAMES };
})();
