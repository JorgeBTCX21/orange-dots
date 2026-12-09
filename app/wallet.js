// Output descriptor parsing and watch-only address derivation.
import { HDKey, btc } from './lib.js';
import { t } from './i18n.js';

const VERSIONS = {
  xpub: [0x0488b21e, false], ypub: [0x049d7cb2, false], zpub: [0x04b24746, false],
  Ypub: [0x0295b43f, false], Zpub: [0x02aa7ed3, false],
  tpub: [0x043587cf, true], upub: [0x044a5262, true], vpub: [0x045f1cf6, true],
  Upub: [0x024289ef, true], Vpub: [0x02575483, true],
};

function openKey(b58) {
  const v = VERSIONS[b58.slice(0, 4)];
  if (!v) throw new Error(t('errKey', { k: b58.slice(0, 8) }));
  const hd = HDKey.fromExtendedKey(b58, { public: v[0], private: v[0] ^ 1 });
  return { hd, testnet: v[1] };
}

function splitArgs(s) {
  const out = []; let depth = 0, start = 0;
  for (let i = 0; i < s.length; i++) {
    const c = s[i];
    if ('([<'.includes(c)) depth++;
    else if (')]>'.includes(c)) depth--;
    else if (c === ',' && depth === 0) { out.push(s.slice(start, i)); start = i + 1; }
  }
  out.push(s.slice(start));
  return out;
}

// Path template after the xpub: numbers, 'C' (chain) and 'I' (index).
function parseKey(str) {
  const s = str.trim().replace(/^\[[^\]]*\]/, '');
  const m = s.match(/^([1-9A-HJ-NP-Za-km-z]+)(.*)$/);
  if (!m) throw new Error(t('errMalformed', { k: str.slice(0, 20) }));
  const k = openKey(m[1]);
  const segs = m[2].split('/').filter(Boolean);
  let template, chains = [0, 1], notice = null;
  if (segs.length === 0) {
    template = ['C', 'I'];
  } else {
    if (segs[segs.length - 1] !== '*') throw new Error(t('errPath'));
    const body = segs.slice(0, -1);
    template = [];
    let hasChain = false;
    body.forEach((seg, i) => {
      const mp = seg.match(/^<(\d+);(\d+)>$/);
      if (mp) { chains = [Number(mp[1]), Number(mp[2])]; template.push('C'); hasChain = true; }
      else if (/^\d+$/.test(seg)) {
        if (i === body.length - 1 && !hasChain && (seg === '0' || seg === '1')) {
          template.push('C'); hasChain = true; notice = 'onlyOneChain';
        } else template.push(Number(seg));
      } else throw new Error(t('errSegment', { s: seg }));
    });
    if (!hasChain) chains = [null];
    template.push('I');
  }
  return { ...k, template, chains, notice };
}

function parseExpr(s) {
  const m = s.match(/^([a-z_]+)\((.*)\)$/s);
  if (!m) throw new Error(t('errParse', { s: s.slice(0, 30) }));
  const [, f, inner] = m;
  switch (f) {
    case 'wpkh': case 'pkh': return { f, key: parseKey(inner) };
    case 'tr': {
      const a = splitArgs(inner);
      if (a.length > 1) throw new Error(t('errTrTree'));
      return { f, key: parseKey(a[0]) };
    }
    case 'sh': case 'wsh': return { f, child: parseExpr(inner) };
    case 'multi': case 'sortedmulti': {
      const a = splitArgs(inner);
      return { f, k: Number(a[0]), keys: a.slice(1).map(parseKey) };
    }
    default: throw new Error(t('errFunc', { f }));
  }
}

const BARE = /^[xyztuvYZUV]pub[1-9A-HJ-NP-Za-km-z]{100,}$/;

// ypub/upub and zpub/vpub say their address type; xpub/tpub need the user's choice.
const typeOfPrefix = (s) => ({ y: 'sh-wpkh', u: 'sh-wpkh', z: 'wpkh', v: 'wpkh' }[s[0]] || null);

export function parseInput(text, bareType) {
  const s = text.replace(/\s+/g, '').replace(/#[a-z0-9]{8}$/, '');
  if (!s) throw new Error(t('errNoInput'));
  if (BARE.test(s)) {
    if (/^[YZUV]pub/.test(s)) throw new Error(t('errYZpub'));
    const key = parseKey(s);
    const type = typeOfPrefix(s) || bareType;
    if (type === 'sh-wpkh') return { f: 'sh', child: { f: 'wpkh', key } };
    return { f: type, key };
  }
  return parseExpr(s);
}

// ---------- Several wallets in one box ----------
// One entry per line: a descriptor, an xpub or a single address, optionally with a name
// ("Savings: wsh(...)"). A descriptor may span several lines while its brackets are open.

function entries(text) {
  const out = []; let buf = '', depth = 0, line = 0, start = 0;
  for (const raw of text.split(/\r?\n/)) {
    line++;
    const s = raw.trim();
    if (!s && !buf) continue;
    if (!buf) start = line;
    buf += s;
    for (const c of s) { if ('(['.includes(c)) depth++; else if (')]'.includes(c)) depth--; }
    if (depth <= 0) { out.push({ text: buf, line: start }); buf = ''; depth = 0; }
  }
  if (buf) out.push({ text: buf, line: start });
  return out;
}

function splitLabel(s) {
  s = s.replace(/^bitcoin:/i, '');
  const m = s.match(/^([^:()[\]]{1,40}):\s*(.+)$/);
  if (!m) return { label: null, body: s };
  return /^bitcoin$/i.test(m[1].trim()) ? { label: null, body: m[2] } : { label: m[1].trim(), body: m[2].replace(/^bitcoin:/i, '') };
}

const BECH32 = /^(bc1|tb1)[a-z0-9]{8,87}$/i;
const BASE58 = /^[13mn2][1-9A-HJ-NP-Za-km-z]{25,34}$/;

function parseAddress(s) {
  let a = s.replace(/\?.*$/, '');
  if (BECH32.test(a)) a = a.toLowerCase();
  else if (!BASE58.test(a)) return null;
  for (const [net, testnet] of [[btc.NETWORK, false], [btc.TEST_NETWORK, true]]) {
    try { btc.Address(net).decode(a); return { address: a, testnet }; } catch {}
  }
  throw new Error(t('errAddress', { a: a.slice(0, 14) }));
}

/** Lines with an xpub/tpub whose address type the user has to pick. */
export function needsType(text) {
  return entries(text).some((e) => { const b = splitLabel(e.text).body.replace(/\s+/g, ''); return /^[xt]pub/.test(b) && BARE.test(b); });
}

/**
 * Parses the whole box into wallets: { label, testnet, deriver } for keys and
 * { label, testnet, addresses } for loose addresses (grouped by name).
 */
export function parseWallets(text, bareType) {
  const list = entries(text);
  if (!list.length) throw new Error(t('errNoInput'));
  const wallets = [], groups = new Map();
  let nKeys = 0;
  for (const e of list) {
    const { label, body } = splitLabel(e.text);
    try {
      const addr = parseAddress(body.replace(/\s+/g, ''));
      if (addr) {
        const name = label || t('looseAddrs');
        let g = groups.get(name);
        if (!g) { g = { label: name, testnet: addr.testnet, addresses: [] }; groups.set(name, g); wallets.push(g); }
        if (g.testnet !== addr.testnet) throw new Error(t('errMixedNets'));
        if (!g.addresses.includes(addr.address)) g.addresses.push(addr.address);
        continue;
      }
      const der = makeDeriver(parseInput(body, bareType));
      wallets.push({ label: label || t('keyN', { n: ++nKeys }), testnet: der.testnet, deriver: der });
    } catch (err) {
      throw new Error(list.length > 1 ? t('errLine', { n: e.line, msg: err.message }) : err.message);
    }
  }
  if (wallets.some((w) => w.testnet !== wallets[0].testnet)) throw new Error(t('errMixedNets'));
  return wallets;
}

const keysOf = (n) => (n.key ? [n.key] : n.keys ? n.keys : keysOf(n.child));
const hex = (u8) => Array.from(u8, (b) => b.toString(16).padStart(2, '0')).join('');

function pubAt(key, chain, i) {
  let n = key.hd;
  for (const seg of key.template) n = n.deriveChild(seg === 'C' ? chain : seg === 'I' ? i : seg);
  return n.publicKey;
}

function scriptOf(n, pos, chain, i, net) {
  switch (n.f) {
    case 'wpkh': return btc.p2wpkh(pubAt(n.key, chain, i), net);
    case 'pkh': return btc.p2pkh(pubAt(n.key, chain, i), net);
    case 'tr': return btc.p2tr(pubAt(n.key, chain, i).slice(1), undefined, net);
    case 'multi': case 'sortedmulti': {
      const pubs = n.keys.map((k) => pubAt(k, k.chains[pos] ?? chain, i));
      if (n.f === 'sortedmulti') pubs.sort((a, b) => (hex(a) < hex(b) ? -1 : 1));
      return btc.p2ms(n.k, pubs);
    }
    case 'wsh': return btc.p2wsh(scriptOf(n.child, pos, chain, i, net), net);
    case 'sh': return btc.p2sh(scriptOf(n.child, pos, chain, i, net), net);
  }
}

export function makeDeriver(desc) {
  const ks = keysOf(desc);
  const net = ks[0].testnet ? btc.TEST_NETWORK : btc.NETWORK;
  const chains = ks[0].chains;
  return {
    testnet: ks[0].testnet,
    chains: chains.map((c, pos) => ({ pos, name: chains.length > 1 ? (pos === 0 ? 'chainReceive' : 'chainChange') : 'chainSingle' })),
    address: (pos, i) => scriptOf(desc, pos, chains[pos], i, net).address,
    notices: [...new Set(ks.map((k) => k.notice).filter(Boolean))],
  };
}
