# Entry Points

**Every bitcoin entry on the price chart, with your cost basis. Straight from your own node.**

Paste an output descriptor or an xpub (multisig included) and Entry Points draws the BTC price with a dot for every coin that reached your wallet, sized by amount, plus your average cost line and your current return. It is read-only: it never asks for private keys.

[Leer en español](README.es.md)

![Entry Points demo](docs/screenshot.jpg)

## Features

- **Descriptors and multisig:** `wsh(sortedmulti(...))`, `sh(wsh(...))`, `multi`, `wpkh`, `sh(wpkh)`, `pkh` and `tr` (key path). Sparrow-style `/<0;1>/*` multipath, key origins and checksums are accepted. A bare `xpub`/`ypub`/`zpub` works too.
- **Cost basis from the chain:** each incoming transaction is priced at its block time from your Mempool's price data. Exits reduce your balance at average cost.
- **Correct it by hand:** bought on an exchange days before withdrawing? Type your real price. Gifts or mining? Use 0. Edits stay in your browser.
- **A chart in the style of corporate treasury dashboards:** price line, entry dots sized by amount, exit markers, a stepped average-cost line, log scale and 1Y/3Y/5Y/All ranges.
- **Links to every transaction:** click a dot on the chart or "View ↗" in the table to open it in your mempool.
- **Testnet for practice:** testnet4, signet and testnet3 are supported. A `tpub`/`vpub` switches the network automatically. Test coins are valued at the real BTC price, so you can rehearse the whole flow without risking anything.
- **Privacy mode:** hide every amount and keep the percentages, ideal for screenshots.
- **Extras:** BTC/sats toggle, CSV export, English/Spanish, light and dark themes, a demo mode.

## Privacy model

- The descriptor is never stored or logged, and it only travels to **your** Mempool instance.
- The bundled server forwards only an allow-list of read-only endpoints (address history and prices). It is not an open proxy, and it binds to `127.0.0.1` by default.
- **Prices always come from your own Mempool** (`MEMPOOL_URL`), on every network, test networks included. That means one full-history request for the chart line plus one request per transaction for its price at block time. When the node's data around a date is sparse, the price is interpolated between the closest points on either side.
- The JS libraries ([@scure/bip32](https://github.com/paulmillr/scure-bip32), [@scure/btc-signer](https://github.com/paulmillr/scure-btc-signer), [Chart.js](https://www.chartjs.org/)) are bundled into the Docker image. Running from source without a build, they come from jsDelivr with pinned versions. Either way they never receive addresses.
- A strict Content-Security-Policy only lets the page talk to its own server.

> Never point the app at a public mempool (e.g. mempool.space) with your real descriptor: you would hand over your whole address set.

## Run it

Requirements: Python 3.8+ (standard library only) and a reachable [Mempool](https://github.com/mempool/mempool) instance, such as the Umbrel app.

```sh
python3 server.py --mempool http://umbrel.local:3006
# or: ./start.sh http://192.168.1.50:3006   (Windows: start.bat)
```

Then open <http://127.0.0.1:8735>.

You can also click **Try demo** to see it working without a wallet.

### Docker

```sh
MEMPOOL_URL=http://192.168.1.50:3006 docker compose up -d
```

| Variable | Default | Meaning |
|---|---|---|
| `MEMPOOL_URL` | `http://umbrel.local:3006` | Mempool instance used for data |
| `EXPLORER_URL` | same as `MEMPOOL_URL` | Base URL for transaction links |
| `TESTNET4_URL` / `SIGNET_URL` / `TESTNET3_URL` | `https://mempool.space/<net>` | Mempool used for each test network |
| `HOST` | `127.0.0.1` (`0.0.0.0` in Docker) | Bind address |
| `PORT` | `8735` | Port |

### Practice on testnet

1. In Sparrow, go to *Tools → Restart in → Testnet4* (or Signet) and create a wallet. It can be a multisig.
2. Get test coins from a testnet4 or signet faucet and send a few transactions, including some spends.
3. Export the descriptor (it will contain `tpub`/`vpub` keys) and paste it in Entry Points.

Test-network address data comes from public mempool.space instances by default. That is fine for test coins, which are worthless. Mainnet always uses your own node.

### Umbrel

A ready-made community app store lives in [`umbrel-app-store/`](umbrel-app-store/). It reaches the Mempool app with `$APP_MEMPOOL_IP:$APP_MEMPOOL_PORT`. Its README has the publishing checklist.

### Offline build

The Docker image bundles the JS libraries, so it needs no CDN. To do the same from source:

```sh
npm install && npm run build   # writes app/vendor/
```

Without that step, the page loads the same pinned versions from jsDelivr.

### Releases

Push a tag (`git tag v0.1.0 && git push --tags`). GitHub Actions then builds a multi-arch image (amd64 + arm64) and publishes it to `ghcr.io/<owner>/entry-points`.

## How it works

1. The descriptor is parsed and addresses are derived in the browser, for the receive and change chains, until a gap of N unused addresses (20 by default).
2. The history of each address is fetched through the local server from `/api/address/:addr/txs` on your Mempool.
3. The net effect of each transaction on the wallet gives the entries (+) and exits (−).
4. Entries are priced with `/api/v1/historical-price`. Exits remove BTC at the current average cost.

**Always check the "first receive address" shown after analyzing against your wallet.** If it matches, the derivation is right.

## Limitations

- The price of an entry is the price at the block in which it arrived, not necessarily what you paid. Use manual edits for the real figure.
- Transfers between your own wallets look like exits and entries.
- Taproot script trees, miniscript and timelocked descriptors are not supported yet.

## Roadmap

See [docs/ROADMAP.md](docs/ROADMAP.md).

## License

[MIT](LICENSE)
