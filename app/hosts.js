// Is a server on your own network? Told from how its name or IP is written, without asking any
// DNS, so the page never says "nothing leaves your network" about somebody else's server.

// Names that only exist inside a home network, a VPN (Tailscale) or the same machine.
const LOCAL_NAMES = /(^|\.)(localhost|local|lan|home|internal|intranet|localdomain|private|startos|embassy|home\.arpa|fritz\.box|ts\.net)$/;

function localIPv4(a, b) {
  return a === 10 || a === 127 || (a === 192 && b === 168) || (a === 172 && b >= 16 && b <= 31)
    || (a === 169 && b === 254) || (a === 100 && b >= 64 && b <= 127); // 100.64/10: Tailscale
}

// "tcp://umbrel.local:50001" -> "umbrel.local"; "tcp://[fd00::1]:50001" -> "fd00::1"
export function hostOf(url) {
  const rest = String(url || '').replace(/^[a-z]+:\/\//i, '').replace(/\/.*$/, '');
  return rest.startsWith('[') ? rest.slice(1).replace(/\].*$/, '') : rest.replace(/:\d*$/, '');
}

// "local" (your network), "onion" (reached through Tor) or "outside" (anything else).
export function whereIs(host) {
  const h = String(host || '').trim().toLowerCase().replace(/\.+$/, '');
  if (!h) return 'outside';
  if (h.endsWith('.onion')) return 'onion';
  if (h.includes(':')) return h === '::1' || /^(f[cd][0-9a-f]{2}|fe[89ab][0-9a-f]):/.test(h) ? 'local' : 'outside';
  const ip = h.match(/^(\d{1,3})\.(\d{1,3})\.\d{1,3}\.\d{1,3}$/);
  if (ip) return localIPv4(Number(ip[1]), Number(ip[2])) ? 'local' : 'outside';
  if (/^(0x[0-9a-f]*|\d+)(\.|$)/.test(h) && /^[0-9a-fx.]+$/.test(h)) return 'outside'; // 134744072 is 8.8.8.8
  if (!h.includes('.')) return 'local'; // "umbrel", "mempool_web": only a local DNS knows them
  return LOCAL_NAMES.test(h) ? 'local' : 'outside';
}
