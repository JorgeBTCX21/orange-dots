// Orange Dots: the single place where external libraries are loaded.
// The Docker image bundles pinned copies in ./vendor/ (see build.mjs), so the app runs fully
// offline on a node. When running from source without a build, it falls back to jsDelivr
// with the same pinned versions.
const CDN = {
  bip32: 'https://cdn.jsdelivr.net/npm/@scure/bip32@1.4.0/+esm',
  btc: 'https://cdn.jsdelivr.net/npm/@scure/btc-signer@1.4.0/+esm',
  chart: 'https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js',
};

async function importFirst(local, remote) {
  try { return await import(local); } catch { return import(remote); }
}

function loadScript(src) {
  return new Promise((ok, fail) => {
    const s = Object.assign(document.createElement('script'), { src, onload: ok, onerror: fail });
    document.head.appendChild(s);
  });
}

const [bip32, btcMod] = await Promise.all([
  importFirst('./vendor/bip32.js', CDN.bip32),
  importFirst('./vendor/btc-signer.js', CDN.btc),
  loadScript('./vendor/chart.umd.js').catch(() => loadScript(CDN.chart)),
]);

export const HDKey = bip32.HDKey;
export const btc = btcMod;
export const Chart = window.Chart;
