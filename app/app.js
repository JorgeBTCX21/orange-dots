import { t, setLang, locale, guessLang } from './i18n.js';
import { parseWallets, needsType } from './wallet.js';
import { Chart } from './lib.js';
import { SAT, compute, toMoves, validTxs } from './accounting.js';
import { hostOf, whereIs } from './hosts.js';

const $ = (id) => document.getElementById(id);
const DAY = 86400;

// ---------- Preferences (never the descriptor) ----------
const PREFS_KEY = 'orange-dots-prefs';
const PRICES_KEY = 'orange-dots-prices';
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
};
const prefs = Object.assign({ lang: guessLang(), network: 'main', source: null, tor: false, torPort: null, nodeHost: null, nodePort: null, nodeProto: null, elHost: null, elPort: null, elProto: null, elPrices: null, currency: 'EUR', gap: 20, log: false, unit: 'btc', range: 'all', hidden: false }, store.get(PREFS_KEY, {}));
const savePrefs = () => store.set(PREFS_KEY, prefs);

// ---------- Server configuration ----------
// sources: which mainnet backends this install allows ("public" = mempool.space, "node" = your
// own mempool, "electrum" = your own Fulcrum/Electrs for addresses, with a mempool for prices).
// Empty until the server answers: without its configuration nothing can be looked up (see init).
let config = { sources: [], defaultSource: null, testnets: [], explorers: {}, nodeUrl: null, electrum: null };
const isTest = (net) => net !== 'main';
// Every request goes to this server, which forwards it: /api/<source or test network>/...
const routeFor = (net, source) => `/api/${isTest(net) ? net : source}`;
// Routes served by mempool.space (the public source and the test networks).
const isPublicRoute = (base) => base === '/api/public' || config.testnets.some((n) => base === `/api/${n}`);
// Where a search goes is fixed when it starts: a change in the form (Tor to direct, another node)
// must not send the remaining addresses somewhere else.
let frozen = null;
const freeze = () => ({ tor: torOn(), torPort: prefs.torPort, node: nodeUrl(), electrum: electrumUrl(), prices: electrumPrices() });
const torOn = () => (frozen ? frozen.tor : !!(config.torAlways || (config.tor && prefs.tor)));
// An Electrum server has no prices: with it, prices and transaction links come from a mempool.
function electrumPrices() {
  if (frozen) return frozen.prices;
  if (config.sources.includes(prefs.elPrices) && prefs.elPrices !== 'electrum') return prefs.elPrices;
  return config.sources.includes('node') ? 'node' : 'public';
}
const mempoolOf = (source) => (source === 'electrum' ? electrumPrices() : source);
// Prices always come from the selected mainnet mempool (test coins have no price of their own).
const priceRoute = (source) => `/api/${mempoolOf(source)}`;
function electrumUrl() {
  if (frozen) return frozen.electrum;
  let host = $('elHost').value.trim() || 'umbrel.local';
  if (host.includes(':') && !host.startsWith('[')) host = `[${host}]`;
  return `${$('elProto').value}://${host}:${Number($('elPort').value) || 50001}`;
}
// Your mempool as typed in the page (e.g. its Tailscale IP), unless the server pins its own.
function nodeUrl() {
  if (frozen) return frozen.node;
  let host = $('nodeHost').value.trim() || 'umbrel.local';
  if (host.includes(':') && !host.startsWith('[')) host = `[${host}]`;
  return `${$('nodeProto').value}://${host}:${Number($('nodePort').value) || 3006}`;
}
const nodeTyped = () => config.sources.includes('node') && !config.nodeFixed;
function explorerBase(net, source) {
  const key = isTest(net) ? net : mempoolOf(source);
  if (key === 'node' && nodeTyped()) return nodeUrl();
  let url = config.explorers[key] || '';
  if (url === 'auto') url = `${location.protocol}//${location.hostname}:3006`;
  return url.replace(/\/$/, '');
}
// The servers that will see your addresses, and the mempool that only gives prices (it sees the
// times of your transactions). Used to warn when one of them is not on your network.
function ownServers(source = prefs.source) {
  const node = nodeTyped() ? nodeUrl() : config.nodeUrl;
  const addresses = source === 'electrum' ? (config.electrum?.fixed ? config.electrum.url : electrumUrl()) : source === 'node' ? node : null;
  const prices = source === 'electrum' && electrumPrices() === 'node' ? node : null;
  return { addresses: addresses && hostOf(addresses), prices: prices && hostOf(prices) };
}
const isOutside = (host) => host != null && whereIs(host) === 'outside';
// What somebody else will see with these settings: shown in the page, and asked before a pasted
// key switches to them.
function warnings(network = prefs.network, source = prefs.source) {
  if (isTest(network)) return []; // the test banner says it
  if (source === 'public') return [t(torOn() ? 'publicWarnTor' : 'publicWarn', { n: prefs.gap })];
  const own = ownServers(source);
  return [
    isOutside(own.addresses) && t('outsideWarn', { host: own.addresses, n: prefs.gap }),
    isOutside(own.prices) && t('outsidePricesWarn', { host: own.prices }),
    source === 'electrum' && electrumPrices() === 'public' && t(torOn() ? 'pricesWarnTor' : 'pricesWarn'),
  ].filter(Boolean);
}
const txUrl = (txid) => `${explorerBase(state.network, state.source)}/tx/${txid}`;
// The same transaction on mempool.space's .onion, or null when the link opens your own node or
// Tor is not in use. A normal link would open in the normal browser and show your IP.
function onionTxUrl(txid) {
  const key = isTest(state.network) ? state.network : mempoolOf(state.source);
  const base = torOn() && config.onionExplorers?.[key];
  return base ? `${base}/tx/${txid}` : null;
}
// With Tor, a button that asks first (no address to open by accident, not even with a middle click).
const txLink = (txid, cls, html) => (onionTxUrl(txid)
  ? `<button type="button" class="${cls}" data-txlink="${txid}">${html}</button>`
  : `<a class="${cls}" href="${txUrl(txid)}" target="_blank" rel="noopener noreferrer">${html}</a>`);
const whereLabel = () => (isTest(state.network) ? `mempool.space (${state.network})` : mempoolOf(state.source) === 'node' ? t('whereNode') : 'mempool.space');

// ---------- Network ----------
async function getJSON(base, path, signal = abort?.signal) {
  for (let attempt = 0; attempt < 4; attempt++) {
    let r;
    const headers = { 'X-Orange-Dots': '1' };
    if (base === '/api/node' && nodeTyped()) headers['X-Node-Url'] = nodeUrl();
    // The server only connects to your own network, unless the page has warned about this one.
    const own = { '/api/node': nodeTyped() ? nodeUrl() : config.nodeUrl, '/api/electrum': config.electrum?.fixed ? config.electrum.url : electrumUrl() }[base];
    if (own && isOutside(hostOf(own))) headers['X-Outside'] = '1';
    if (torOn() && isPublicRoute(base) && !config.torAlways) {
      headers['X-Tor'] = '1';
      const port = frozen ? frozen.torPort : prefs.torPort;
      if (port) headers['X-Tor-Port'] = String(port);
    }
    try { r = await fetch(base + path, { headers, signal }); } catch { throw new Error(t(signal?.aborted ? 'cancelled' : 'errNetwork')); }
    if (r.status === 401) { location.href = '/login.html'; throw new Error(t('errLogin')); } // session expired
    if (r.status === 429) { await new Promise((ok) => setTimeout(ok, 1500 * (attempt + 1))); continue; }
    if (!r.ok) {
      const msg = (await r.text()).slice(0, 320);
      throw new Error(base === '/api/electrum' ? t('errElectrum', { msg }) : t('errHttp', { code: r.status, msg }));
    }
    return r.json();
  }
  throw new Error(t('err429'));
}

const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));
// Toggle buttons: the "on" look and, for screen readers, aria-pressed.
const setOn = (el, on) => { el.classList.toggle('on', !!on); el.setAttribute('aria-pressed', on ? 'true' : 'false'); };
const reducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

// The scan in progress can be cancelled: every request carries this signal, taken when its scan
// began. It is also aborted when the scan ends for any other reason (see busy), so an address
// still waiting can never go out later, with the settings of the next search.
let abort = null;
const cancelled = () => !!abort?.signal.aborted;

async function txsOf(addr) {
  const base = routeFor(state.network, state.source);
  // Against mempool.space, a random pause before each address makes the scan look less
  // like one burst of a single wallet (most useful with Tor, where each address has its
  // own circuit). Your own node or Electrum server needs no such care.
  const signal = abort?.signal;
  if (isPublicRoute(base)) await sleep(300 + Math.random() * 1700);
  if (signal?.aborted) throw new Error(t('cancelled'));
  // Your Electrum server, as typed in the page (the server may pin its own instead).
  const q = base === '/api/electrum' && !config.electrum?.fixed ? `?srv=${encodeURIComponent(electrumUrl())}` : '';
  const page = async (path) => {
    const list = await getJSON(base, `/address/${addr}/txs${path}${q}`, signal);
    if (!validTxs(list)) throw new Error(t('errBadData'));
    return list;
  };
  const all = await page('');
  let confirmed = all.filter((x) => x.status.confirmed);
  while (confirmed.length >= 25) {
    const next = await page(`/chain/${confirmed[confirmed.length - 1].txid}`);
    if (!next.length) break;
    all.push(...next);
    confirmed = next;
  }
  return all;
}

// Parallel requests: 4 to your own servers, 2 to mempool.space (fewer, spread out).
const lanes = () => (isPublicRoute(routeFor(state.network, state.source)) ? 2 : 4);

// mempool.space limits address lookups, so the local server spaces them out (see direct.py).
// Through Tor, or with another public mempool, it does not.
const PACED_AFTER = 18;
function isPaced() {
  if (!isPublicRoute(routeFor(state.network, state.source)) || torOn()) return false;
  try { return new URL(config.explorers[isTest(state.network) ? state.network : 'public']).hostname === 'mempool.space'; } catch { return false; }
}

// onDone(n) is called after each item, unless another one has already failed.
async function pool(items, n, fn, onDone) {
  const signal = abort?.signal;
  const res = new Array(items.length); let k = 0, done = 0, failed = false;
  await Promise.all(Array.from({ length: n }, async () => {
    while (k < items.length && !failed) {
      if (signal?.aborted) throw new Error(t('cancelled'));
      const i = k++;
      try { res[i] = await fn(items[i], i); } catch (e) { failed = true; throw e; }
      done++;
      if (onDone && !failed && !signal?.aborted) onDone(done);
    }
  }));
  return res;
}

// Every wallet adds its addresses to one shared set, so a transfer between two of your
// wallets counts only its fee, and the same transaction is never counted twice.
async function scan(wallets, gap) {
  const lookups = wallets.reduce((n, w) => n + (w.addresses ? w.addresses.length : w.deriver.chains.length * gap), 0);
  $('paceNote').hidden = !(isPaced() && lookups > PACED_AFTER);
  try { return await scanWallets(wallets, gap); } finally { $('paceNote').hidden = true; }
}

async function scanWallets(wallets, gap) {
  const mine = new Map(); const txs = new Map(); let used = 0;
  const many = wallets.length > 1;
  const take = (res) => res.forEach((list) => {
    if (list.length) used++;
    list.forEach((x) => txs.set(x.txid, x));
  });
  for (const w of wallets) {
    const who = many ? `${w.label} · ` : '';
    if (w.addresses) {
      w.addresses.forEach((a) => mine.set(a, w.label));
      const show = (n) => status(`${who}${t('scanningAddrs', { n, total: w.addresses.length })}`, true);
      show(0);
      take(await pool(w.addresses, lanes(), txsOf, show));
      continue;
    }
    const der = w.deriver;
    for (const c of der.chains) {
      let lastUsed = -1, i = 0;
      while (i <= lastUsed + gap) {
        const batch = Array.from({ length: gap }, (_, j) => i + j);
        const addrs = batch.map((idx) => der.address(c.pos, idx));
        addrs.forEach((a) => { if (!mine.has(a)) mine.set(a, w.label); });
        const from = i;
        const show = (n) => status(`${who}${t('scanning', { chain: t(c.name), from, to: from + gap - 1, n, total: gap })}`, true);
        show(0);
        const res = await pool(addrs, lanes(), txsOf, show);
        res.forEach((list, j) => { if (list.length) lastUsed = batch[j]; });
        take(res);
        i += gap;
      }
    }
  }
  return { mine, txs: [...txs.values()], used };
}

// ---------- Prices ----------
async function priceHistory(cur) {
  const r = await getJSON(priceRoute(state.source), `/v1/historical-price?currency=${cur}`);
  return (r.prices || []).filter((p) => p[cur] > 0).map((p) => ({ t: p.time, p: p[cur] })).sort((a, b) => a.t - b.t);
}
async function priceAt(cur, ts) {
  const r = await getJSON(priceRoute(state.source), `/v1/historical-price?currency=${cur}&timestamp=${ts}`);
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

// ---------- Demo ----------
function demoMoves() {
  let seed = 21;
  const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const now = Math.floor(Date.now() / 1000);
  const moves = [];
  for (let ts = now - Math.round(4.6 * 365 * DAY); ts < now - 20 * DAY; ts += Math.round((25 + rnd() * 50) * DAY)) {
    const big = rnd() < 0.15;
    moves.push({ txid: `demo${ts}`.padEnd(64, '0'), t: ts, height: null, pending: false, net: Math.round((big ? 0.04 + rnd() * 0.08 : 0.003 + rnd() * 0.02) * SAT) });
  }
  const k = Math.floor(moves.length * 0.7);
  moves.splice(k, 0, { txid: `demoout${moves[k].t}`.padEnd(64, '0'), t: moves[k].t - 5 * DAY, height: null, pending: false, net: -Math.round(0.05 * SAT) });
  return moves;
}

// ---------- Formatting ----------
const mask = '•••••';
const money = (v) => (prefs.hidden ? mask : new Intl.NumberFormat(locale(), { style: 'currency', currency: state.currency, maximumFractionDigits: 0 }).format(v));
const marketMoney = (v) => new Intl.NumberFormat(locale(), { style: 'currency', currency: state.currency, maximumFractionDigits: 0 }).format(v);
const amount = (btcs, sign = '') => {
  if (prefs.hidden) return mask;
  if (prefs.unit === 'sats') return `${sign}${Math.round(btcs * SAT).toLocaleString(locale())} sats`;
  return `${sign}${btcs.toLocaleString(locale(), { minimumFractionDigits: 8, maximumFractionDigits: 8 })} ₿`;
};
const pct = (x) => (x == null ? '—' : `${x >= 0 ? '+' : ''}${x.toLocaleString(locale(), { maximumFractionDigits: 1 })} %`);
const date = (ts) => new Date(ts * 1000).toLocaleDateString(locale(), { day: '2-digit', month: 'short', year: 'numeric' });
const dateTime = (ts) => new Date(ts * 1000).toLocaleString(locale(), { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
const cssVar = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// ---------- UI ----------
let state = null, chart = null, pinned = null;

// Interaction mode that gives priority to the dots: the nearest entry/exit within reach of the
// pointer (its radius + 10 px); otherwise the price on the line at the pointer's date.
Chart.Interaction.modes.dots = (ch, e) => {
  let best = null, bestD = Infinity;
  for (const di of [2, 3]) {
    const meta = ch.getDatasetMeta(di);
    meta.data.forEach((el, index) => {
      const d = Math.hypot(el.x - e.x, el.y - e.y);
      const reach = (el.options?.radius ?? 6) + 10;
      if (d <= reach && d < bestD) { best = { element: el, datasetIndex: di, index }; bestD = d; }
    });
  }
  if (best) return [best];
  const line = ch.getDatasetMeta(0).data;
  if (!line.length) return [];
  let i = 0, j = line.length - 1;
  while (j - i > 1) { const m = (i + j) >> 1; if (line[m].x <= e.x) i = m; else j = m; }
  const index = Math.abs(line[i].x - e.x) <= Math.abs(line[j].x - e.x) ? i : j;
  return [{ element: line[index], datasetIndex: 0, index }];
};

// Edited prices are saved per currency ("EUR:txid"). Older versions saved bare txids,
// back when the currency was almost always EUR: those count as EUR.
function editsFor(cur) {
  const out = {};
  for (const [k, v] of Object.entries(store.get(PRICES_KEY, {}))) {
    const i = k.indexOf(':');
    if (i < 0 ? cur === 'EUR' : k.slice(0, i) === cur) out[i < 0 ? k : k.slice(i + 1)] = v;
  }
  return out;
}

function status(text, busy = false, error = false) {
  $('status').textContent = text;
  $('status').className = error ? 'error' : '';
  $('progress').hidden = !busy;
}

function render() {
  if (!state?.moves) return; // nothing yet, or a scan is still running
  const { moves, now } = state;
  const edits = editsFor(state.currency);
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
  if (pinned) showPin(pinned.m, pinned.x, pinned.y);
  document.querySelectorAll('[data-range]').forEach((b) => setOn(b, b.dataset.range === prefs.range));
  setOn($('btnLog'), prefs.log);
  $('btnUnit').textContent = prefs.unit === 'sats' ? 'sats' : '₿';
  setOn($('btnHide'), prefs.hidden);
  $('btnHide').title = prefs.hidden ? t('show') : t('hide');
}

const PAGE = 50;

function renderTable(edits) {
  const { moves, now, currency } = state;
  state.shown ??= PAGE;
  const left = moves.length - state.shown;
  $('btnMore').hidden = left <= 0;
  $('btnMore').textContent = t('showMore', { n: Math.min(PAGE, left), left });
  const many = state.wallets.length > 1;
  $('table').innerHTML = `<thead><tr><th>${t('thDate')}</th><th>${t('thType')}</th>${many ? `<th>${t('thWallet')}</th>` : ''}<th>${t('thAmount')}</th><th>${t('thPrice')} (${currency})</th><th>${t('thValue')}</th><th>${t('thResult')}</th><th>${t('thTx')}</th></tr></thead><tbody>` +
    [...moves].reverse().slice(0, state.shown).map((m) => {
      const b = Math.abs(m.net) / SAT;
      const entry = m.net > 0;
      const edited = entry && edits[m.txid] != null;
      const p = entry && m.used > 0 ? (now / m.used - 1) * 100 : null;
      const tx = state.demo ? '<span class="muted">demo</span>' : txLink(m.txid, 'txlink', `${esc(t('openOn', { where: whereLabel() }))} <code>${m.txid.slice(0, 8)}…</code>`);
      return `<tr>
        <td>${dateTime(m.t)}${m.pending ? ` · <em>${t('pending')}</em>` : ''}</td>
        <td><span class="tag ${entry ? 'in' : 'out'}">${entry ? t('in') : t('out')}</span></td>
        ${many ? `<td class="who">${esc((m.who || []).join(' → '))}</td>` : ''}
        <td>${amount(b, entry ? '' : '−')}</td>
        <td>${entry ? `<input data-tx="${m.txid}" class="${edited ? 'edited' : ''}" type="number" min="0" step="1" value="${Math.round(m.used)}" title="${esc(t('marketPrice', { p: marketMoney(m.price) }))}">` : marketMoney(m.price)}</td>
        <td>${money(b * now)}</td>
        <td class="${p == null ? '' : p >= 0 ? 'pos' : 'neg'}">${entry ? pct(p) : ''}</td>
        <td>${tx}</td></tr>`;
    }).join('') + '</tbody>';
  $('table').querySelectorAll('input[data-tx]').forEach((inp) => inp.addEventListener('change', () => {
    const e = store.get(PRICES_KEY, {});
    const v = inp.value === '' ? NaN : Number(inp.value);
    const key = `${state.currency}:${inp.dataset.tx}`;
    delete e[inp.dataset.tx]; // older versions saved prices without their currency
    if (isNaN(v)) delete e[key]; else e[key] = v;
    store.set(PRICES_KEY, e); render();
  }));
}

// Pinned card: date + time, block, amount, price, return and the link to the transaction.
function showPin(m, x, y) {
  pinned = { m, x, y };
  const entry = m.net > 0;
  const b = Math.abs(m.net) / SAT;
  const price = entry ? m.used : m.price;
  const ret = entry && price > 0 ? (state.now / price - 1) * 100 : null;
  const link = state.demo ? '' : `${txLink(m.txid, 'go', esc(t('openOn', { where: whereLabel() })))}<code>${m.txid}</code>`;
  const pin = $('pin');
  pin.innerHTML = `
    <button class="x" aria-label="${t('close')}">×</button>
    <span class="tag ${entry ? 'in' : 'out'}">${entry ? t('in') : t('out')}</span>
    <dl>
      <dt>${t('pinDate')}</dt><dd>${dateTime(m.t)}</dd>
      ${state.wallets.length > 1 ? `<dt>${t('pinWallet')}</dt><dd>${esc((m.who || []).join(' → '))}</dd>` : ''}
      <dt>${t('pinBlock')}</dt><dd>${m.pending ? t('pinPending') : m.height != null ? m.height.toLocaleString(locale()) : '—'}</dd>
      <dt>${t('pinAmount')}</dt><dd>${amount(b, entry ? '' : '−')}</dd>
      <dt>${t('pinPrice')}</dt><dd>${marketMoney(price)}</dd>
      ${entry ? `<dt>${t('pinToday')}</dt><dd class="${ret >= 0 ? 'pos' : 'neg'}">${pct(ret)}</dd>` : ''}
    </dl>${link}`;
  pin.hidden = false;
  setTooltip(false);
  const box = pin.parentElement.getBoundingClientRect();
  const w = pin.offsetWidth, h = pin.offsetHeight;
  let left = x + 16, top = y - h / 2;
  if (left + w > box.width) left = x - w - 16;
  pin.style.left = `${Math.max(4, left)}px`;
  pin.style.top = `${Math.min(Math.max(4, top), box.height - h - 4)}px`;
  pin.querySelector('.x').addEventListener('click', hidePin);
}
function hidePin() { pinned = null; $('pin').hidden = true; setTooltip(true); }
// The hover tooltip is hidden while a card is pinned, so they never overlap.
function setTooltip(on) {
  if (!chart || chart.options.plugins.tooltip.enabled === on) return;
  chart.options.plugins.tooltip.enabled = on;
  chart.tooltip.setActiveElements([], { x: 0, y: 0 });
  chart.update('none');
}

function renderChart(r) {
  const { moves, series, now } = state;
  const nowTs = Date.now() / 1000;
  const first = Math.min(...moves.map((m) => m.t)) - 45 * DAY;
  const years = { '1': 1, '3': 3, '5': 5 }[prefs.range];
  const t0 = years ? Math.max(first, nowTs - years * 365 * DAY) : first;

  const visible = moves.filter((m) => m.t >= t0);

  // At most ~1500 price points, thinned by time (not by index: old mempool data is
  // weekly and recent data dense). Every move's own price is added to the line, so
  // each dot sits exactly on it.
  const bucket = (nowTs - t0) / 1500;
  const pts = [];
  let last = -1;
  for (const p of series) {
    if (p.t < t0) continue;
    const b = Math.floor((p.t - t0) / bucket);
    if (b !== last) { pts.push(p); last = b; }
  }
  visible.forEach((m) => { if (m.price != null) pts.push({ t: m.t, p: m.price }); });
  pts.sort((a, b) => a.t - b.t);
  const line = pts.map((p) => ({ x: p.t * 1000, y: p.p }));
  line.push({ x: nowTs * 1000, y: now });

  const entries = visible.filter((m) => m.net > 0), exits = visible.filter((m) => m.net < 0);
  const maxS = Math.max(...moves.map((m) => Math.abs(m.net)));
  const radius = (s) => 4 + 16 * Math.sqrt(Math.abs(s) / maxS);
  // The average only exists while you hold something: when the balance drops
  // to zero the line ends there and starts again at the next entry.
  const avg = [];
  let prev = null;
  for (const p of r.steps) {
    const x = Math.max(p.t, t0) * 1000;
    if (p.avg == null) {
      if (prev != null) avg.push({ x, y: prev }, { x, y: null });
    } else {
      avg.push({ x, y: p.avg });
    }
    prev = p.avg;
  }
  if (r.avg) avg.push({ x: nowTs * 1000, y: r.avg });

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
    interaction: { mode: 'dots', intersect: false },
    onClick: (evt, els) => {
      const hit = els.find((e) => e.datasetIndex >= 2);
      if (!hit) return hidePin();
      showPin(chart.data.datasets[hit.datasetIndex].data[hit.index].m, hit.element.x, hit.element.y);
    },
    onHover: (evt, els) => { evt.native.target.style.cursor = els.some((e) => e.datasetIndex >= 2) ? 'pointer' : 'default'; },
    scales: {
      x: { type: 'linear', min: t0 * 1000, max: nowTs * 1000, grid: { color: grid }, ticks: { color: muted, maxTicksLimit: 7, callback: (v) => new Date(v).toLocaleDateString(locale(), { month: 'short', year: '2-digit' }) } },
      y: { type: prefs.log ? 'logarithmic' : 'linear', grid: { color: grid }, ticks: { color: muted, maxTicksLimit: 7, callback: fmtAxis } },
    },
    plugins: {
      legend: { display: false },
      tooltip: {
        filter: (it) => it.datasetIndex !== 1,
        callbacks: {
          title: (its) => {
            const m = its.find((it) => it.raw.m)?.raw.m;
            return m ? dateTime(m.t) : new Date(its[0].parsed.x).toLocaleDateString(locale(), { day: 'numeric', month: 'long', year: 'numeric' });
          },
          label: (it) => {
            const m = it.raw.m;
            if (!m) return `${t('tipPrice')}: ${marketMoney(it.parsed.y)}`;
            const b = Math.abs(m.net) / SAT;
            const w = state.wallets.length > 1 && m.who?.length ? [`${t('pinWallet')}: ${m.who.join(' → ')}`] : [];
            if (m.net < 0) return [...w, `${t('tipExit')}: ${amount(b, '−')}`, `${t('tipPrice')}: ${marketMoney(m.price)}`];
            return [...w, `${t('tipEntry')}: ${amount(b)}`, `${t('tipPrice')}: ${marketMoney(m.used)}`, `${t('tipToday')}: ${pct(m.used > 0 ? (now / m.used - 1) * 100 : null)}`];
          },
          footer: (its) => (its.some((it) => it.raw.m) ? t('tipClick') : ''),
        },
      },
    },
  };
  if (chart) chart.destroy();
  chart = new Chart($('chart'), { type: 'line', data, options });
}

function exportCsv() {
  if (!state?.moves) return; // nothing yet, or a scan is still running
  const { moves, now, currency } = state;
  const rows = [['date', 'block', 'type', 'btc', `price_${currency}`, `cost_${currency}`, `value_now_${currency}`, 'return_pct', 'wallet', 'txid']];
  for (const m of moves) {
    const b = m.net / SAT, price = m.net > 0 ? m.used : m.price;
    rows.push([new Date(m.t * 1000).toISOString(), m.height ?? '', m.net > 0 ? 'in' : 'out', b.toFixed(8), price.toFixed(2), (Math.abs(b) * price).toFixed(2), (Math.abs(b) * now).toFixed(2), m.net > 0 && price > 0 ? ((now / price - 1) * 100).toFixed(2) : '', `"${(m.who || []).join(' > ').replace(/"/g, '""')}"`, m.txid]);
  }
  const blob = new Blob([rows.map((r) => r.join(',')).join('\n')], { type: 'text/csv' });
  const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: `${t('csvName')}-${new Date().toISOString().slice(0, 10)}.csv` });
  a.click(); URL.revokeObjectURL(a.href);
}

// ---------- Flows ----------
// The price of each move, the series for the chart and the price now. Nothing in `moves` is
// changed: the caller applies it all at once (setPrices), so a cancelled or failed load never
// leaves two currencies mixed.
async function loadPrices(moves, exact, cur) {
  status(t('loadingPrices'), true);
  const [series, nowP] = await Promise.all([priceHistory(cur).catch(() => []), getJSON(priceRoute(state.source), '/v1/prices')]);
  const now = nowP[cur];
  if (!(now > 0)) throw new Error(t('errNoPrices'));
  // Moves of the same block share their time, so each time is asked for only once.
  const hits = new Map();
  if (exact) {
    const count = new Map(); let done = 0;
    for (const m of moves) if (!m.pending) count.set(m.t, (count.get(m.t) || 0) + 1);
    const total = moves.filter((m) => !m.pending).length;
    await pool([...count.keys()], 3, async (ts) => {
      hits.set(ts, await priceAt(cur, ts).catch(() => null));
      if (cancelled()) throw new Error(t('cancelled'));
      status(t('pricing', { n: done += count.get(ts), total }), true);
    });
  }
  const prices = moves.map((m) => {
    if (m.pending) return now;
    // The mempool returns the closest point at or before the block. If it is more than two
    // hours away (sparse old data), interpolate between the neighbours on both sides instead.
    const hit = hits.get(m.t);
    if (hit && (Math.abs(hit.t - m.t) <= 2 * 3600 || series.length < 2)) return hit.p;
    return interpolate(series, m.t) ?? hit?.p ?? null;
  });
  if (cancelled()) throw new Error(t('cancelled'));
  if (prices.some((p) => p == null)) throw new Error(t('errNoPrices'));
  if (series.length < 20) { moves.forEach((m, i) => series.push({ t: m.t, p: prices[i] })); series.sort((a, b) => a.t - b.t); }
  return { prices, series, now };
}

function setPrices(moves, currency, { prices, series, now }) {
  moves.forEach((m, i) => { m.price = prices[i]; });
  Object.assign(state, { moves, currency, series, now });
}

// While a scan runs: Analyze, Demo and the currency are disabled and Cancel is shown.
function busy(on) {
  if (!on) abort?.abort(); // whatever is still waiting dies with its search
  frozen = on ? freeze() : null;
  $('sourceBox').inert = on;
  $('network').disabled = on;
  $('currency').disabled = on;
  document.querySelectorAll('[data-cur]').forEach((b) => { b.disabled = on; });
  $('btnAnalyze').disabled = $('btnDemo').disabled = on;
  $('btnCancel').hidden = !on;
  if (on) abort = new AbortController();
}

function fail(e) {
  if (cancelled()) return status(t('cancelled'));
  console.error(e);
  status(e.message || String(e), false, true);
}

// The summary of the folded options says what is set, so they rarely need opening.
function syncAdvanced() {
  const net = $('network').selectedOptions[0]?.textContent || '';
  $('advSummary').textContent = `· ${net} · ${prefs.currency} · gap ${prefs.gap}`;
}

// A new currency only needs new prices: the addresses are not looked up again.
async function reprice() {
  if (!state?.moves) return;
  busy(true);
  try {
    const cur = prefs.currency;
    setPrices(state.moves, cur, await loadPrices(state.moves, !state.demo, cur));
    render();
    status(t('repriced', { cur: state.currency }));
  } catch (e) {
    showCurrency(state.currency); // nothing changed: the figures stay in the previous one
    fail(e);
  } finally {
    busy(false);
  }
}

function showCurrency(cur) {
  prefs.currency = cur; savePrefs();
  $('currency').value = cur;
  document.querySelectorAll('[data-cur]').forEach((b) => setOn(b, b.dataset.cur === cur));
  syncAdvanced();
}

function setCurrency(cur) {
  showCurrency(cur);
  if (state?.moves) reprice();
}

async function run(demo) {
  const prev = state;
  busy(true);
  $('verify').hidden = true;
  hidePin();
  try {
    if (!location.protocol.startsWith('http')) throw new Error(t('errFile'));
    state = { currency: prefs.currency, demo, network: prefs.network, source: prefs.source, wallets: [] };
    let moves, used = 0;
    if (demo) {
      moves = demoMoves();
      $('verify').innerHTML = t('demoNotice');
      $('verify').hidden = false;
    } else {
      const wallets = parseWallets($('desc').value, $('type').value);
      const testnet = wallets[0].testnet;
      const notes = [...new Set(wallets.flatMap((w) => w.deriver?.notices || []))].map((n) => t(n));
      // The key or address prefix (xpub vs tpub/vpub, bc1 vs tb1…) tells which kind of network it lives on.
      if (testnet !== isTest(prefs.network)) {
        // The switch may send the addresses somewhere you did not choose: ask before.
        const kind = t(testnet ? 'kindTest' : 'kindMain');
        const seen = testnet ? (prefs.source === 'public' ? [] : [t('switchTest', { how: t(torOn() ? 'switchTor' : 'switchDirect') })]) : warnings('main');
        if (seen.length && !confirm([t('switchNet', { kind }), ...seen, t('switchGo')].join('\n\n'))) {
          abort.abort();
          throw new Error(t('cancelled'));
        }
        setNetwork(testnet ? (config.testnets[0] || 'testnet4') : 'main');
        state.network = prefs.network;
        notes.push(t('netSwitched', { kind: t(testnet ? 'kindTest' : 'kindMain'), net: $('network').selectedOptions[0].textContent }));
      }
      const many = wallets.length > 1;
      const lines = wallets.map((w) => {
        const name = many ? `${esc(w.label)}: ` : '';
        return w.deriver ? name + t('firstAddr', { addr: esc(w.deriver.address(0, 0)) }) : name + esc(t(w.addresses.length === 1 ? 'nAddrs1' : 'nAddrs', { n: w.addresses.length }));
      });
      const anyKey = wallets.some((w) => w.deriver);
      $('verify').innerHTML = lines.join('<br>') + (anyKey ? `<br>${t('firstAddrHint')}` : '') + notes.map((n) => `<br>${esc(n)}`).join('');
      $('verify').hidden = false;
      const res = await scan(wallets, prefs.gap);
      moves = toMoves(res.txs, res.mine);
      used = res.used;
      state.wallets = wallets.map((w) => w.label);
      if (!moves.length) throw new Error(t('errNoMoves'));
    }
    setPrices(moves, state.currency, await loadPrices(moves, !demo, state.currency));
    $('results').hidden = false;
    render();
    status(demo ? t('demoNotice') : (state.wallets.length > 1 ? `${t('nWallets', { n: state.wallets.length })} · ` : '') + t('done', { addrs: used, moves: moves.length }));
    $('results').scrollIntoView({ behavior: reducedMotion() ? 'auto' : 'smooth', block: 'start' });
  } catch (e) {
    if (prev?.moves) state = prev; // keep the previous results usable
    fail(e);
  } finally {
    busy(false);
  }
}

// ---------- Wiring ----------
// The address type is only asked for xpub/tpub lines; the other prefixes already say it.
function syncBareType() {
  $('typeBox').hidden = !needsType($('desc').value);
}

function setNetwork(net) {
  if (isTest(net) && !config.testnets.includes(net)) net = 'main';
  prefs.network = net; savePrefs();
  $('network').value = net;
  const test = isTest(net);
  document.body.classList.toggle('testnet', test);
  $('testBanner').hidden = !test;
  $('netBadge').hidden = !test;
  $('netBadge').textContent = net;
  syncSourceUi();
  syncAdvanced();
  if (test) checkTor();
}

function setSource(src) {
  if (frozen) return;
  if (!config.sources.includes(src)) src = config.defaultSource;
  prefs.source = src; savePrefs();
  sourceChanged();
}

// The results on screen follow the chosen source too: new prices (another currency) and links
// never go to the one used before.
function sourceChanged() {
  if (state && !frozen) state.source = prefs.source;
  syncSourceUi();
  render();
}

function syncSourceUi() {
  const both = config.sources.length > 1;
  document.querySelectorAll('[data-source]').forEach((b) => {
    b.hidden = !config.sources.includes(b.dataset.source);
    setOn(b, b.dataset.source === prefs.source);
  });
  $('sourceBox').querySelector('.seg').hidden = !both;
  $('sourceBox').querySelector('label').hidden = !both;
  const el = prefs.source === 'electrum';
  $('electrumBox').hidden = !el || isTest(prefs.network);
  $('nodeBox').hidden = !(both && nodeTyped() && mempoolOf(prefs.source) === 'node' && !isTest(prefs.network));
  ['elHost', 'elPort', 'elProto'].forEach((id) => { $(id).disabled = !!config.electrum?.fixed; });
  document.querySelectorAll('#elPrices option').forEach((o) => { o.hidden = !config.sources.includes(o.value); });
  $('elPrices').value = electrumPrices();
  const pricesName = electrumPrices() === 'node' ? t('pricesFromNode') : 'mempool.space';
  const test = isTest(prefs.network);
  const own = ownServers();
  const at = [own.addresses, own.prices].filter((h) => h != null).map(whereIs);
  // "Nothing leaves your network" is only said when every server in use is on it.
  const stays = at.every((w) => w === 'local') ? 'staysHome' : at.includes('onion') ? 'viaOnion' : null;
  const tail = (key) => (key ? ` ${t(key)}` : '');
  $('sourceHint').textContent = prefs.source === 'public' ? t('srcHintPublic')
    : test ? t(el ? 'srcHintElectrumTest' : 'srcHintNodeTest')
    : el ? t('srcHintElectrum', { prices: pricesName }) + tail(electrumPrices() === 'node' && stays) + tail($('elProto').value === 'ssl' && 'sslNote')
    : !both ? t('srcHintNodeOnly') + tail(stays)
    : t('srcHintNode', { url: nodeTyped() ? nodeUrl() : config.nodeUrl || '' }) + tail(stays) + tail(nodeTyped() && stays === 'staysHome' && 'srcHintTailscale');
  const publicNow = prefs.source === 'public' || test || (el && electrumPrices() === 'public');
  const warning = warnings().join('\n\n');
  $('publicWarn').hidden = !warning;
  $('publicWarn').textContent = warning;
  $('torBox').hidden = !(config.tor && publicNow) || !!config.torAlways;
  document.querySelectorAll('[data-conn]').forEach((b) => setOn(b, (b.dataset.conn === 'tor') === torOn()));
  $('torPortBox').hidden = !torOn();
  $('torPort').value = prefs.torPort || '';
  $('torHint').hidden = !(config.tor && publicNow && torOn());
}

// Theme: auto (follows the system) → light → dark. The chart re-reads its colours on render.
const THEME_ICONS = {
  auto: '<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 0 0 18z" fill="currentColor"/>',
  light: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  dark: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
};
function applyTheme() {
  const mode = ['light', 'dark'].includes(prefs.theme) ? prefs.theme : 'auto';
  if (mode === 'auto') delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = mode;
  const label = t({ auto: 'themeAuto', light: 'themeLight', dark: 'themeDark' }[mode]);
  $('btnTheme').innerHTML = `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${THEME_ICONS[mode]}</svg>`;
  $('btnTheme').title = label;
  $('btnTheme').setAttribute('aria-label', label);
  render();
}

function applyLang() {
  setLang(prefs.lang);
  applyTheme();
  document.querySelectorAll('[data-lang]').forEach((b) => setOn(b, b.dataset.lang === prefs.lang));
  syncAdvanced();
  $('btnAnalyze').title = `${t('analyze')} (${t('analyzeHint')})`;
  $('btnAnalyze').setAttribute('aria-keyshortcuts', 'Control+Enter Meta+Enter');
  $('desc').setAttribute('aria-keyshortcuts', 'Control+Enter Meta+Enter');
  syncAuthUi();
  syncSourceUi();
  render();
}

function wire() {
  $('desc').addEventListener('input', syncBareType);
  // Ctrl+Enter (Cmd+Enter on a Mac) analyzes from the descriptor field.
  $('desc').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !$('btnAnalyze').disabled) { e.preventDefault(); run(false); }
  });
  $('btnCancel').addEventListener('click', () => { abort?.abort(); status(t('cancelling'), true); });
  $('btnMore').addEventListener('click', () => { state.shown += PAGE; render(); });
  $('btnAnalyze').addEventListener('click', () => run(false));
  $('btnDemo').addEventListener('click', () => run(true));
  $('network').addEventListener('change', () => setNetwork($('network').value));
  document.querySelectorAll('[data-source]').forEach((b) => b.addEventListener('click', () => setSource(b.dataset.source)));
  // Electrum server fields: remembered in this browser; the server's own setting is the default.
  const def = (config.electrum?.url || '').match(/^(tcp|ssl):\/\/(.+):(\d+)$/) || [];
  const fixed = config.electrum?.fixed;
  $('elProto').value = (!fixed && prefs.elProto) || def[1] || 'tcp';
  $('elHost').value = (!fixed && prefs.elHost) || (def[2] || '').replace(/^\[|\]$/g, '');
  $('elPort').value = (!fixed && prefs.elPort) || def[3] || '';
  ['elHost', 'elPort', 'elProto'].forEach((id) => $(id).addEventListener('change', () => {
    prefs[id] = $(id).value.trim(); savePrefs(); sourceChanged();
  }));
  ['elHost', 'nodeHost'].forEach((id) => $(id).addEventListener('input', syncSourceUi)); // warn while typing
  const nd = (config.nodeUrl || '').match(/^(https?):\/\/([^/]+?)(?::(\d+))?\/?$/) || [];
  $('nodeProto').value = prefs.nodeProto || nd[1] || 'http';
  $('nodeHost').value = prefs.nodeHost || (nd[2] || '').replace(/^\[|\]$/g, '');
  $('nodePort').value = prefs.nodePort || nd[3] || (nd[1] === 'https' ? '443' : nd[1] ? '80' : '');
  ['nodeHost', 'nodePort', 'nodeProto'].forEach((id) => $(id).addEventListener('change', () => {
    prefs[id] = $(id).value.trim(); savePrefs(); sourceChanged();
  }));
  document.querySelectorAll('[data-conn]').forEach((b) => b.addEventListener('click', () => {
    prefs.tor = b.dataset.conn === 'tor'; savePrefs(); syncSourceUi(); checkTor(); render();
  }));
  $('torPort').addEventListener('change', () => {
    const v = Number($('torPort').value);
    prefs.torPort = Number.isInteger(v) && v > 0 && v < 65536 ? v : null; savePrefs(); syncSourceUi(); checkTor();
  });
  $('btnForget').addEventListener('click', async () => {
    if (!confirm(t('forgetConfirm'))) return;
    try { await post('/forget'); } catch {} // and what the local server keeps in memory
    [PREFS_KEY, PRICES_KEY].forEach((k) => { try { localStorage.removeItem(k); } catch {} });
    location.reload();
  });
  $('elPrices').addEventListener('change', () => { prefs.elPrices = $('elPrices').value; savePrefs(); sourceChanged(); });
  $('currency').value = prefs.currency;
  $('currency').addEventListener('change', () => setCurrency($('currency').value));
  document.querySelectorAll('[data-cur]').forEach((b) => b.addEventListener('click', () => setCurrency(b.dataset.cur)));
  document.querySelectorAll('[data-cur]').forEach((b) => setOn(b, b.dataset.cur === prefs.currency));
  $('gap').value = prefs.gap;
  $('gap').addEventListener('change', () => { prefs.gap = Math.max(5, Math.min(200, Number($('gap').value) || 20)); $('gap').value = prefs.gap; savePrefs(); syncAdvanced(); syncSourceUi(); });
  document.querySelectorAll('[data-lang]').forEach((b) => b.addEventListener('click', () => { prefs.lang = b.dataset.lang; savePrefs(); applyLang(); }));
  document.querySelectorAll('[data-range]').forEach((b) => b.addEventListener('click', () => { prefs.range = b.dataset.range; savePrefs(); hidePin(); render(); }));
  $('btnLog').addEventListener('click', () => { prefs.log = !prefs.log; savePrefs(); hidePin(); render(); });
  $('btnUnit').addEventListener('click', () => { prefs.unit = prefs.unit === 'btc' ? 'sats' : 'btc'; savePrefs(); render(); });
  $('btnHide').addEventListener('click', () => { prefs.hidden = !prefs.hidden; savePrefs(); render(); });
  $('btnReset').addEventListener('click', () => { store.set(PRICES_KEY, {}); render(); });
  $('btnCsv').addEventListener('click', exportCsv);
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') hidePin(); });
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', render);
  $('btnTheme').addEventListener('click', () => {
    prefs.theme = { auto: 'light', light: 'dark', dark: 'auto' }[prefs.theme] || 'light';
    savePrefs(); applyTheme();
  });
}

// Links to mempool.space while using Tor: copy the .onion address, or open it normally knowingly.
function askLink(txid) {
  $('linkOnion').value = onionTxUrl(txid);
  $('linkOpen').href = txUrl(txid);
  $('linkCopied').textContent = '';
  $('linkDialog').showModal();
}

async function copyOnion() {
  const box = $('linkOnion');
  let ok = false;
  try { await navigator.clipboard.writeText(box.value); ok = true; } catch { // plain http (Umbrel): no clipboard API
    box.focus(); box.select();
    try { ok = document.execCommand('copy'); } catch {}
  }
  $('linkCopied').textContent = t(ok ? 'linkCopied' : 'linkCopyByHand');
}

function wireLinks() {
  document.addEventListener('click', (e) => {
    const b = e.target.closest?.('[data-txlink]');
    if (b) askLink(b.dataset.txlink);
  });
  $('linkCopy').addEventListener('click', copyOnion);
  $('linkOpen').addEventListener('click', () => $('linkDialog').close());
  $('linkClose').addEventListener('click', () => $('linkDialog').close());
}

// Tells whether a Tor SOCKS proxy is running, before any request needs it.
async function checkTor() {
  if (!torOn()) return;
  $('torHint').textContent = t('torChecking');
  try {
    const headers = { 'X-Orange-Dots': '1' };
    if (prefs.torPort) headers['X-Tor-Port'] = String(prefs.torPort);
    const r = await (await fetch('/tor-status', { headers })).json();
    $('torHint').textContent = r.ok ? t('torOk', { proxy: r.proxy }) : t(config.torAlways ? 'torMissingAlways' : 'torMissing');
  } catch { $('torHint').textContent = t(config.torAlways ? 'torMissingAlways' : 'torMissing'); }
}

// ---------- Password ----------
let authInfo = { enabled: false, canChange: false, fixed: false, minLength: 8 };
const post = (url, body) => fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Orange-Dots': '1' }, body: JSON.stringify(body || {}) });

async function loadAuth() {
  try {
    const r = await fetch('/auth/status', { headers: { 'X-Orange-Dots': '1' } });
    if (r.ok) authInfo = await r.json();
  } catch {}
  syncAuthUi();
}

function syncAuthUi() {
  $('logoutWrap').hidden = !authInfo.enabled;
  $('btnPassword').hidden = !authInfo.canChange && !authInfo.enabled;
  $('pwState').textContent = authInfo.fixed ? t('pwFixed') : t(authInfo.enabled ? 'pwOn' : 'pwOff', { n: authInfo.minLength });
  $('pwFields').hidden = $('pwSave').hidden = !authInfo.canChange;
  $('pwCurrentBox').hidden = !authInfo.enabled;
  $('pwRemove').hidden = !(authInfo.canChange && authInfo.enabled);
}

function pwMsg(text, error) { $('pwMsg').textContent = text; $('pwMsg').className = error ? 'error' : ''; }

async function savePassword(remove) {
  const next = remove ? '' : $('pwNew').value;
  if (!remove && next.length < authInfo.minLength) return pwMsg(t('pwShort', { n: authInfo.minLength }), true);
  if (!remove && next !== $('pwRepeat').value) return pwMsg(t('pwMismatch'), true);
  if (remove && !confirm(t('pwRemoveConfirm'))) return;
  pwMsg(t('pwSaving'));
  try {
    const r = await post('/auth/password', { current: $('pwCurrent').value, new: next });
    const body = await r.json().catch(() => ({}));
    if (!r.ok) {
      return pwMsg(body.error === 'locked' ? t('pwLocked', { s: body.wait }) : body.error === 'wrong' ? t('pwWrong') : body.error === 'write' ? t('pwWrite') : body.error || r.status, true);
    }
    authInfo = Object.assign(authInfo, body);
    ['pwCurrent', 'pwNew', 'pwRepeat'].forEach((id) => { $(id).value = ''; });
    syncAuthUi();
    pwMsg(t(authInfo.enabled ? 'pwSaved' : 'pwRemoved'));
  } catch { pwMsg(t('errNetwork'), true); }
}

function wireAuth() {
  $('btnPassword').addEventListener('click', () => { pwMsg(''); syncAuthUi(); $('pwDialog').showModal(); });
  $('pwClose').addEventListener('click', () => $('pwDialog').close());
  $('pwSave').addEventListener('click', () => savePassword(false));
  $('pwRemove').addEventListener('click', () => savePassword(true));
  $('btnLogout').addEventListener('click', async () => { try { await post('/auth/logout'); } catch {} location.href = '/login.html'; });
}

async function loadConfig() {
  for (let attempt = 0; attempt < 3; attempt++) {
    if (attempt) await sleep(1000);
    try {
      const r = await fetch('config.json');
      if (r.status === 401) { location.href = '/login.html'; return false; }
      if (r.ok) { config = Object.assign(config, await r.json()); return true; }
    } catch {}
  }
  return false;
}

async function init() {
  // Without the configuration the page does not know which sources there are. It stops here,
  // with your choice untouched, instead of falling back to a public one.
  if (!await loadConfig()) {
    setLang(prefs.lang);
    $('btnAnalyze').disabled = $('btnDemo').disabled = $('sourceBox').inert = true;
    return status(t(location.protocol.startsWith('http') ? 'errConfig' : 'errFile'), false, true);
  }
  document.querySelectorAll('#network option').forEach((o) => { o.hidden = o.value !== 'main' && !config.testnets.includes(o.value); });
  wire();
  wireAuth();
  wireLinks();
  loadAuth();
  setSource(prefs.source || config.defaultSource);
  setNetwork(prefs.network);
  applyLang();
  checkTor();
}

init();
