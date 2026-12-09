# Privacy

Orange Dots is watch-only. Your browser turns the extended public key (xpub) or descriptor into addresses. **The xpub or descriptor never leaves your browser.** It is not sent to any server, not even to the local one, and it is never written to disk.

The only things that leave the page are the derived addresses (to look up their transactions) and price requests. Where they go depends on the data source you choose.

## Every network request, per mode

The page only talks to its own local server (`127.0.0.1:8735`, or the app on your Umbrel). The Content-Security-Policy enforces this (`connect-src 'self'`). The local server then forwards a short allow-list of read-only requests:

| Mode | Addresses go to | Prices go to | Who learns your addresses |
|---|---|---|---|
| Desktop, **My node** | Your Mempool instance (typed in the page, or `NODE_URL`) | Your Mempool instance | Nobody but you |
| Desktop, **Fulcrum / Electrs** | Your Electrum server (host and port typed in the page, or `ELECTRUM_URL`) | The mempool chosen next to it: your node's or mempool.space. Only the currency and a timestamp, never an address. | Nobody but you |
| Desktop, **mempool.space** (your choice, with a warning on screen) | `https://mempool.space` | `https://mempool.space` | mempool.space: addresses and your IP. Never the xpub. |
| Umbrel (`SOURCES=node`) | The Mempool app on your Umbrel | The Mempool app on your Umbrel | Nobody but you. The public source is disabled on the server. |
| Testnet4 / Signet / Testnet3 (any mode) | `https://mempool.space/testnet4` (etc.) | Not requested (test coins have no price) | mempool.space: test addresses, worthless coins. Turn off with `TESTNETS=false`. |

Allowed requests (anything else gets `403`):

- `GET /api/address/<address>/txs` and `/txs/chain/<txid>` (transaction history of one address)
- `GET /api/v1/prices` and `/api/v1/historical-price?currency=…&timestamp=…` (mainnet sources only)
- Electrum source: only `blockchain.scripthash.get_history`, `blockchain.transaction.get`, `blockchain.block.header` and `server.version`, to the server you set. The local server only accepts these requests with an `X-Orange-Dots` header, which other websites cannot add without a CORS permission the server never grants, so a page you visit cannot make it connect anywhere. `ELECTRUM_FIXED=true` pins the server.

Nothing else is contacted: no analytics, no telemetry, no update checks, no fonts or images from other sites (fonts are bundled). The server does not log requests.

## What mempool.space can see, if you choose it

- The addresses you look up, in a burst, from the same IP. It can link them together, so it can guess they belong to one wallet.
- It never receives the xpub, so it cannot derive addresses you have not used yet.
- For real savings, use **My node**. Use mempool.space for practice or for wallets you don't mind exposing.

## What is stored on your device

In the browser's `localStorage`, under the page's address only:

- `orange-dots-prefs`: language, currency, network, source, and display options.
- `orange-dots-prices`: prices you edited by hand, keyed by transaction id.

The descriptor field is never saved. Reloading the page empties it. *Clear* in your browser's site data removes everything.

## Libraries

The JavaScript libraries ([@scure/bip32](https://github.com/paulmillr/scure-bip32), [@scure/btc-signer](https://github.com/paulmillr/scure-btc-signer), [Chart.js](https://www.chartjs.org/)) and the fonts are bundled at build time (`node build.mjs`) into the desktop executables and the Docker image.

If you run from source **without** building, the page loads the three libraries from jsDelivr with pinned versions. jsDelivr then sees your IP, but it never receives addresses or keys. Only in that case does the policy allow `cdn.jsdelivr.net`, and only for scripts.

## Checking it yourself

- `python -m unittest discover -s tests` runs the privacy tests: node-only mode refuses the public source, unknown endpoints are refused, the CSP is in place, and the page contains no outside URLs except the pinned library fallback. CI runs them on every push.
- Open your browser's developer tools, *Network* tab: every request goes to `127.0.0.1`.
