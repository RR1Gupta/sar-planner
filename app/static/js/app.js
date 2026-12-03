/* SAR Planner front end: forms -> /api/plan -> map, dashboard, tables. */
(() => {
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = (n, d = 1) => Number(n).toLocaleString('en-IN', {minimumFractionDigits: d, maximumFractionDigits: d});
const KM_PER_NM = 1.852;
const WIDE = ['overview', 'reports'];
const LIMITS = [
  'Educational / demonstration prototype. Not an operational decision-making system; not validated against IAMSAR Vol. II (ICAO Doc 9731).',
  'The probability model is illustrative: Monte-Carlo tracks driven by your inputs and the editable uncertainty assumptions, not an operationally validated distribution.',
  'Geometric area coverage is not probability of detection (POD). The POD shown is an exponential approximation of coverage factor; verify against IAMSAR before use.',
  'Sweep width is a user input. Use IAMSAR tables for the actual aircraft, target and conditions.',
  'Wind is assumed constant; terrain, airspace and sea-state/drift are not modelled.',
  'Expanding-square and sector patterns are simplified geometric constructions clipped to the search region.'
];

let plan = null, subState = {}, incidentId = null, pickMode = false, timer = null;
let lastFitKey = '', lastGeomKey = '', skipReset = false, charts = {};
let post = null, postSeq = 0, postMax = 1;   // Bayesian update from /api/update (null until fetched)

/* ---------------- map ---------------- */
const map = L.map('map', {worldCopyJump: true}).setView([20.5, 78.9], 5);
const osm = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 18, attribution: '&copy; OpenStreetMap contributors'});
const dark = L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {maxZoom: 18, attribution: '&copy; OpenStreetMap contributors &copy; CARTO'});
dark.addTo(map);
const G = {};
const overlays = {};
[['lkp', 'Last Known Position'], ['est', 'Estimated position'], ['area', 'Search area'], ['contour', 'Probability contours'],
 ['heat', 'Probability heatmap'], ['subarea', 'Sub-areas'], ['route', 'Search pattern']].forEach(([k, name]) => {
  G[k] = L.layerGroup().addTo(map); overlays[name] = G[k];
});
L.control.layers({'Dark basemap': dark, 'OpenStreetMap': osm}, overlays, {collapsed: true, position: 'topright'}).addTo(map);
L.control.scale({imperial: false, position: 'bottomright'}).addTo(map);
const legend = L.control({position: 'bottomleft'});
legend.onAdd = () => {
  const d = L.DomUtil.create('details', 'legend');
  d.innerHTML = '<summary>Legend</summary><div class="legend-body">' +
    '<i class="dot" style="background:#43d17c"></i>Last Known Position<br><i class="dot" style="background:#ff5d5d"></i>Estimated position' +
    '<br><i style="border-color:#3fd0e0"></i>Search area<br><i style="border-color:#9b8cff;border-top-style:dashed"></i>Probability contours 50/90/99%' +
    '<br><i style="border-color:#6f84a3;border-top-width:1px"></i>Sub-areas (green = searched)<br><i style="border-color:#ffb020"></i>Search route' +
    '<br><i style="border-color:#ff5d5d;border-top-style:dotted"></i>Estimated track<br>Heatmap: illustrative density</div>';
  L.DomEvent.disableClickPropagation(d);
  return d;
};
legend.addTo(map);
map.on('click', e => {
  if (!pickMode) return;
  pickMode = false; map.getContainer().style.cursor = ''; $('#btn-pick').textContent = 'Pick LKP on the map';
  $('#lat').value = e.latlng.lat.toFixed(5); $('#lon').value = e.latlng.wrap().lng.toFixed(5); schedule();
});

/* ---------------- navigation ---------------- */
function show(view) {
  document.body.className = 'view-' + view + (WIDE.includes(view) ? ' wide' : view === 'map' ? ' fullmap' : '');
  $$('[data-panel]').forEach(p => p.hidden = p.dataset.panel !== view);
  $$('#nav button').forEach(b => b.classList.toggle('on', b.dataset.view === view));
  setTimeout(() => map.invalidateSize(), 60);
}
$('#nav').addEventListener('click', e => { const b = e.target.closest('button[data-view]'); if (b) show(b.dataset.view); });

/* ---------------- form <-> payload ---------------- */
function gather() {
  const p = {incident: {}, region: {}, pattern: {}, coverage: {}, subareas: {}};
  $$('[data-g]').forEach(el => {
    if (el.type === 'radio' && !el.checked) return;
    p[el.dataset.g][el.name] = el.type === 'checkbox' ? el.checked : el.value;
  });
  return p;
}
function fill(p) {
  $$('[data-g]').forEach(el => {
    const g = p[el.dataset.g]; if (!g || !(el.name in g)) return;
    if (el.type === 'radio') el.checked = g[el.name] === el.value;
    else if (el.type === 'checkbox') el.checked = !!g[el.name];
    else el.value = g[el.name] ?? '';
  });
}
function schedule() { clearTimeout(timer); timer = setTimeout(compute, 350); }
document.addEventListener('input', e => { if (e.target.matches('[data-g]')) schedule(); });
document.addEventListener('change', e => { if (e.target.matches('[data-g]')) schedule(); });

function showErrors(list) {
  const box = $('#errors');
  box.hidden = !list.length;
  box.innerHTML = list.length ? '<b>Please check your input</b><ul>' + list.map(x => `<li>${esc(x)}</li>`).join('') + '</ul>' : '';
}

async function compute() {
  const p = gather();
  if (['lat', 'lon', 'speed', 'heading', 'elapsed'].some(k => String(p.incident[k] ?? '').trim() === '')) { showErrors([]); return; }
  document.body.classList.add('busy');
  try {
    const r = await fetch('/api/plan', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(p)});
    const j = await r.json();
    if (!r.ok) { showErrors(j.errors || ['Calculation failed.']); return; }
    showErrors([]);
    const skip = new Set(['incident_name', 'notes', 'aircraft_id']);
    const inc = Object.fromEntries(Object.entries(p.incident).filter(([k]) => !skip.has(k)));
    const geomKey = JSON.stringify([inc, p.region, p.subareas]);
    if (geomKey !== lastGeomKey && !skipReset) subState = {};
    skipReset = false; lastGeomKey = geomKey;
    plan = j;
    render(JSON.stringify([inc, p.region]));
  } catch (err) {
    console.error(err.stack || err); showErrors(['Could not reach the server: ' + err.message]);
  } finally { document.body.classList.remove('busy'); }
}

/* ---------------- rendering ---------------- */
function render(fitKey) {
  renderTiles(); renderArea(); renderSensitivity(); renderMap(fitKey); renderPatterns(); renderCoverage(); renderSubareas();
}
const kv = (id, rows) => { $(id).innerHTML = rows.map(([k, v, big]) => `<dt>${esc(k)}</dt><dd${big ? ' class="big"' : ''}>${esc(v)}</dd>`).join(''); };
const searchedKm2 = () => plan.subareas.filter(s => subState[s.id]?.searched).reduce((a, s) => a + s.area_km2, 0);

function renderTiles() {
  const i = plan.incident, m = plan.movement, r = plan.region, pt = plan.pattern, c = plan.coverage;
  const done = plan.subareas.filter(s => subState[s.id]?.searched).length;
  const T = [
    ['Incident', i.incident_name, `${i.aircraft_id || 'no aircraft ID'} - ${plan.flight_state_label}`],
    ['Last Known Position', `${fmt(i.lat, 4)}, ${fmt(i.lon, 4)}`, `heading ${fmt(i.heading, 0)} deg true`],
    ['Estimated position', `${fmt(m.est_lat, 4)}, ${fmt(m.est_lon, 4)}`, `${fmt(m.distance_km)} km on ${fmt(m.bearing_from_lkp, 0)} deg from LKP`],
    ['Total search area', `${fmt(r.area_km2, 0)} km2`, `${Math.round(r.confidence * 100)}% ${r.shape}`],
    ['Desired coverage', `${fmt(c.desired_pct, 0)}%`, `target ${fmt(c.target_km2, 0)} km2, remaining ${fmt(c.remaining_km2, 0)} km2`],
    ['Search pattern', pt.name, pt.target === 'all' ? 'whole search area' : 'sub-area ' + pt.target],
    ['Estimated route distance', `${fmt(pt.length_km, 0)} km`, `${fmt(pt.length_km / KM_PER_NM, 0)} NM in ${pt.n_legs} legs`],
    ['Sub-areas', `${done} of ${plan.subareas.length} searched`, `${fmt(searchedKm2(), 0)} km2 marked searched`],
  ];
  $('#tiles').innerHTML = T.map(([a, b, c2]) => `<div class="tile"><small>${esc(a)}</small><b>${esc(b)}</b><span>${esc(c2)}</span></div>`).join('');
  $('#o-empty').hidden = true;
  drawCharts();
}
function drawCharts() {
  if (typeof Chart === 'undefined') return;
  Chart.defaults.color = '#8da2c0'; Chart.defaults.borderColor = '#223756';
  const c = plan.coverage, searched = searchedKm2();
  const d1 = {labels: ['Target still to search', 'Already covered (target)', 'Outside target'], datasets: [{
    data: [c.remaining_km2, Math.min(c.already_km2, c.target_km2), Math.max(c.total_km2 - c.target_km2, 0)],
    backgroundColor: ['#ffb020', '#43d17c', '#223756'], borderWidth: 0}]};
  const d2 = {labels: plan.subareas.map(s => s.id), datasets: [{label: 'Probability share (%)',
    data: plan.subareas.map(s => +((s.prob_share || 0) * 100).toFixed(1)),
    backgroundColor: plan.subareas.map(s => subState[s.id]?.searched ? '#43d17c' : '#3fd0e0')}]};
  charts.cov?.destroy(); charts.sub?.destroy();
  charts.cov = new Chart($('#ch-cov'), {type: 'doughnut', data: d1, options: {plugins: {legend: {position: 'bottom'}}}});
  charts.sub = new Chart($('#ch-sub'), {type: 'bar', data: d2, options: {plugins: {legend: {display: false}}, scales: {y: {beginAtZero: true}}}});
}

function renderSensitivity() {
  const sn = plan.sensitivity, rows = sn.drivers;
  $('#sens-hint').textContent = rows.length
    ? `Each assumption is scaled to ${sn.scale_low * 100}% and ${sn.scale_high * 100}% of its value (all else fixed, same ${sn.n_samples.toLocaleString('en-IN')} simulated tracks). ` +
      `Base search area ${fmt(sn.base_km2, 0)} km2. Biggest driver: ${rows[0].label}.`
    : 'No uncertainty inputs are non-zero, so there is nothing to vary.';
  $('#sens-tbl tbody').innerHTML = rows.map(r => `<tr><td>${esc(r.label)}</td><td>${fmt(r.low_pct, 0)}%</td><td>+${fmt(r.high_pct, 0)}%</td><td><b>${fmt(r.swing_pct, 0)}%</b></td></tr>`).join('');
  if (typeof Chart === 'undefined') return;
  charts.sens?.destroy();
  charts.sens = new Chart($('#ch-sens'), {type: 'bar', data: {labels: rows.map(r => r.label), datasets: [
    {label: 'x0.5', data: rows.map(r => +r.low_pct.toFixed(1)), backgroundColor: '#3fd0e0'},
    {label: 'x1.5', data: rows.map(r => +r.high_pct.toFixed(1)), backgroundColor: '#ffb020'}]},
    options: {indexAxis: 'y', plugins: {legend: {position: 'bottom'}, tooltip: {callbacks: {label: c => `${c.dataset.label}: ${c.parsed.x > 0 ? '+' : ''}${c.parsed.x}% area`}}},
              scales: {x: {title: {display: true, text: 'Change in search area (%)'}}}}});
}

function renderArea() {
  const m = plan.movement, r = plan.region, inc = plan.incident;
  kv('#area-kv', [
    ['Estimated position', `${fmt(m.est_lat, 4)}, ${fmt(m.est_lon, 4)}`],
    ['Ground speed / track', `${fmt(m.ground_speed_kt)} kt / ${fmt(m.track_deg)} deg`],
    ['Distance (effective)', `${fmt(m.distance_km)} km (speed x elapsed: ${fmt(m.naive_distance_km)} km)`],
    ['Effective time', `${fmt(m.t_eff_h, 2)} h`],
    ['Spread along / across track (1-sigma)', `${fmt(m.sigma_along_km)} / ${fmt(m.sigma_cross_km)} km`],
    ['Simulated tracks inside region', `${fmt(r.poc * 100)}% (illustrative)`],
    ['Search area', `${fmt(r.area_km2, 0)} km2`, true],
  ]);
  $('#calc-log').innerHTML = plan.calc_log.map(l => `<li>${esc(l)}</li>`).join('');
}

const defaultPod = () => { const v = parseFloat($('#sub-pod').value) / 100; return Number.isFinite(v) ? Math.min(Math.max(v, 0), 1) : 0.7; };
const podOf = id => subState[id]?.searched ? (subState[id].pod ?? defaultPod()) : null;
function subStyle(id) {
  const done = subState[id]?.searched;
  if (done) return {color: '#43d17c', weight: 1, fillColor: '#43d17c', fillOpacity: .28};
  const c = post && post.n_searched ? post.cells.find(x => x.id === id) : null;   // updated density shading
  if (c) return {color: '#ffb020', weight: 1, fillColor: '#ffb020', fillOpacity: .06 + .34 * (c.posterior / postMax)};
  return {color: '#6f84a3', weight: 1, fillColor: '#6f84a3', fillOpacity: .03};
}
function renderMap(fitKey) {
  Object.values(G).forEach(g => g.clearLayers());
  let areaLayer = null, lkpLL = null;
  const ll = c => [c[1], c[0]];
  plan.geojson.features.forEach(f => {
    const p = f.properties, k = p.kind;
    if (k === 'lkp') lkpLL = ll(f.geometry.coordinates), L.circleMarker(ll(f.geometry.coordinates), {radius: 8, color: '#fff', weight: 2, fillColor: '#43d17c', fillOpacity: 1}).bindTooltip('Last Known Position').addTo(G.lkp);
    else if (k === 'estimate') L.circleMarker(ll(f.geometry.coordinates), {radius: 8, color: '#fff', weight: 2, fillColor: '#ff5d5d', fillOpacity: 1}).bindTooltip('Estimated position (dead reckoning)').addTo(G.est);
    else if (k === 'track') L.polyline(f.geometry.coordinates.map(ll), {color: '#ff5d5d', weight: 2, dashArray: '2 6'}).addTo(G.est);
    else if (k === 'search_area') {
      areaLayer = L.geoJSON(f, {style: {color: '#3fd0e0', weight: 2.5, fillColor: '#3fd0e0', fillOpacity: .07}}).addTo(G.area);
      areaLayer.bindTooltip(`Search area: ${fmt(p.area_km2, 0)} km2`, {sticky: true});
      areaLayer.on('mouseover', () => areaLayer.setStyle({weight: 4, fillOpacity: .16})).on('mouseout', () => areaLayer.setStyle({weight: 2.5, fillOpacity: .07}));
    } else if (k === 'contour') L.geoJSON(f, {style: {color: '#9b8cff', weight: 1, dashArray: '5 5', fill: false}}).bindTooltip(`Contains ${Math.round(p.level * 100)}% of simulated tracks`, {sticky: true}).addTo(G.contour);
    else if (k === 'subarea') {
      const sl = L.geoJSON(f, {style: () => subStyle(p.id)}).bindTooltip(`${p.id}: ${fmt(p.area_km2, 0)} km2, illustrative share ${fmt((p.prob_share || 0) * 100)}%` +
        (subState[p.id]?.asset ? `<br>Asset: ${esc(subState[p.id].asset)}` : ''), {sticky: true}).addTo(G.subarea);
      L.marker(sl.getBounds().getCenter(), {interactive: false, keyboard: false,
        icon: L.divIcon({className: 'sublabel', html: esc(p.id), iconSize: [26, 14]})}).addTo(G.subarea);
    } else if (k === 'route') L.geoJSON(f, {style: {color: '#ffb020', weight: 1.5, opacity: .9}}).bindTooltip(`${p.pattern} route: ${fmt(p.length_km)} km`, {sticky: true}).addTo(G.route);
    else if (k === 'start') L.circleMarker(ll(f.geometry.coordinates), {radius: 6, color: '#201400', weight: 2, fillColor: '#ffb020', fillOpacity: 1}).bindTooltip('Search start').addTo(G.route);
  });
  if (plan.heat.length && L.heatLayer) L.heatLayer(plan.heat, {radius: 26, blur: 22, max: 1, minOpacity: .25,
    gradient: {.2: '#1d4ed8', .5: '#3fd0e0', .75: '#ffb020', 1: '#ff5d5d'}}).addTo(G.heat);
  if (areaLayer && fitKey !== lastFitKey) { map.fitBounds(areaLayer.getBounds().extend(lkpLL || areaLayer.getBounds().getCenter()).pad(.15)); lastFitKey = fitKey; }
}

function renderPatterns() {
  const pt = plan.pattern;
  $('#pat-expl').textContent = plan.all_pattern_explanations[pt.type];
  $('#sector-opts').hidden = pt.type !== 'sector';
  const sel = $('#pat-target'), cur = sel.value;
  const want = ['all', ...plan.subareas.map(s => s.id)];
  if (want.join() !== [...sel.options].map(o => o.value).join()) {
    sel.innerHTML = want.map(v => `<option value="${esc(v)}">${v === 'all' ? 'Whole search area' : 'Sub-area ' + esc(v)}</option>`).join('');
    sel.value = want.includes(cur) ? cur : 'all';
  }
  const rows = [
    ['Pattern', pt.name], ['Region area', `${fmt(pt.target_area_km2, 0)} km2`],
    ['Route length', `${fmt(pt.length_km)} km (${fmt(pt.length_km / KM_PER_NM)} NM)`, true],
    ['Legs', pt.n_legs], ['Search effort (length x W)', `${fmt(pt.swept_km2, 0)} km2`],
    ['Unique geometric coverage', `${fmt(pt.geo_coverage_pct)}% (${fmt(pt.overlap_pct)}% of effort overlaps)`],
    ['Coverage factor (swept / area)', fmt(pt.coverage_factor, 2)],
    ['Illustrative POD, 1 - exp(-C)', `${fmt(pt.illustrative_pod * 100)}% (approximation)`],
  ];
  if (pt.spacing_km) rows.splice(4, 0, ['Track spacing S / C = W/S', `${fmt(pt.spacing_km, 2)} km / ${fmt(pt.sweep_width_km / pt.spacing_km, 2)}`]);
  kv('#pat-kv', rows);
  const hints = [];
  if (pt.type === 'parallel' && pt.axis_bearing != null) {
    let d = Math.abs(pt.axis_bearing - pt.bearing) % 180; d = Math.min(d, 180 - d);
    if (d > 15) hints.push(`The region's long axis runs about ${fmt(pt.axis_bearing, 0)} deg true; your legs run ${fmt(pt.bearing, 0)} deg. Legs along the long axis are longer and need fewer turns: try Leg bearing ${fmt(pt.axis_bearing, 0)} to compare.`);
  }
  const note = [...pt.notes, ...hints].map(n => `<li>${esc(n)}</li>`).join('');
  const el = $('#pat-kv');
  let n = $('#pat-notes'); if (!n) { n = document.createElement('ul'); n.id = 'pat-notes'; n.className = 'log'; el.after(n); }
  n.innerHTML = note;
}

function renderCoverage() {
  const c = plan.coverage, pt = plan.pattern, r = plan.region;
  const rows = [
    ['Total search area', `${fmt(c.total_km2, 0)} km2`], ['Desired coverage', `${fmt(c.desired_pct, 0)}%`],
    ['Target area to search', `${fmt(c.target_km2, 0)} km2`, true],
    ['Already covered', `${fmt(c.already_km2, 0)} km2 (${fmt(c.already_pct)}%)`],
    ['Remaining to reach target', `${fmt(c.remaining_km2, 0)} km2`, true],
  ];
  if (pt.route_needed_km != null) rows.push(['Track needed at current sweep width', `${fmt(pt.route_needed_km, 0)} km`]);
  rows.push(['POC: model share of tracks in region', `${fmt(r.poc * 100)}% (illustrative)`]);
  if (pt.illustrative_pos != null) rows.push(['POS = POC x POD (illustrative)', `${fmt(pt.illustrative_pos * 100)}%`]);
  kv('#cov-kv', rows);
}

function renderSubareas() {
  const tb = $('#sub-tbl tbody');
  post = null;
  tb.innerHTML = plan.subareas.map(s => { const st = subState[s.id] || {};
    return `<tr data-id="${esc(s.id)}"><td><b>${esc(s.id)}</b></td><td>${fmt(s.area_km2, 0)}</td>` +
    `<td>${fmt((s.prob_share || 0) * 100)}%</td><td class="upd">-</td>` +
    `<td><input type="text" data-f="asset" placeholder="asset" value="${esc(st.asset || '')}" aria-label="Asset for ${esc(s.id)}"></td>` +
    `<td><input type="text" data-f="pod" inputmode="decimal" ${st.searched ? '' : 'disabled'} placeholder="${fmt(defaultPod() * 100, 0)}" value="${st.pod != null ? +(st.pod * 100).toFixed(1) : ''}" aria-label="POD percent for ${esc(s.id)}"></td>` +
    `<td><input type="checkbox" ${st.searched ? 'checked' : ''} aria-label="${esc(s.id)} searched"></td></tr>`; }).join('');
  updateSubSummary(); refreshPosterior();
}
async function refreshPosterior() {
  if (!plan) return;
  const seq = ++postSeq, pod = {};
  plan.subareas.forEach(s => { const v = podOf(s.id); if (v != null) pod[s.id] = v; });
  const body = {prior: Object.fromEntries(plan.subareas.map(s => [s.id, s.prob_share || 0])), pod,
                areas: Object.fromEntries(plan.subareas.map(s => [s.id, s.area_km2])), poc: plan.region.poc};
  let err = '';
  try {
    const r = await fetch('/api/update', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const j = await r.json();
    if (seq !== postSeq) return;                       // a newer request superseded this one
    if (r.ok) { post = j; postMax = Math.max(...j.cells.map(c => c.posterior), 1e-9); } else { post = null; err = (j.errors || ['Update failed.'])[0]; }
  } catch (e) { if (seq !== postSeq) return; post = null; err = 'Could not reach the server.'; }
  paintPosterior(err);
}
function paintPosterior(err) {
  const note = $('#sub-post-note');
  $$('#sub-tbl tbody tr').forEach(tr => {
    const c = post && post.cells.find(x => x.id === tr.dataset.id), td = tr.querySelector('.upd');
    td.textContent = c ? `${fmt(c.posterior * 100)}%${post.n_searched && c.rank <= 3 ? ` #${c.rank}` : ''}` : '-';
    td.style.fontWeight = c && post.n_searched && c.rank === 1 ? '700' : '';
  });
  if (err) note.textContent = err;
  else if (post && post.n_searched) {
    note.textContent = `Probability of success so far: ${fmt(post.pos_conditional * 100)}% of the search-area probability (${fmt(post.pos_overall * 100)}% overall). ` +
      `Highest remaining ${post.ranked_by}: ${post.ranking.slice(0, 3).join(', ')}. Updated shares assume nothing was found.`;
  } else note.textContent = 'Tick Done on a cell (with its POD) after an unsuccessful search to see probabilities update and the best cell to search next.';
  if (plan) renderMap(lastFitKey);
}
const LAYOUT_NOTE = {
  equal_prob: 'Cuts follow the simulated tracks, so every cell holds about the same probability. Areas differ: cells are small where tracks are dense.',
  aligned: 'Grid rotated to the ellipse axis. Cells follow the region, but corner cells are still small and the centre holds most of the probability.',
  north: 'Plain north-up grid over the bounding box. Simple, but corner cells are slivers and one centre cell can hold a third of the probability.'};
function updateSubSummary() {
  const lay = plan.subarea_layout;
  $('#sub-layout-note').textContent = `${LAYOUT_NOTE[lay.layout] || ''} Share range ${fmt(lay.min_share * 100)}% to ${fmt(lay.max_share * 100)}%.`;
  const n = plan.subareas.filter(s => subState[s.id]?.searched).length, km = searchedKm2();
  $('#sub-summary').textContent = `${n} of ${plan.subareas.length} sub-areas marked searched (${fmt(km, 0)} km2, ${fmt(100 * km / plan.region.area_km2)}% of the search area).`;
}
$('#sub-tbl tbody').addEventListener('input', e => {
  const tr = e.target.closest('tr'); if (!tr) return;
  const id = tr.dataset.id, st = subState[id] || (subState[id] = {}), f = e.target.dataset.f;
  let bayes = false;
  if (e.target.type === 'checkbox') {
    st.searched = e.target.checked; tr.querySelector('[data-f="pod"]').disabled = !e.target.checked; bayes = true;
  } else if (f === 'pod') {
    const v = parseFloat(e.target.value);
    if (Number.isFinite(v)) st.pod = Math.min(Math.max(v, 0), 100) / 100; else delete st.pod;
    bayes = true;
  } else st.asset = e.target.value;
  persist(); updateSubSummary(); renderTiles();
  if (bayes) refreshPosterior(); else renderMap(lastFitKey);
});
$('#sub-pod').addEventListener('input', () => {
  $$('#sub-tbl [data-f="pod"]').forEach(i => i.placeholder = fmt(defaultPod() * 100, 0));
  refreshPosterior();
});
function persist() {
  if (incidentId) fetch(`/api/incidents/${incidentId}/subareas`, {method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({state: subState})});
}
$('#btn-use-searched').addEventListener('click', () => {
  if (!plan) return; $('#already').value = searchedKm2().toFixed(2); schedule();
});

/* ---------------- incidents, sample, export ---------------- */
async function loadSample() {
  const s = await (await fetch('/api/sample')).json();
  fill({incident: s, pattern: {sweep_width_km: '2', spacing_km: '10', bearing: ''}}); incidentId = null; subState = {}; lastFitKey = ''; await compute(); show('map');
}
$('#btn-sample').addEventListener('click', loadSample);
$('#btn-sample-2').addEventListener('click', loadSample);

async function refreshSaved() {
  const list = await (await fetch('/api/incidents')).json();
  $('#saved').innerHTML = list.length ? list.map(i => `<li><span>${esc(i.name)}<br><small>${esc(i.created_utc)} UTC</small></span>` +
    `<span><button data-load="${i.id}">Load</button><button data-del="${i.id}">Delete</button></span></li>`).join('') : '<li>No saved incidents yet.</li>';
}
$('#btn-save').addEventListener('click', async () => {
  const payload = gather();
  const r = await fetch('/api/incidents', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name: payload.incident.incident_name, payload})});
  incidentId = (await r.json()).id; persist(); refreshSaved();
});
$('#saved').addEventListener('click', async e => {
  const l = e.target.dataset.load, d = e.target.dataset.del;
  if (l) {
    const j = await (await fetch('/api/incidents/' + l)).json();
    fill(j.payload); incidentId = j.id; subState = j.subarea_state || {}; skipReset = true; lastFitKey = ''; compute();
  } else if (d) { await fetch('/api/incidents/' + d, {method: 'DELETE'}); if (incidentId == d) incidentId = null; refreshSaved(); }
});
$('#btn-pick').addEventListener('click', () => {
  pickMode = true; map.getContainer().style.cursor = 'crosshair'; $('#btn-pick').textContent = 'Click the map to set the LKP...';
});
function download(blob, name) { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000); }
$('#btn-geojson').addEventListener('click', () => {
  if (!plan) return showErrors(['Run a calculation first.']);
  download(new Blob([JSON.stringify(plan.geojson, null, 2)], {type: 'application/geo+json'}), 'sar_plan.geojson');
});
$('#btn-pdf').addEventListener('click', async () => {
  if (!plan) return showErrors(['Run a calculation first.']);
  const r = await fetch('/api/report', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({payload: gather(), subarea_state: subState})});
  if (!r.ok) return showErrors((await r.json()).errors || ['Report failed.']);
  download(await r.blob(), 'SAR_search_plan.pdf');
});

$('#limits').innerHTML = LIMITS.map(x => `<li>${esc(x)}</li>`).join('');
show('overview'); refreshSaved();
})();
