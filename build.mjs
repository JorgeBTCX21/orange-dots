// Bundles the pinned libraries and fonts into app/vendor/ so the app loads nothing from the internet.
// The result is kept in the repository, so running from source needs no build and no CDN; CI
// rebuilds it from the lockfile and fails if a single byte differs. After changing a library:
// npm ci && npm run build
import { build } from 'esbuild';
import { copyFileSync, mkdirSync, writeFileSync } from 'node:fs';

const out = 'app/vendor';
mkdirSync(`${out}/fonts`, { recursive: true });

for (const [file, pkg] of [['bip32.js', '@scure/bip32'], ['btc-signer.js', '@scure/btc-signer']]) {
  await build({
    stdin: { contents: `export * from '${pkg}';`, resolveDir: '.', loader: 'js' },
    bundle: true, format: 'esm', minify: true, target: 'es2020',
    outfile: `${out}/${file}`, legalComments: 'eof',
  });
}
copyFileSync('node_modules/chart.js/dist/chart.umd.js', `${out}/chart.umd.js`);

// Fonts (SIL Open Font License) from @fontsource, latin subset only.
const fonts = [
  ['Montserrat', 'montserrat', [600, 700, 800]],
  ['Source Sans 3', 'source-sans-3', [400, 600]],
];
let css = '';
for (const [family, id, weights] of fonts) {
  for (const w of weights) {
    const file = `${id}-latin-${w}-normal.woff2`;
    copyFileSync(`node_modules/@fontsource/${id}/files/${file}`, `${out}/fonts/${file}`);
    css += `@font-face{font-family:'${family}';font-style:normal;font-weight:${w};font-display:swap;src:url(fonts/${file}) format('woff2');}\n`;
  }
}
writeFileSync(`${out}/fonts.css`, css);
console.log(`Vendored libraries and fonts written to ${out}/`);
