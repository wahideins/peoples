/* Panel samping: tabel deteksi, hitungan sesi, dan feed kejadian.
 * Kejadian ditahan sampai waktu tampil (selaras video yang tertunda), baru dimunculkan. */
(function () {
  const $ = (id) => document.getElementById(id);
  const GCOL = { pria: '#60a5fa', wanita: '#fbbf24' };
  const FEED_MAX = 12;
  const SEEN_MAX = 2000;
  const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : '');
  const who_ = (p) => (p.gender || p.age ? `${cap(p.gender)} ${p.age || ''}`.trim() : 'Orang');

  const ROLE_LABEL = { auto: 'Otomatis', visitor: 'Pengunjung', staff: 'Staff', owner: 'Owner' };
  const tagger = { fn: null };
  const state = { pending: [], seen: new Set(), feed: [], nIn: 0, nOut: 0, startTs: null, selected: null, rows: new Map() };

  const fmtDwell = (s) =>
    s < 60 ? Math.round(s) + ' dtk' : Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0');
  const fmtTime = (ts) => new Date(ts * 1000).toLocaleTimeString('id-ID');

  function selected() { return state.selected; }

  function reset() {
    Object.assign(state, { pending: [], feed: [], nIn: 0, nOut: 0, startTs: null, selected: null });
    state.seen.clear();
    state.rows.clear();
    $('lv-table').querySelector('tbody').replaceChildren();
    $('lv-events').replaceChildren();
    $('lv-empty').hidden = false;
    ['lv-n-now', 'lv-n-in', 'lv-n-out', 'lv-n-staff'].forEach((id) => { $(id).textContent = '0'; });
  }

  function queueEvents(list, serverNow) {
    if (state.startTs === null) state.startTs = serverNow; // kejadian sebelum ini = riwayat, tak dihitung
    list.forEach((e) => {
      if (state.seen.has(e.key)) return;
      state.seen.add(e.key);
      state.pending.push(e);
    });
    state.pending.sort((a, b) => a.t - b.t);
    if (state.seen.size > SEEN_MAX) {
      [...state.seen].slice(0, SEEN_MAX / 2).forEach((k) => state.seen.delete(k));
    }
  }

  function eventNode(e) {
    const li = document.createElement('li');
    const time = document.createElement('time');
    time.textContent = fmtTime(e.t);
    const icon = document.createElement('span');
    const text = document.createElement('span');
    const who = `#${e.id} ${e.gender || e.age ? who_(e) : 'Orang'}`;
    if (e.type === 'in') { icon.className = 'lv__ev-in'; icon.textContent = '▲'; text.textContent = `${who} masuk`; }
    else if (e.type === 'out') { icon.className = 'lv__ev-out'; icon.textContent = '▼'; text.textContent = `${who} keluar`; }
    else if (e.type === 'zone_out') { icon.className = 'lv__ev-zone'; icon.textContent = '◇'; text.textContent = `${who} keluar dari ${e.zone_name} setelah ${fmtDwell(e.dwell_s)}`; }
    else { icon.className = 'lv__ev-zone'; icon.textContent = '◆'; text.textContent = `${who} masuk zona ${e.zone_name}`; }
    li.append(time, icon, text);
    return li;
  }

  /** Munculkan kejadian yang waktunya sudah tercapai pada waktu tampil (detik server). */
  function releaseEvents(displayTs) {
    let changed = false;
    while (state.pending.length && state.pending[0].t <= displayTs) {
      const e = state.pending.shift();
      state.feed.unshift(e);
      if (state.startTs !== null && e.t >= state.startTs) {
        if (e.type === 'in') state.nIn++;
        if (e.type === 'out') state.nOut++;
      }
      changed = true;
    }
    if (!changed) return;
    state.feed.length = Math.min(state.feed.length, FEED_MAX);
    $('lv-events').replaceChildren(...state.feed.map(eventNode));
    $('lv-n-in').textContent = state.nIn;
    $('lv-n-out').textContent = state.nOut;
  }

  function rowFor(p) {
    let tr = state.rows.get(p.id);
    if (tr) return tr;
    tr = document.createElement('tr');
    tr.dataset.id = p.id;
    for (let i = 0; i < 6; i++) {
      const td = document.createElement('td');
      if (i >= 3 && i < 5) td.className = 'num';
      tr.append(td);
    }
    // Sel peran dibuat sekali per baris agar tidak tertutup saat tabel diperbarui.
    const sel = document.createElement('select');
    sel.className = 'lv__role';
    sel.setAttribute('aria-label', 'Peran orang ini');
    Object.keys(ROLE_LABEL).forEach((k) => { const o = document.createElement('option'); o.value = k; o.textContent = ROLE_LABEL[k]; sel.append(o); });
    const lab = document.createElement('input');
    lab.type = 'text'; lab.maxLength = 24; lab.placeholder = 'ID custom'; lab.className = 'lv__role-id'; lab.hidden = true;
    lab.setAttribute('aria-label', 'ID custom Owner/Staff');
    const send = () => {
      if (!tagger.fn) return;
      tr.dataset.manual = sel.value;
      lab.hidden = !(sel.value === 'staff' || sel.value === 'owner');
      tagger.fn(Number(tr.dataset.id), sel.value, lab.value.trim());
    };
    sel.addEventListener('change', send);
    lab.addEventListener('change', send);
    [sel, lab].forEach((el) => el.addEventListener('click', (e) => e.stopPropagation()));
    tr.children[5].append(sel, lab);
    state.rows.set(p.id, tr);
    return tr;
  }

  function update(persons) {
    $('lv-n-now').textContent = persons.length;
    $('lv-n-staff').textContent = persons.filter((p) => p.role).length;
    $('lv-empty').hidden = persons.length > 0;

    const body = $('lv-table').querySelector('tbody');
    const sorted = [...persons].sort((a, b) => a.id - b.id);
    const alive = new Set(sorted.map((p) => p.id));
    state.rows.forEach((tr, id) => { if (!alive.has(id)) { tr.remove(); state.rows.delete(id); } });
    if (state.selected !== null && !alive.has(state.selected)) state.selected = null;

    sorted.forEach((p, i) => {
      const tr = rowFor(p);
      const c = tr.children;
      c[0].textContent = '#' + p.id;
      c[1].replaceChildren();
      const dot = document.createElement('i');
      dot.className = 'lv__gdot';
      dot.style.background = GCOL[p.gender] || '#94a3b8';
      c[1].append(dot, who_(p));
      c[2].textContent = p.zone_name || '–';
      c[3].textContent = fmtDwell(p.dwell_s);
      c[4].textContent = Math.round(p.conf * 100) + '%';
      const sel = c[5].children[0], lab = c[5].children[1];
      sel.disabled = !tagger.fn;
      lab.disabled = !tagger.fn;
      if (document.activeElement !== sel) sel.value = p.role || (tr.dataset.manual === 'visitor' ? 'visitor' : 'auto');
      if (document.activeElement !== lab) lab.value = p.label || '';
      lab.hidden = !p.role;
      tr.setAttribute('aria-selected', String(p.id === state.selected));
      if (body.children[i] !== tr) body.insertBefore(tr, body.children[i] || null);
    });
  }

  /** Tabel zona & dwell (hanya kamera berdeteksi). stats: daftar dari server, [] = belum ada zona, null = sembunyikan. */
  function zones(stats) {
    const wrap = $('lv-zones-wrap');
    wrap.hidden = stats === null;
    if (stats === null) return;
    $('lv-zones-empty').hidden = stats.length > 0;
    $('lv-zones').hidden = stats.length === 0;
    const body = $('lv-zones').querySelector('tbody');
    const rows = stats.map((z) => {
      const tr = document.createElement('tr');
      const cells = [z.name, z.inside, z.visits, z.visits ? fmtDwell(z.avg_s) : '–', z.max_s || z.longest_now_s ? fmtDwell(Math.max(z.max_s, z.longest_now_s)) : '–'];
      cells.forEach((v, i) => {
        const td = document.createElement('td');
        if (i) td.className = 'num';
        td.textContent = v;
        tr.append(td);
      });
      return tr;
    });
    body.replaceChildren(...rows);
  }

  $('lv-table').querySelector('tbody').addEventListener('click', (e) => {
    const tr = e.target.closest('tr');
    if (!tr) return;
    const id = Number(tr.dataset.id);
    state.selected = state.selected === id ? null : id;
    state.rows.forEach((row, rid) => row.setAttribute('aria-selected', String(rid === state.selected)));
  });

  window.PS = window.PS || {};
  window.PS.live = window.PS.live || {};
  window.PS.live.panel = { reset, queueEvents, releaseEvents, update, selected, zones, setTagger: (fn) => { tagger.fn = fn; } };
})();
