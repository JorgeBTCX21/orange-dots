// Orange Dots: the single place where libraries are loaded. They are in ./vendor (pinned and
// bundled by build.mjs), never on a CDN: the page loads nothing from the internet.
import { HDKey } from './vendor/bip32.js';
import * as btc from './vendor/btc-signer.js';

await new Promise((ok, fail) => {
  const s = Object.assign(document.createElement('script'), { src: 'vendor/chart.umd.js', onload: ok, onerror: fail });
  document.head.appendChild(s);
});
const { Chart } = window;

export { HDKey, btc, Chart };
