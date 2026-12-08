// Bundles the pinned libraries into app/vendor/ so the app needs no CDN.
// Run with: npm install && npm run build   (the Docker image does this automatically)
import { build } from 'esbuild';
import { copyFileSync, mkdirSync } from 'node:fs';

const out = 'app/vendor';
mkdirSync(out, { recursive: true });

for (const [file, pkg] of [['bip32.js', '@scure/bip32'], ['btc-signer.js', '@scure/btc-signer']]) {
  await build({
    stdin: { contents: `export * from '${pkg}';`, resolveDir: '.', loader: 'js' },
    bundle: true, format: 'esm', minify: true, target: 'es2020',
    outfile: `${out}/${file}`, legalComments: 'eof',
  });
}
copyFileSync('node_modules/chart.js/dist/chart.umd.js', `${out}/chart.umd.js`);
console.log(`Vendored libraries written to ${out}/`);
