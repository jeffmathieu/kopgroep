'use strict';
const $app = document.getElementById('app');
const store = {
  get(k, d) { try { const v = localStorage.getItem('kopgroep.' + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem('kopgroep.' + k, JSON.stringify(v)); } catch {} },
};
const S = { tab: 'up', group: store.get('group', 'all'), big: store.get('big', true), hide: store.get('hide', false), q: '', index: null, race: null, part: null, shown: 60, open: null, all: false, reveal: false, scroll: 0,
  races: new Set(store.get('races', [])), riders: new Set(store.get('riders', [])), people: null, with: new Map(), find: '' };

const GROUPS = [['all', 'All'], ['mine', '★ My races'], ['riders', '★ My riders'], ['pro', 'Pro men'], ['cx', 'Cyclo-cross'], ['mj', 'Juniors'], ['u17', 'Nieuwelingen'], ['mu', 'U23']];
function inGroup(r, g) {
  if (g === 'all') return true;
  if (g === 'mine') return S.races.has(r.key);
  if (g === 'riders') return S.with.has(r.id);
  if (g === 'cx') return r.disc === 'cx';
  if (g === 'pro') return r.disc === 'road' && r.cat === 'ME';
  return r.cat === { mj: 'MJ', u17: 'U17', mu: 'MU' }[g];
}
const CAT = { ME: 'Elite men', MU: 'U23 men', MJ: 'Junior men', U17: 'Nieuwelingen (U17)' };
const CLS = { '1.UWT': 'WorldTour', '2.UWT': 'WorldTour', '1.Pro': 'ProSeries', '2.Pro': 'ProSeries', CM: 'World championship', CC: 'Continental championship', CN: 'National championship', CDM: 'World Cup', '1.Ncup': 'Nations Cup', '2.Ncup': 'Nations Cup', BEL: 'Belgian calendar' };
const IOC = { NED: 'NL', GER: 'DE', DEN: 'DK', SUI: 'CH', SLO: 'SI', POR: 'PT', CRO: 'HR', GRE: 'GR', RSA: 'ZA', LAT: 'LV', BUL: 'BG', UAE: 'AE', ALG: 'DZ', CHI: 'CL', URU: 'UY', PAR: 'PY', INA: 'ID', MAS: 'MY', PHI: 'PH', TPE: 'TW', IRI: 'IR', KSA: 'SA', CRC: 'CR', GUA: 'GT', HON: 'HN', ESA: 'SV', NCA: 'NI', PUR: 'PR', BAR: 'BB', MGL: 'MN', VIE: 'VN', BRU: 'BN', KUW: 'KW', BRN: 'BH', OMA: 'OM', LBA: 'LY', NGR: 'NG', ANG: 'AO', ZIM: 'ZW', ZAM: 'ZM', MRI: 'MU', SEY: 'SC', MAD: 'MG', BUR: 'BF', NIG: 'NE', KOS: 'XK', MKD: 'MK', BLR: 'BY',
  BEL: 'BE', FRA: 'FR', ITA: 'IT', ESP: 'ES', GBR: 'GB', IRL: 'IE', LUX: 'LU', AUT: 'AT', POL: 'PL', CZE: 'CZ', SVK: 'SK', HUN: 'HU', ROU: 'RO', SRB: 'RS', BIH: 'BA', MNE: 'ME', ALB: 'AL', EST: 'EE', LTU: 'LT', FIN: 'FI', SWE: 'SE', NOR: 'NO', ISL: 'IS', UKR: 'UA', MDA: 'MD', TUR: 'TR', CYP: 'CY', MLT: 'MT', ISR: 'IL', USA: 'US', CAN: 'CA', MEX: 'MX', COL: 'CO', ECU: 'EC', VEN: 'VE', PER: 'PE', BOL: 'BO', ARG: 'AR', BRA: 'BR', PAN: 'PA', CUB: 'CU', DOM: 'DO', AUS: 'AU', NZL: 'NZ', JPN: 'JP', CHN: 'CN', KOR: 'KR', HKG: 'HK', THA: 'TH', SGP: 'SG', IND: 'IN', KAZ: 'KZ', UZB: 'UZ', QAT: 'QA', BHR: 'BH', MAR: 'MA', TUN: 'TN', EGY: 'EG', ERI: 'ER', ETH: 'ET', RWA: 'RW', KEN: 'KE', UGA: 'UG', CMR: 'CM', NAM: 'NA', LIE: 'LI', AND: 'AD', MON: 'MC', SMR: 'SM' };
const flag = c => IOC[c] ? String.fromCodePoint(...[...IOC[c]].map(x => 127397 + x.charCodeAt())) : '🏁';
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const web = u => /^https:\/\//.test(u || '') ? esc(u) : '#';
const D = s => new Date(s + 'T12:00:00');
const today = () => { const d = new Date(); return new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 10); };
const fmt = (s, o) => D(s).toLocaleDateString('en-GB', o);
const short = s => fmt(s, { day: 'numeric', month: 'short' });
const dates = r => r.start === r.end ? fmt(r.start, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }) : `${short(r.start)} to ${fmt(r.end, { day: 'numeric', month: 'long', year: 'numeric' })}`;
function dayName(s) {
  const n = Math.round((D(s) - D(today())) / 864e5);
  const full = fmt(s, { weekday: 'long', day: 'numeric', month: 'long', ...(Math.abs(n) > 200 ? { year: 'numeric' } : {}) });
  return n === 0 ? `Today, ${short(s)}` : n === 1 ? `Tomorrow, ${short(s)}` : n === -1 ? `Yesterday, ${short(s)}` : full;
}
const pct = p => p >= 10 ? Math.round(p) + '%' : p >= 1 ? p.toFixed(0) + '%' : '<1%';
const gap = (s, i) => s === null || s === undefined ? '' : i === 0 ? '' : s < 1 ? 's.t.' : '+' + (s >= 3600 ? Math.floor(s / 3600) + ':' + String(Math.floor(s % 3600 / 60)).padStart(2, '0') : Math.floor(s / 60)) + ':' + String(Math.floor(s % 60)).padStart(2, '0');
const label = r => [r.disc === 'cx' ? 'Cyclo-cross' : null, r.cat === 'ME' && r.disc === 'road' ? null : CAT[r.cat], (CLS[r.cls] && r.name.includes(CLS[r.cls]) ? '' : CLS[r.cls]) ?? (r.kind === 'stage' ? 'Stage race' : r.disc === 'cx' ? null : 'One-day race'), r.kind === 'tt' ? 'time trial' : null].filter(Boolean).join(' · ');

// ---- favourites ----
const star = (kind, id, name, cls = '') => { const on = S[kind].has(id); return `<button class="star ${cls}" data-star="${kind}" data-id="${esc(id)}" aria-pressed="${on}" aria-label="${on ? 'Remove' : 'Add'} ${esc(name)} ${on ? 'from' : 'to'} favourites">${on ? '★' : '☆'}</button>`; };
const rid = (name, nat) => name + '|' + nat;
const nth = n => typeof n !== 'number' ? n : n + (n % 100 > 10 && n % 100 < 14 ? 'th' : { 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th');
async function people() {
  if (S.people) return true;
  try { const r = await fetch('data/riders.json'); if (!r.ok) throw 0; S.people = (await r.json()).map(x => ({ id: rid(x[0], x[1]), name: x[0], nat: x[1], team: x[2], done: x[3], up: x[4] })); link(); return true; }
  catch { return false; }
}
function link() {
  // For each race, which of your riders are in it.
  S.with = new Map();
  for (const p of S.people || []) if (S.riders.has(p.id)) {
    for (const [i, x] of p.done) add(S.index.races[i], p, x);
    for (const [i, x] of p.up) add(S.index.races[i], p, x);
  }
  function add(r, p, x) { if (!r) return; if (!S.with.has(r.id)) S.with.set(r.id, []); S.with.get(r.id).push([p.name, x]); }
}
function mine(r, up) {
  const w = S.with.get(r.id); if (!w) return null;
  if (up) return (w.some(x => x[1] === 1) ? 'Starting: ' : 'Expected: ') + w.filter(x => x[1] === 1 || !w.some(y => y[1] === 1)).map(x => x[0]).join(', ');
  return 'Your riders: ' + w.map(([n, x]) => S.hide || x === '–' ? n : `${n} ${nth(x)}`).join(', ');
}
async function toggle(kind, id) {
  S[kind].has(id) ? S[kind].delete(id) : S[kind].add(id);
  store.set(kind, [...S[kind]]);
  if (kind === 'riders') { await people(); link(); }
}
function favourites() {
  const q = S.find.trim();
  return `<h1>Favourites</h1><input type="search" id="find" placeholder="Find a rider to follow" aria-label="Find a rider" value="${esc(q)}"><div id="found">${found()}</div><div id="mine">${mineList()}</div>`;
}
const fold = t => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ø/gi, 'o').toLowerCase();
function found() {
  const q = fold(S.find.trim()); if (q.length < 2) return '';
  if (!S.people) return '<p class="soft">The riders could not be loaded. Check your connection.</p>';
  const hits = S.people.filter(p => q.split(/\s+/).every(w => fold(p.name).includes(w))).slice(0, 12);
  return hits.length ? `<div class="list">${hits.map(p => `<div class="line"><span class="grow"><b>${flag(p.nat)} ${esc(p.name)}</b><span class="t">${esc(p.team)}</span></span>${star('riders', p.id, p.name)}</div>`).join('')}</div>` : '<p class="soft">No rider matches that.</p>';
}
function mineList() {
  const R = S.index.races, t = today();
  const go = (r, right) => `<button class="link" data-race="${esc(r.id)}"><span class="grow">${esc(r.name)}<span class="t">${esc(label(r))}</span></span><span class="soft">${right}</span></button>`;
  const ps = (S.people || []).filter(p => S.riders.has(p.id));
  let h = '<h2>My riders</h2>';
  h += ps.length ? `<div class="list">${ps.map((p, i) => {
    const up = p.up.map(([k, x]) => [R[k], x]).filter(([r]) => r && r.end >= t).sort((a, b) => a[0].start < b[0].start ? -1 : 1);
    const done = p.done.map(([k, x]) => [R[k], x]).filter(([r]) => r).sort((a, b) => a[0].end < b[0].end ? 1 : -1);
    return `<div class="fav"><div class="line"><span class="grow"><b>${flag(p.nat)} ${esc(p.name)}</b><span class="t">${esc(p.team)}</span></span>${star('riders', p.id, p.name)}</div>
      ${up.length ? `<h3>${up[0][1] ? 'Next' : 'Expected next'}</h3>${up.slice(0, 3).map(([r]) => go(r, short(r.start) + (r.time ? ', ' + r.time : ''))).join('')}` : ''}${done.length ? `<h3>Latest</h3>${done.slice(0, 3).map(([r, x]) => go(r, S.hide ? short(r.end) : `${esc(nth(x))}, ${short(r.end)}`)).join('')}` : ''}</div>`; }).join('')}</div>`
    : `<p class="soft">${S.riders.size && !S.people ? 'Your riders could not be loaded. Check your connection.' : 'Tap the star next to a rider, here or in a race.'}</p>`;
  h += '<h2>My races</h2>';
  const byKey = [...S.races].map(k => { const all = R.filter(r => r.key === k); return [k, all.find(r => r.up && r.end >= t) || all[all.length - 1]]; }).filter(x => x[1]).sort((a, b) => a[1].start < b[1].start ? -1 : 1);
  h += byKey.length ? `<div class="list">${byKey.map(([k, r]) => `<div class="line"><button class="grow" data-race="${esc(r.id)}"><b>${flag(r.country)} ${esc(r.name)}</b><span class="t">${esc(label(r))}<br>${r.up ? '' : 'Last edition: '}${fmt(r.start, { day: 'numeric', month: 'long', year: 'numeric' })}${r.up && r.time ? ', ' + esc(r.time) : ''}</span></button>${star('races', k, r.name)}</div>`).join('')}</div>` : '<p class="soft">Tap the star next to a race to keep it here every year.</p>';
  return h;
}

function list() {
  const up = S.tab === 'up', t = today(), q = S.q.trim().toLowerCase();
  let rs = S.index.races.filter(r => (up ? r.end >= t && r.up : !r.up || r.end < t) && inGroup(r, S.group) && (q ? (r.name + ' ' + (S.hide && !up ? '' : r.win || '')).toLowerCase().includes(q) : !S.big || r.big || S.group === 'mine' || S.group === 'riders'));
  if (!up) rs = rs.filter(r => r.win || r.cat === 'U17' || !r.up).reverse();
  const total = rs.length;
  rs = rs.slice(0, S.shown);
  let html = '', last = null;
  for (const r of rs) {
    const d = up ? (r.start < t ? t : r.start) : r.end;
    if (d !== last) { html += `${last ? '</div>' : ''}<h2 class="day">${dayName(d)}</h2><div class="list">`; last = d; }
    const right = up && r.fav ? `<span class="pct num">${pct(r.fav[1])}</span>` : '';
    const sub = up ? [label(r), r.start < t ? 'under way' : r.kind === 'stage' ? `until ${short(r.end)}` : null, r.fav ? `${r.list ? 'Favourite' : 'Expected favourite'}: ${r.fav[0]}` : null, mine(r, true)]
      : [label(r), r.win ? (S.hide ? 'Winner hidden' : `Won by ${r.win}`) : null, mine(r, false)];
    html += `<div class="line race-line"><button class="race" data-race="${esc(r.id)}"><span class="flag" aria-label="${esc(r.country)}">${flag(r.country)}</span><span class="main"><span class="name">${esc(r.name)}</span><span class="sub" style="display:block">${r.time && up ? `<b class="time num">${esc(r.time)}</b> · ` : ''}${sub.filter(Boolean).map(esc).join('<br>')}</span></span>${right}</button>${star('races', r.key, r.name)}</div>`;
  }
  html += last ? '</div>' : `<div class="empty">${q ? 'No race or winner matches that.' : S.group === 'mine' ? (S.races.size ? 'None of your races here.' : 'You have no favourite races yet. Tap the star next to a race.') : S.group === 'riders' ? (S.riders.size ? 'None of your riders here.' : 'You follow no riders yet. Find them under Favourites, or tap the star next to a rider in a race.') : S.group === 'u17' && up ? 'Belgian Cycling has not published the next nieuwelingen season yet. Last season is under Results.' : 'No races here.' + (S.big ? ' Smaller races are hidden, you can show them in Settings.' : '')}</div>`;
  if (total > rs.length) html += `<button class="wide" data-more>Show more races</button>`;
  return html;
}

function kite(km) {
  // The last 100 km as a line, with a red kite where the race was decided.
  const x = 292 - Math.min(km, 100) / 100 * 280;
  const at = Math.min(Math.max(x, 34), 270), txt = km < 1 ? 'last metres' : `${km} km to go`;
  return `<svg viewBox="0 0 304 74" role="img" aria-label="Decided with ${txt}"><g stroke="var(--line)" stroke-width="2">${[0, 25, 50, 75, 100].map(k => `<path d="M${292 - k * 2.8} 48v8"/>`).join('')}</g>
  <path d="M12 52H292" stroke="var(--soft)" stroke-width="3" stroke-linecap="round"/><path d="M${x} 52H292" stroke="var(--red)" stroke-width="5" stroke-linecap="round"/>
  <path d="M${x} 52V18" stroke="var(--ink)" stroke-width="2"/><path d="M${x} 18h${x > 270 ? -16 : 16}l${x > 270 ? 8 : -8} 14z" fill="var(--red)"/>
  <text x="${at}" y="12" text-anchor="middle" font-size="12" font-weight="700" fill="var(--ink)">${txt}</text>
  <text x="12" y="71" font-size="11" fill="var(--soft)">100 km</text><text x="292" y="71" text-anchor="end" font-size="11" fill="var(--soft)">Finish</text></svg>`;
}
function moment(res) {
  const m = res.moment;
  if (!m && !res.how) return '';
  return `<h2>Where it was decided</h2><div class="moment">${m ? `<div class="big">${esc(m.where)}</div>${m.km ? kite(m.km) : ''}<p>${esc(m.text)}</p>` : `<div class="big">${esc(res.how)}</div>`}
  ${m ? `${res.how ? `<p class="soft small">${esc(res.how)}.</p>` : ''}<p class="small" style="margin:0">From the race report by <a href="${web(m.url)}" target="_blank" rel="noopener">${esc(m.source)}</a></p>` : '<p class="soft small" style="margin:0">Read from the time gaps at the finish.</p>'}</div>`;
}
function table(rows, all, stars) {
  if (!rows.length) return '';
  return `<div class="list"><table class="res">${rows.slice(0, all ? 50 : 10).map((r, i) => `<tr><td class="num">${esc(r[0])}</td><td>${flag(r[2])} ${esc(r[1])}<span class="t">${esc(r[3])}</span></td><td class="num">${gap(r[4], i)}</td>${stars ? `<td class="s">${star('riders', rid(r[1], r[2]), r[1])}</td>` : ''}</tr>`).join('')}</table>${rows.length > 10 ? `<button class="wide" data-all>${all ? 'Show only the top 10' : `Show the top ${rows.length}`}</button>` : ''}</div>`;
}
function result(res, title) {
  let h = moment(res);
  if (res.rows.length) h += `<h2>${title}</h2>${table(res.rows, S.all, S.race.cat !== 'U17')}${res.starters > res.finishers && res.finishers ? `<p class="soft small" style="margin-top:10px">${res.finishers} of ${res.starters} riders finished.</p>` : ''}`;
  if (res.sheet) h += `<p style="margin-top:14px"><a href="${web(res.sheet)}" target="_blank" rel="noopener">Official sheet from Belgian Cycling (PDF)</a></p>`;
  if (res.stages && res.stages.length) h += `<h2>Stages</h2><div class="list">${res.stages.map((s, i) => `<button class="rider" data-open="s${i}" aria-expanded="${S.open === 's' + i}"><span class="top"><span class="who">${esc(s.label)}</span><span class="soft small">${short(s.date)}</span></span><span class="soft small">${esc(s.how || (s.rows[0] ? 'Won by ' + s.rows[0][1] : ''))}</span></button>${S.open === 's' + i ? `<div class="open"><table class="runs">${s.rows.map((r, j) => `<tr><td class="num">${esc(r[0])}</td><td>${flag(r[2])} ${esc(r[1])}</td><td class="num">${gap(r[4], j)}</td></tr>`).join('')}</table></div>` : ''}`).join('')}</div>`;
  if (!h) h = '<div class="empty">The result has not been published yet.</div>';
  return h;
}
function runs(rows) { return `<table class="runs">${rows.map(r => `<tr><td class="num">${esc(r[2])}</td><td>${esc(r[1])}${r[3] ? `<span class="t">${esc(r[3])}</span>` : ''}</td><td>${short(r[0])}</td></tr>`).join('')}</table>`; }
function rider(f, id, max) {
  const on = S.open === id;
  const facts = [f.age ? `${f.age} years` : null, `${f.season}: ${f.wins} ${f.wins === 1 ? 'win' : 'wins'}${f.winsIn ? ` (${f.winsIn})` : ''}, ${f.podiums} ${f.podiums === 1 ? 'podium' : 'podiums'}, ${f.top10} top 10s in ${f.days} race days`,
    f.here && f.here.length ? 'This race: ' + f.here.slice(0, 8).map(([y, n]) => `${nth(n)} in ${y}`).join(', ') : null];
  return `<div class="line card">${star('riders', rid(f.name, f.nat), f.name)}<button class="rider" data-open="${id}" aria-expanded="${on}"><span class="top"><span class="who">${flag(f.nat)} ${esc(f.name)}</span><span class="pct num">${pct(f.pct)}</span></span>
  ${max ? `<span class="bar" style="display:block"><i style="width:${Math.max(1.5, f.pct / max * 100)}%"></i></span>` : `<span class="why" style="display:block">${esc(f.why)}</span>`}
  <span class="soft small" style="display:block">${facts.filter(Boolean).map(esc).join('<br>')}</span></button></div>
  ${on ? `<div class="open">${f.team ? `<p class="small soft">${esc(f.team)}</p>` : ''}<h3>Best of ${esc(f.season)}</h3>${f.best.length ? runs(f.best) : '<p class="small soft">No top 20 yet.</p>'}<h3>Latest races</h3>${runs(f.last)}</div>` : ''}`;
}
function sheet() {
  const r = S.race, up = !!r.favs || r.up;
  const key = (S.index.races.find(x => x.id === r.id) || {}).key || r.id;
  const parts = [];
  if (r.favs) parts.push(['fav', 'Favourites'], ['watch', 'To watch']);
  if (r.result) parts.push(['now', 'Result']);
  if (r.last) parts.push(['last', 'Last year']);
  const p = parts.some(x => x[0] === S.part) ? S.part : (parts[0] || [])[0];
  let h = `<button class="back" data-back>‹ ${{ up: 'Coming up', done: 'Results', fav: 'Favourites' }[S.tab]}</button><div class="title"><h1>${esc(r.name)}</h1>${star('races', key, r.name)}</div><p class="facts">${esc(dates(r))}${r.time ? `<br><b class="time num">Starts at ${esc(r.time)}</b> (<a href="${web(r.timeUrl)}" target="_blank" rel="noopener">programme</a>)` : r.up && r.kind === 'day' ? '<br>Start time not known yet' : ''}<br>${flag(r.country)} ${esc([r.venue, label(r), r.series].filter(Boolean).join(' · '))}</p>`;
  if (parts.length > 1) h += `<div class="seg">${parts.map(([k, n]) => `<button data-part="${k}" aria-pressed="${k === p}">${n}</button>`).join('')}</div>`;
  if (p === 'fav') {
    const max = r.favs[0].pct, rest = 100 - r.favs.reduce((a, f) => a + f.pct, 0);
    h += `<p class="note">${r.basis === 'startlist' ? `Based on the <a href="${web(r.listUrl)}" target="_blank" rel="noopener">official start list</a>.` : r.early ? 'Early estimate. There is no start list yet, so these are the riders we expect. Some may not start.' : 'We have no official start list yet, so these are the riders we expect. Some may not start.'}</p>`;
    h += `<div class="list">${r.favs.map((f, i) => rider(f, 'f' + i, max)).join('')}</div><p class="soft small" style="margin-top:10px">Everyone else together: ${pct(Math.max(rest, 0))}. Chances are calculated from results, they are not betting odds.</p>`;
  } else if (p === 'watch') {
    h += r.watch.length ? `<p class="soft">Riders outside the top five favourites who could surprise.</p><div class="list">${r.watch.map((f, i) => rider(f, 'w' + i, 0)).join('')}</div>` : '<div class="empty">Nobody stands out yet.</div>';
  } else if (p === 'now') h += S.hide && !S.reveal ? '<div class="empty"><p>Results are hidden.</p><button class="wide" data-reveal>Show this result</button></div>' : result(r.result, 'Result');
  else if (p === 'last') h += `<p class="soft">${esc(r.last.name)}, ${fmt(r.last.date, { day: 'numeric', month: 'long', year: 'numeric' })}</p>` + result(r.last, 'Top finishers');
  else h += `<div class="empty">${r.cat === 'U17' ? 'We do not calculate win chances for riders this young.' : r.kind === 'tt' ? 'There are no win chances for time trials.' : 'Not enough earlier results to say anything useful yet.'}</div>`;
  if (r.cat === 'U17' && r.up) h += '<p class="soft small" style="margin-top:14px">There are no win chances for riders this young.</p>';
  if (up && !r.last) h += '<p class="soft small" style="margin-top:14px">We found no edition of this race last season.</p>';
  if (r.link) h += `<p style="margin-top:20px"><a href="${web(r.link)}" target="_blank" rel="noopener">Race page at the UCI</a></p>`;
  return h;
}
function settings() {
  const sc = S.index.score, one = sc['road day'], x = sc['cx day'];
  const sw = (k, t, d) => `<button class="row" role="switch" aria-checked="${S[k]}" data-set="${k}"><span>${t}<br><span class="soft small">${d}</span></span><span class="switch"></span></button>`;
  const line = (n, s) => s ? `<p>${n}: the top favourite won ${s.top1}% of ${s.races} races, and the winner was in the top five ${s.top5}% of the time.</p>` : '';
  return `<h1>Settings</h1><div class="list">${sw('big', 'Main races only', 'WorldTour, ProSeries, World Cups, C1 crosses, championships and youth cups')}${sw('hide', 'Hide results', 'Winners stay hidden until you open them')}</div>
  <h2>How good are the win chances?</h2>${line('Road one-day races', one)}${line('Cyclo-cross', x)}<p class="soft small">Measured on past elite races the model had not learned from, with the starters known. Before the start list is out it is less certain.</p>
  <h2>Data</h2><p>Updated ${new Date(S.index.made).toLocaleString('en-GB', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })}.</p>${S.index.notes.map(n => `<p class="note">${esc(n)}</p>`).join('')}
  <p class="soft small">Calendar and results: UCI. ${S.index.u17 === false ? 'Belgian junior races' : 'Nieuwelingen and Belgian youth races'}: Belgian Cycling. Decisive moments: race reports, linked on each race.</p>`;
}
function draw() {
  for (const b of document.querySelectorAll('#tabs button')) b.dataset.tab === S.tab ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current');
  if (!S.index) return;
  if (S.race) $app.innerHTML = sheet();
  else if (S.tab === 'fav') $app.innerHTML = favourites();
  else if (S.tab === 'more') $app.innerHTML = settings();
  else {
    $app.innerHTML = `<h1>${S.tab === 'up' ? 'Coming up' : 'Results'}</h1><div class="chips">${GROUPS.filter(g => g[0] !== 'u17' || S.index.u17 !== false).map(([k, n]) => `<button data-group="${k}" aria-pressed="${S.group === k}">${n}</button>`).join('')}</div><input type="search" placeholder="${S.tab === 'up' ? 'Find a race' : 'Find a race or winner'}" aria-label="Search" value="${esc(S.q)}"><div id="list">${list()}</div>`;
    const c = $app.querySelector('.chips [aria-pressed=true]');
    if (c) c.parentNode.scrollLeft = c.offsetLeft - 60;
  }
}
async function openRace(id) {
  S.scroll = scrollY;
  try {
    const r = await fetch(`data/race/${encodeURIComponent(id)}.json`);
    if (!r.ok) throw 0;
    Object.assign(S, { race: await r.json(), part: null, open: null, all: false, reveal: false });
    history.pushState({ race: id }, '');
    draw(); scrollTo(0, 0);
  } catch { $app.insertAdjacentHTML('afterbegin', '<p class="note">This race could not be loaded. Check your connection and try again.</p>'); scrollTo(0, 0); }
}
function close() { S.race = null; draw(); scrollTo(0, S.scroll); }
addEventListener('popstate', () => { if (S.race) close(); });
document.addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  const d = b.dataset;
  if (d.star) {
    toggle(d.star, d.id).then(() => { if (S.tab === 'fav' && !S.race) { document.getElementById('found').innerHTML = found(); document.getElementById('mine').innerHTML = mineList(); } else if (!S.race && S.group !== 'all') { const y = scrollY; draw(); scrollTo(0, y); } else { const on = S[d.star].has(d.id); b.setAttribute('aria-pressed', on); b.textContent = on ? '★' : '☆'; b.setAttribute('aria-label', b.getAttribute('aria-label').replace(/^(Add|Remove)/, on ? 'Remove' : 'Add').replace(/(to|from) favourites$/, on ? 'from favourites' : 'to favourites')); } });
  }
  else if (d.tab) { S.race = null; S.tab = d.tab; S.shown = 60; S.q = ''; S.find = ''; draw(); scrollTo(0, 0); if (d.tab === 'fav' && !S.people) people().then(() => S.tab === 'fav' && !S.race && draw()); }
  else if (d.group) { S.group = d.group; store.set('group', d.group); S.shown = 60; draw(); }
  else if (d.race) openRace(d.race);
  else if ('back' in d) history.back();
  else if (d.part) { S.part = d.part; S.open = null; S.all = false; draw(); }
  else if (d.open) { S.open = S.open === d.open ? null : d.open; draw(); }
  else if ('all' in d) { S.all = !S.all; draw(); }
  else if ('more' in d) { S.shown += 60; document.getElementById('list').innerHTML = list(); }
  else if ('reveal' in d) { S.reveal = true; draw(); }
  else if (d.set) { S[d.set] = !S[d.set]; store.set(d.set, S[d.set]); draw(); }
});
document.addEventListener('input', e => { if (e.target.id === 'find') { S.find = e.target.value; document.getElementById('found').innerHTML = found(); }
  else if (e.target.type === 'search') { S.q = e.target.value; S.shown = 60; document.getElementById('list').innerHTML = list(); } });
async function load() {
  try { const r = await fetch('data/index.json', { cache: 'no-cache' }); if (!r.ok) throw 0; S.index = await r.json(); S.people = null; if (S.group === 'u17' && S.index.u17 === false) S.group = 'all'; if (S.riders.size) await people(); if (!S.race) draw(); }
  catch { if (!S.index) $app.innerHTML = '<div class="empty">The races could not be loaded. Check your connection and open the app again.</div>'; }
}
let seen = Date.now();
document.addEventListener('visibilitychange', () => { if (!document.hidden && Date.now() - seen > 18e5) { seen = Date.now(); load(); } });
load();
if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});
