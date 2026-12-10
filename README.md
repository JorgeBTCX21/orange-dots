# Orange Dots

**Every bitcoin entry as an orange dot on the price chart, with your cost basis.**

Paste an output descriptor or an xpub (multisig included) and Orange Dots draws the BTC price with a dot for every coin that reached your wallet, sized by amount, plus your average cost line and your current return. Click any dot to see its date, time, block, amount and price, with a link to the transaction in the mempool. It is read-only: it never asks for private keys.

[Leer en español](README.es.md)

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshot-dark.png"><img alt="Orange Dots demo: entries, average price and return" src="docs/screenshot-light.png"></picture>

## Two ways to run it

| | Desktop | Umbrel |
|---|---|---|
| Data source | **mempool.space** by default, **your own Mempool**, or **your own Fulcrum / Electrs**, chosen in the page | **Your node only** (the Mempool app) |
| Needs a node | No | Yes |
| Privacy | Choose "My node" or "Fulcrum / Electrs" for full privacy | Nothing leaves your node |

## Features

- **Descriptors and multisig:** `wsh(sortedmulti(...))`, `sh(wsh(...))`, `multi`, `wpkh`, `sh(wpkh)`, `pkh` and `tr` (key path). Sparrow-style `/<0;1>/*` multipath, key origins and checksums are accepted. A bare `xpub`/`ypub`/`zpub` works too.
- **Several wallets on one chart:** paste one descriptor, xpub or single address per line, optionally named (`Savings: wsh(...)`). Everything adds up into one portfolio; transfers between your own wallets only count their fee, and each dot shows which wallet it belongs to. Loose addresses (or `bitcoin:` URIs) are grouped together.
- **Your node from anywhere:** type your mempool's IP or name and port in the page (e.g. your Umbrel's Tailscale IP `100.x.y.z`, port `3006`). The same goes for Fulcrum or Electrs, so it works over a VPN without touching the command line.
- **Fulcrum or Electrs:** look your addresses up on your own Electrum server instead of a mempool. Type its host and port (on Umbrel, Fulcrum listens on `50002` and Electrs on `50001`) and pick TCP or SSL. Prices and transaction links still come from a mempool (your node's or mempool.space), and those requests carry no address.
- **Cost basis from the chain:** each incoming transaction is priced at its block time with the mempool's price data. Exits reduce your balance at average cost.
- **A card for every dot:** hover to see the date and amount, and click to pin a card with the timestamp, block, amount, price, return and a link to the transaction on mempool.space or on your node, whichever you connected to.
- **Correct it by hand:** bought on an exchange days before withdrawing? Type your real price. Gifts or mining? Use 0. Edits stay in your browser.
- **Testnet for practice:** testnet4, signet and testnet3. A `tpub`/`vpub` switches the network automatically.
- **Privacy mode:** hide every amount and keep the percentages, ideal for screenshots.
- **Extras:** log scale, 1Y/3Y/5Y/All ranges, BTC/sats toggle, CSV export, English/Spanish, a demo mode.
- **Light and dark mode:** follows your system, or pick one with the button in the top bar.

## Privacy model

Full details, with every network request per mode: [PRIVACY.md](PRIVACY.md).

- The xpub or descriptor never leaves your browser, not even to the local server. It is never stored or logged.
- **mempool.space mode:** that service sees the addresses you look up and your IP address. The page warns you about this. Use it for practice or watch-only wallets you don't mind exposing. Choose **Connection: Tor** to hide your IP: requests go to mempool.space's `.onion`, one Tor circuit per address, with random pauses, and never directly if Tor is not running.
- **Node mode:** addresses and prices only travel to your own Mempool instance.
- The bundled server forwards only an allow-list of read-only endpoints (address history and prices) to the configured sources. It is not an open proxy, it binds to `127.0.0.1` by default, and it only answers pages opened as `localhost` / `127.0.0.1` (no DNS rebinding).
- A strict Content-Security-Policy only lets the page talk to its own server. No analytics, no telemetry, no outside fonts.
- The JS libraries ([@scure/bip32](https://github.com/paulmillr/scure-bip32), [@scure/btc-signer](https://github.com/paulmillr/scure-btc-signer), [Chart.js](https://www.chartjs.org/)) and the fonts are bundled into the executables and the Docker image. Running from source without `node build.mjs`, the libraries come from jsDelivr with pinned versions. Either way they never receive addresses.
- Optional password to open the app (**Password** at the bottom of the page, or `APP_PASSWORD`): only a salted hash is stored, and nothing but the login page is served without a session.
- `python -m unittest discover -s tests` checks all of this; CI runs it on every push.

## Desktop (Windows, macOS, Linux)

### Standalone app (no Python needed)

Download the file for your system from the [Releases](../../releases) page. The builds come from GitHub Actions, with a `SHA256SUMS.txt` to verify them.

| System | File | How to open |
|---|---|---|
| Windows | `orange-dots-windows-x64.exe` | Double-click. SmartScreen may warn because the build is unsigned: *More info → Run anyway*. |
| macOS (Intel and Apple Silicon) | `orange-dots-macos-x64` | `chmod +x` the file, then right-click → *Open* the first time (Gatekeeper, unsigned build). On Apple Silicon it runs through Rosetta 2. |
| Linux | `orange-dots-linux-x64` | `chmod +x orange-dots-linux-x64 && ./orange-dots-linux-x64` |

A small terminal window runs the local server and your browser opens <http://127.0.0.1:8735>. Close that window to quit.

### From source (Python 3.8+, standard library only)

| System | Start |
|---|---|
| Windows | double-click `start.bat` |
| macOS | double-click `start.command` |
| Linux | `./start.sh` |

Or directly:

```sh
python3 server.py                                  # mempool.space, or your node at umbrel.local:3006
python3 server.py --node http://192.168.1.50:3006  # your node at another address
python3 server.py --sources node                   # never use mempool.space
```

You can also click **Try demo** to see it working without a wallet.

### Docker

```sh
docker compose up -d
NODE_URL=http://192.168.1.50:3006 docker compose up -d
```

| Variable | Default | Meaning |
|---|---|---|
| `SOURCES` | `public,node,electrum` | Allowed mainnet sources: `public` (mempool.space), `node` (your Mempool) and `electrum` (your Fulcrum / Electrs). At least one mempool is required for prices. |
| `DEFAULT_SOURCE` | first in `SOURCES` | Source selected on first visit |
| `NODE_URL` | `http://umbrel.local:3006` | Your Mempool instance |
| `NODE_FIXED` | `false` | `true` pins `NODE_URL`: the page cannot point "My node" at another mempool (set on Umbrel) |
| `NODE_EXPLORER_URL` | same as `NODE_URL` | Base URL for tx links on your node (`auto` = same host, port 3006) |
| `PUBLIC_URL` | `https://mempool.space` | Public Mempool instance |
| `ELECTRUM_URL` | `tcp://umbrel.local:50001` | Default Electrum server (`tcp://host:port` or `ssl://host:port`); the page can change it |
| `ELECTRUM_FIXED` | `false` | `true` pins `ELECTRUM_URL`: the page cannot point the server anywhere else |
| `TOR` | `auto` (`false` in Docker) | `auto` offers *Connection: Tor* for mempool.space; `always` sends every mempool.space request through Tor (Umbrel); `false` hides it |
| `TOR_PROXY` | finds `9150` or `9050` | Tor SOCKS proxy, `host:port`; when set, the page cannot change it |
| `ALLOWED_HOSTS` | local names (`*` in the image) | Extra host names the server answers to, comma-separated; `*` = any |
| `APP_PASSWORD` | none | Password to open the app; the page cannot change it. Without it, a password can be set from the page |
| `AUTH_FILE` | your settings folder (`/data/auth.json` in the image) | Where a password set in the page is kept, as a salted hash |
| `TESTNETS` | `true` | Enable testnet4, signet and testnet3 (always via mempool.space) |
| `HOST` / `PORT` | `127.0.0.1` / `8735` | Bind address and port (`0.0.0.0` in Docker) |

## Umbrel

Install it from the community app store [JorgeBTCX21/orange-dots-umbrel-app-store](https://github.com/JorgeBTCX21/orange-dots-umbrel-app-store): in umbrelOS, open *App Store → ⋯ → Community App Stores*, paste that URL and install **Orange Dots**. It needs the Mempool app.

On Umbrel the app runs with `SOURCES=node,electrum`: addresses are looked up on your Electrs or Fulcrum app (`$APP_ELECTRS_NODE_IP:$APP_ELECTRS_NODE_PORT`, which Fulcrum also sets) when one is installed, and prices come from the Mempool app (`$APP_MEMPOOL_IP:$APP_MEMPOOL_PORT`). Both are pinned. The public source is disabled, so addresses never leave your node. Test networks use mempool.space (worthless coins) always through Umbrel's Tor (`TOR=always`); change `TESTNETS` to `"false"` in the store's compose to turn them off. The container runs read-only, without Linux capabilities and with `no-new-privileges`. You can add an app password on top of Umbrel's login (kept as a hash in the app's data folder).

## Practice on testnet

1. In Sparrow, switch to Testnet4 (or Signet) and create a wallet. It can be a multisig.
2. Get test coins from a faucet and send a few transactions, including some spends.
3. Export the descriptor (it contains `tpub`/`vpub` keys) and paste it in Orange Dots.

Test networks use public mempool.space instances: test coins are worthless.

## Build and releases

```sh
npm ci && npm run build        # optional: bundles the JS libraries into app/vendor/ (offline)
git tag v0.1.0 && git push --tags
```

The tag triggers two GitHub Actions workflows:
- **Docker image:** builds a multi-arch image (amd64 + arm64) and publishes it to `ghcr.io/<owner>/orange-dots`.
- **Desktop builds:** builds standalone executables for Windows, macOS (x64, also runs on Apple Silicon) and Linux, and attaches them to a **draft** release, which you review and publish by hand.

Both sign a build provenance for what they produce: `gh attestation verify <file> --repo JorgeBTCX21/orange-dots`.

## How it works

1. The descriptor is parsed and addresses are derived in the browser with BIP32 public derivation (`xpub → /0/i` receive and `/1/i` change), until a gap of N unused addresses (20 by default). For multisig, each key is derived at the same index and the keys are sorted (BIP67, for `sortedmulti`) before building the script. Taproot uses the BIP86 key tweak.
2. The history of each address comes from `/api/address/:addr/txs` on the selected mempool, through the local server. With Fulcrum or Electrs, the local server asks for the script hash history (`blockchain.scripthash.get_history`), downloads the raw transactions and the ones they spend, reads block times from the headers and answers in the same format.
3. The net effect of each transaction on the wallet gives the entries (+) and exits (−).
4. Entries are priced with `/api/v1/historical-price`, interpolating when the data is sparse. Exits remove BTC at the current average cost.

**Always check the "first receive address" shown after analyzing against your wallet.** If it matches, the derivation is right.

## Limitations

- The price of an entry is the price at the block in which it arrived, not necessarily what you paid. Use manual edits for the real figure.
- Transfers to a wallet you did not paste look like exits; paste all your wallets to see only the fees.
- With Fulcrum or Electrs, the first scan of a busy wallet is slower than with a mempool: every transaction and the ones it spends are downloaded one by one. Later scans reuse an in-memory cache.
- Taproot script trees, miniscript and timelocked descriptors are not supported yet.

## Roadmap

See [docs/ROADMAP.md](docs/ROADMAP.md).

## License

[MIT](LICENSE)
