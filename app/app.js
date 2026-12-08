import { t, setLang, lang, locale, guessLang } from './i18n.js';
import { parseInput, makeDeriver, isBareKey, defaultTypeFor } from './wallet.js';
import { Chart } from './lib.js';

const $ = (id) => document.getElementById(id);
const SAT = 1e8;
const DAY = 86400;

// ---------- Preferences (never the descriptor) ----------
const PREFS_KEY = 'entry-points-prefs';
const PRICES_KEY = 'entry-points-prices';
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
};
const prefs = Object.assign({ lang: guessLang(), network: 'main', currency: 'EUR', gap: 20, log: false, unit: 'btc', range: 'all', hidden: false }, store.get(PREFS_KEY, {}));
const savePrefs = () => store.set(PREFS_KEY, prefs);

// ---------- Node API ----------
let config = { explorer: '', networks: {} };
const api = () => $('api').value.replace(/\/$/, '');
const isTest = (net) => net !== 'main';
// Address data: mainnet from your node; test networks through the server's /<net>/api routes.
const addrApi = (net) => (isTest(net) ? `/${net}/api` : api());
const explorerBase = (net) => (isTest(net) ? (config.networks[net] || `https://mempool.space/${net}`) : $('explorer').value).replace(/\/$/, '');
const txUrl = (txid) => `${explorerBase(state.network)}/tx/${txid}`;

async function getJSON(path, base = api()) {
  for (let attempt = 0; attempt < 4; attempt++) {
    let r;
    try { r = await fetch(base + path); } catch { throw new Error(t('errNetwork')); }
    if (r.status === 429) { await new Promise((ok) => setTimeout(ok, 1500 * (attempt + 1))); continue; }
    if (!r.ok) throw new Error(t('errHttp', { code: r.status, msg: (await r.text()).slice(0, 140) }));
    return r.json();
  }
  throw new Error(t('err429'));
}

async function txsOf(addr) {
  const base = addrApi(state.network);
  const all = await getJSON(`/address/${addr}/txs`, base);
  let confirmed = all.filter((x) => x.status.confirmed);
  while (confirmed.length >= 25) {
    const next = await getJSON(`/address/${addr}/txs/chain/${confirmed[confirmed.length - 1].txid}`, base);
    if (!next.length) break;
    all.push(...next);
    confirmed = next;
  }
  return all;
}

async function pool(items, n, fn) {
  const res = new Array(items.length); let k = 0;
  await Promise.all(Array.from({ length: n }, async () => {
    while (k < items.length) { const i = k++; res[i] = await fn(items[i], i); }
  }));
  return res;
}

async function scan(der, gap) {
  const mine = new Set(); const txs = new Map(); let used = 0;
  for (const c of der.chains) {
    let lastUsed = -1, i = 0;
    while (i <= lastUsed + gap) {
      const batch = Array.from({ length: gap }, (_, j) => i + j);
      const addrs = batch.map((idx) => der.address(c.pos, idx));
      addrs.forEach((a) => mine.add(a));
      status(t('scanning', { chain: t(c.name), from: i, to: i + gap - 1 }), true);
      const res = await pool(addrs, 4, txsOf);
      res.forEach((list, j) => {
        if (list.length) { lastUsed = batch[j]; used++; }
        list.forEach((x) => txs.set(x.txid, x));
      });
      i += gap;
    }
  }
  return { mine, txs: [...txs.values()], used };
}

// ---------- Prices ----------
async function priceHistory(cur) {
  const r = await getJSON(`/v1/historical-price?currency=${cur}`);
  return (r.prices || []).filter((p) => p[cur] > 0).map((p) => ({ t: p.time, p: p[cur] })).sort((a, b) => a.t - b.t);
}
async function priceAt(cur, ts) {
  const r = await getJSON(`/v1/historical-price?currency=${cur}&timestamp=${ts}`);
  const p = (r.prices || [])[0];
  return p && p[cur] > 0 ? { t: p.time, p: p[cur] } : null;
}
function interpolate(series, ts) {
  if (!series.length) return null;
  if (ts <= series[0].t) return series[0].p;
  if (ts >= series[series.length - 1].t) return series[series.length - 1].p;
  let a = 0, b = series.length - 1;
  while (b - a > 1) { const m = (a + b) >> 1; if (series[m].t <= ts) a = m; else b = m; }
  const f = (ts - series[a].t) / (series[b].t - series[a].t);
  return series[a].p + f * (series[b].p - series[a].p);
}

// ---------- Accounting ----------
function toMoves(txs, mine) {
  const now = Math.floor(Date.now() / 1000);
  return txs.map((x) => {
    const inSum = x.vout.filter((o) => mine.has(o.scriptpubkey_address)).reduce((s, o) => s + o.value, 0);
    const outSum = x.vin.filter((v) => v.prevout && mine.has(v.prevout.scriptpubkey_address)).reduce((s, v) => s + v.prevout.value, 0);
    return { txid: x.txid, t: x.status.block_time || now, pending: !x.status.confirmed, net: inSum - outSum };
  }).filter((m) => m.net !== 0).sort((a, b) => a.t - b.t);
}

function compute(moves, edits, now) {
  let sats = 0, cost = 0, invested = 0, entries = 0;
  const steps = [];
  for (const m of moves) {
    m.used = m.net > 0 && edits[m.txid] != null ? edits[m.txid] : m.price;
    if (m.net > 0) {
      const b = m.net / SAT;
      sats += m.net; cost += b * m.used; invested += b * m.used; entries++;
    } else {
      const avg = sats > 0 ? cost / (sats / SAT) : 0;
      sats += m.net; cost -= (-m.net / SAT) * avg;
      if (sats <= 0) { sats = 0; cost = 0; }
    }
    steps.push({ t: m.t, avg: sats > 0 ? cost / (sats / SAT) : null });
  }
  const balance = sats / SAT, value = balance * now;
  return { balance, cost, invested, entries, value, avg: balance > 0 ? cost / balance : 0, pnl: value - cost, pct: cost > 0 ? (value / cost - 1) * 100 : null, steps };
}

// ---------- Demo ----------
function demoMoves() {
  let seed = 21;
  const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const now = Math.floor(Date.now() / 1000);
  const moves = [];
  for (let ts = now - Math.round(4.6 * 365 * DAY); ts < now - 20 * DAY; ts += Math.round((25 + rnd() * 50) * DAY)) {
    const big = rnd() < 0.15;
    moves.push({ txid: `demo${ts}`.padEnd(64, '0'), t: ts, pending: false, net: Math.round((big ? 0.04 + rnd() * 0.08 : 0.003 + rnd() * 0.02) * SAT) });
  }
  const k = Math.floor(moves.length * 0.7);
  moves.splice(k, 0, { txid: `demoout${moves[k].t}`.padEnd(64, '0'), t: moves[k].t - 5 * DAY, pending: false, net: -Math.round(0.05 * SAT) });
  return moves;
}

// ---------- Formatting ----------
const mask = '•••••';
const money = (v, digits = 0) => (prefs.hidden ? mask : new Intl.NumberFormat(locale(), { style: 'currency', currency: state.currency, maximumFractionDigits: digits }).format(v));
const marketMoney = (v) => new Intl.NumberFormat(locale(), { style: 'currency', currency: state.currency, maximumFractionDigits: 0 }).format(v);
const amount = (btcs, sign = '') => {
  if (prefs.hidden) return mask;
  if (prefs.unit === 'sats') return `${sign}${Math.round(btcs * SAT).toLocaleString(locale())} sats`;
  return `${sign}${btcs.toLocaleString(locale(), { minimumFractionDigits: 8, maximumFractionDigits: 8 })} ₿`;
};
const pct = (x) => (x == null ? '—' : `${x >= 0 ? '+' : ''}${x.toLocaleString(locale(), { maximumFractionDigits: 1 })} %`);
const date = (ts, long = false) => new Date(ts * 1000).toLocaleDateString(locale(), long ? { day: 'numeric', month: 'long', year: 'numeric' } : { day: '2-digit', month: 'short', year: 'numeric' });
const cssVar = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();

// ---------- UI ----------
let state = null, chart = null;

function status(text, busy = false, error = false) {
  $('status').textContent = text;
  $('status').className = error ? 'error' : '';
  $('progress').hidden = !busy;
}

function render() {
  if (!state) return;
  const { moves, series, now, currency } = state;
  const edits = store.get(PRICES_KEY, {});
  const r = compute(moves, edits, now);
  const cls = r.pnl >= 0 ? 'pos' : 'neg';
  const multiple = r.cost > 0 ? `${(r.value / r.cost).toLocaleString(locale(), { maximumFractionDigits: 2 })}×` : '—';

  $('kpis').innerHTML = `
    <div class="kpi hero"><div class="t">${t('kpiPnlPct')}</div><div class="num ${cls}">${pct(r.pct)}</div><div class="s">${multiple}</div></div>
    <div class="kpi hero"><div class="t">${t('kpiPnl')}</div><div class="num ${cls}">${money(r.pnl)}</div><div class="s">${t('kpiValue')}: ${money(r.value)}</div></div>
    <div class="kpi"><div class="t">${t('kpiBalance')}</div><div class="num">${amount(r.balance)}</div></div>
    <div class="kpi"><div class="t">${t('kpiAvg')}</div><div class="num">${marketMoney(r.avg)}</div></div>
    <div class="kpi"><div class="t">${t('kpiPrice')}</div><div class="num">${marketMoney(now)}</div></div>
    <div class="kpi"><div class="t">${t('kpiCost')}</div><div class="num">${money(r.cost)}</div></div>
    <div class="kpi"><div class="t">${t('kpiInvested')}</div><div class="num">${money(r.invested)}</div></div>
    <div class="kpi"><div class="t">${t('kpiEntries')}</div><div class="num">${r.entries}</div></div>`;

  renderTable(edits);
  renderChart(r);
  document.querySelectorAll('[data-range]').forEach((b) => b.classList.toggle('on', b.dataset.range === prefs.range));
  $('btnLog').classList.toggle('on', prefs.log);
  $('btnUnit').textContent = prefs.unit === 'sats' ? 'sats' : '₿';
  $('btnHide').classList.toggle('on', prefs.hidden);
  $('btnHide').title = prefs.hidden ? t('show') : t('hide');
  document.body.classList.toggle('demo', !!state.demo);
}

function renderTable(edits) {
  const { moves, now, currency } = state;
  $('table').innerHTML = `<thead><tr><th>${t('thDate')}</th><th>${t('thType')}</th><th>${t('thAmount')}</th><th>${t('thPrice')} (${currency})</th><th>${t('thValue')}</th><th>${t('thResult')}</th><th>${t('thTx')}</th></tr></thead><tbody>` +
    [...moves].reverse().map((m) => {
      const b = Math.abs(m.net) / SAT;
      const entry = m.net > 0;
      const edited = entry && edits[m.txid] != null;
      const p = entry && m.used > 0 ? (now / m.used - 1) * 100 : null;
      const tx = state.demo ? '<span class="muted">demo</span>' : `<a class="txlink" href="${txUrl(m.txid)}" target="_blank" rel="noopener noreferrer">${t('viewTx')} ↗ <code>${m.txid.slice(0, 8)}…</code></a>`;
      return `<tr>
        <td>${date(m.t)}${m.pending ? ` · <em>${t('pending')}</em>` : ''}</td>
        <td><span class="tag ${entry ? 'in' : 'out'}">${entry ? t('in') : t('out')}</span></td>
        <td>${amount(b, entry ? '' : '−')}</td>
        <td>${entry ? `<input data-tx="${m.txid}" class="${edited ? 'edited' : ''}" type="number" min="0" step="1" value="${Math.round(m.used)}" title="${t('marketPrice', { p: marketMoney(m.price) })}">` : marketMoney(m.price)}</td>
        <td>${money(b * now)}</td>
        <td class="${p == null ? '' : p >= 0 ? 'pos' : 'neg'}">${entry ? pct(p) : ''}</td>
        <td>${tx}</td></tr>`;
    }).join('') + '</tbody>';
  $('table').querySelectorAll('input[data-tx]').forEach((inp) => inp.addEventListener('change', () => {
    const e = store.get(PRICES_KEY, {});
    const v = inp.value === '' ? NaN : Number(inp.value);
    if (isNaN(v)) delete e[inp.dataset.tx]; else e[inp.dataset.tx] = v;
    store.set(PRICES_KEY, e); render();
  }));
}

function renderChart(r) {
  const { moves, series, now } = state;
  const nowTs = Date.now() / 1000;
  const first = moves[0].t - 45 * DAY;
  const years = { '1': 1, '3': 3, '5': 5 }[prefs.range];
  const t0 = years ? Math.max(first, nowTs - years * 365 * DAY) : first;

  let line = series.filter((p) => p.t >= t0);
  const step = Math.max(1, Math.ceil(line.length / 1500));
  line = line.filter((_, i) => i % step === 0).map((p) => ({ x: p.t * 1000, y: p.p }));
  line.push({ x: nowTs * 1000, y: now });

  const visible = moves.filter((m) => m.t >= t0);
  const entries = visible.filter((m) => m.net > 0), exits = visible.filter((m) => m.net < 0);
  const maxS = Math.max(...moves.map((m) => Math.abs(m.net)));
  const radius = (s) => 4 + 16 * Math.sqrt(Math.abs(s) / maxS);
  const avg = r.steps.filter((p) => p.avg != null).map((p) => ({ x: Math.max(p.t, t0) * 1000, y: p.avg }));
  if (avg.length && r.avg) avg.push({ x: nowTs * 1000, y: r.avg });

  const blue = cssVar('--blue'), orange = cssVar('--orange'), red = cssVar('--red'), muted = cssVar('--muted'), grid = cssVar('--line'), card = cssVar('--card');
  const fmtAxis = (v) => new Intl.NumberFormat(locale(), { style: 'currency', currency: state.currency, notation: 'compact', maximumFractionDigits: 1 }).format(v);

  const data = {
    datasets: [
      { label: 'price', data: line, borderColor: blue, backgroundColor: cssVar('--blue-soft'), fill: true, borderWidth: 1.6, pointRadius: 0, order: 3 },
      { label: 'avg', data: avg, borderColor: orange, borderDash: [6, 5], borderWidth: 2, pointRadius: 0, stepped: 'before', fill: false, order: 2 },
      { label: 'in', type: 'scatter', data: entries.map((m) => ({ x: m.t * 1000, y: m.used, m })), backgroundColor: 'rgba(247,147,26,.78)', borderColor: card, borderWidth: 1.5, pointRadius: entries.map((m) => radius(m.net)), pointHoverRadius: entries.map((m) => radius(m.net) + 3), order: 1 },
      { label: 'out', type: 'scatter', data: exits.map((m) => ({ x: m.t * 1000, y: m.price, m })), backgroundColor: red, borderColor: card, borderWidth: 1.5, pointStyle: 'triangle', pointRadius: exits.map((m) => radius(m.net)), pointHoverRadius: exits.map((m) => radius(m.net) + 3), order: 1 },
    ],
  };
  const options = {
    responsive: true, maintainAspectRatio: false, animation: false,
    interaction: { mode: 'nearest', intersect: false },
    onClick: (evt, els) => {
      const hit = els.find((e) => e.datasetIndex >= 2);
      if (!hit || state.demo) return;
      const m = chart.data.datasets[hit.datasetIndex].data[hit.index].m;
      window.open(txUrl(m.txid), '_blank', 'noopener,noreferrer');
    },
    onHover: (evt, els) => { evt.native.target.style.cursor = !state.demo && els.some((e) => e.datasetIndex >= 2) ? 'pointer' : 'default'; },
    scales: {
      x: { type: 'linear', min: t0 * 1000, max: nowTs * 1000, grid: { color: grid }, ticks: { color: muted, maxTicksLimit: 7, callback: (v) => new Date(v).toLocaleDateString(locale(), { month: 'short', year: '2-digit' }) } },
      y: { type: prefs.log ? 'logarithmic' : 'linear', grid: { color: grid }, ticks: { color: muted, maxTicksLimit: 7, callback: fmtAxis } },
    },
    plugins: {
      legend: { display: false },
      tooltip: {
        filter: (it) => it.datasetIndex !== 1,
        callbacks: {
          title: (its) => new Date(its[0].parsed.x).toLocaleDateString(locale(), { day: 'numeric', month: 'long', year: 'numeric' }),
          label: (it) => {
            const m = it.raw.m;
            if (!m) return `${t('tipPrice')}: ${marketMoney(it.parsed.y)}`;
            const b = Math.abs(m.net) / SAT;
            if (m.net < 0) return [`${t('tipExit')}: ${amount(b, '−')}`, `${t('tipPrice')}: ${marketMoney(m.price)}`];
            return [`${t('tipEntry')}: ${amount(b)}`, `${t('tipPrice')}: ${marketMoney(m.used)}`, `${t('tipToday')}: ${pct(m.used > 0 ? (now / m.used - 1) * 100 : null)}`];
          },
          footer: (its) => (!state.demo && its.some((it) => it.raw.m) ? `↗ ${t('tipClick')}` : ''),
        },
      },
    },
  };
  if (chart) chart.destroy();
  chart = new Chart($('chart'), { type: 'line', data, options });
}

function exportCsv() {
  if (!state) return;
  const { moves, now, currency } = state;
  const rows = [['date', 'type', 'btc', `price_${currency}`, `cost_${currency}`, `value_now_${currency}`, 'return_pct', 'txid']];
  for (const m of moves) {
    const b = m.net / SAT, price = m.net > 0 ? m.used : m.price;
    rows.push([new Date(m.t * 1000).toISOString(), m.net > 0 ? 'in' : 'out', b.toFixed(8), price.toFixed(2), (Math.abs(b) * price).toFixed(2), (Math.abs(b) * now).toFixed(2), m.net > 0 && price > 0 ? ((now / price - 1) * 100).toFixed(2) : '', m.txid]);
  }
  const blob = new Blob([rows.map((r) => r.join(',')).join('\n')], { type: 'text/csv' });
  const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: `${t('csvName')}-${new Date().toISOString().slice(0, 10)}.csv` });
  a.click(); URL.revokeObjectURL(a.href);
}

// ---------- Flows ----------
async function loadPrices(moves, exact) {
  status(t('loadingPrices'), true);
  const cur = state.currency;
  const [series, nowP] = await Promise.all([priceHistory(cur).catch(() => []), getJSON('/v1/prices')]);
  const now = nowP[cur];
  let done = 0;
  await pool(moves, 3, async (m) => {
    if (m.pending) { m.price = now; return; }
    // Prices always come from YOUR node (/api), whatever network the addresses are on.
    // The node returns the closest point at or before the block; if that point is more than
    // two hours away (sparse old data), interpolate between the neighbours on both sides instead.
    const hit = exact ? await priceAt(cur, m.t).catch(() => null) : null;
    if (hit && (Math.abs(hit.t - m.t) <= 2 * 3600 || series.length < 2)) m.price = hit.p;
    else m.price = interpolate(series, m.t) ?? hit?.p ?? null;
    if (exact) status(t('pricing', { n: ++done, total: moves.length }), true);
  });
  if (series.length < 20) { moves.forEach((m) => series.push({ t: m.t, p: m.price })); series.sort((a, b) => a.t - b.t); }
  if (moves.some((m) => m.price == null)) throw new Error(t('errNoPrices'));
  return { series, now };
}

async function run(demo) {
  $('btnAnalyze').disabled = $('btnDemo').disabled = true;
  $('verify').hidden = true;
  try {
    if (!location.protocol.startsWith('http') && api().startsWith('/')) throw new Error(t('errFile'));
    state = { currency: prefs.currency, demo, network: prefs.network };
    let moves, used = 0;
    if (demo) {
      moves = demoMoves();
      $('verify').innerHTML = t('demoNotice');
      $('verify').hidden = false;
    } else {
      const der = makeDeriver(parseInput($('desc').value, $('type').value));
      const notes = der.notices.map((n) => t(n));
      // The key prefix (xpub vs tpub/vpub…) tells which kind of network the wallet lives on.
      if (der.testnet !== isTest(prefs.network)) {
        setNetwork(der.testnet ? 'testnet4' : 'main');
        state.network = prefs.network;
        notes.push(t('netSwitched', { kind: t(der.testnet ? 'kindTest' : 'kindMain'), net: $('network').selectedOptions[0].textContent }));
      }
      $('verify').innerHTML = `${t('firstAddr', { addr: der.address(0, 0) })}<br>${t('firstAddrHint')}` + notes.map((n) => `<br>${n}`).join('');
      $('verify').hidden = false;
      const res = await scan(der, prefs.gap);
      moves = toMoves(res.txs, res.mine);
      used = res.used;
      if (!moves.length) throw new Error(t('errNoMoves'));
    }
    const { series, now } = await loadPrices(moves, !demo);
    Object.assign(state, { moves, series, now });
    $('results').hidden = false;
    render();
    status(demo ? t('demoNotice') : t('done', { addrs: used, moves: moves.length }));
    $('results').scrollIntoView({ behavior: 'smooth', block: 'start' });
  } catch (e) {
    console.error(e);
    status(e.message || String(e), false, true);
  } finally {
    $('btnAnalyze').disabled = $('btnDemo').disabled = false;
  }
}

// ---------- Wiring ----------
function syncBareType() {
  const bare = isBareKey($('desc').value);
  $('typeBox').hidden = !bare;
  if (bare) $('type').value = defaultTypeFor($('desc').value);
}

function setNetwork(net) {
  prefs.network = net; savePrefs();
  $('network').value = net;
  const test = isTest(net);
  document.body.classList.toggle('testnet', test);
  $('testBanner').hidden = !test;
  $('netBadge').hidden = !test;
  $('netBadge').textContent = net;
}

function applyLang() {
  setLang(prefs.lang);
  document.querySelectorAll('[data-lang]').forEach((b) => b.classList.toggle('on', b.dataset.lang === prefs.lang));
  render();
}

$('desc').addEventListener('input', syncBareType);
$('btnAnalyze').addEventListener('click', () => run(false));
$('btnDemo').addEventListener('click', () => run(true));
setNetwork(prefs.network);
$('network').addEventListener('change', () => setNetwork($('network').value));
$('currency').value = prefs.currency;
$('currency').addEventListener('change', () => { prefs.currency = $('currency').value; savePrefs(); if (state) run(state.demo); });
$('gap').value = prefs.gap;
$('gap').addEventListener('change', () => { prefs.gap = Math.max(5, Math.min(200, Number($('gap').value) || 20)); $('gap').value = prefs.gap; savePrefs(); });
document.querySelectorAll('[data-lang]').forEach((b) => b.addEventListener('click', () => { prefs.lang = b.dataset.lang; savePrefs(); applyLang(); }));
document.querySelectorAll('[data-range]').forEach((b) => b.addEventListener('click', () => { prefs.range = b.dataset.range; savePrefs(); render(); }));
$('btnLog').addEventListener('click', () => { prefs.log = !prefs.log; savePrefs(); render(); });
$('btnUnit').addEventListener('click', () => { prefs.unit = prefs.unit === 'btc' ? 'sats' : 'btc'; savePrefs(); render(); });
$('btnHide').addEventListener('click', () => { prefs.hidden = !prefs.hidden; savePrefs(); render(); });
$('btnReset').addEventListener('click', () => { store.set(PRICES_KEY, {}); render(); });
$('btnCsv').addEventListener('click', exportCsv);
window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', render);

fetch('config.json').then((r) => (r.ok ? r.json() : {})).then((c) => {
  config = Object.assign(config, c);
  // "auto": the Mempool app on the same device the user is browsing (umbrelOS serves it on :3006).
  if (config.explorer === 'auto') config.explorer = `${location.protocol}//${location.hostname}:3006`;
  if (state) render();
  if (config.explorer) $('explorer').value = config.explorer;
}).catch(() => {});

applyLang();
