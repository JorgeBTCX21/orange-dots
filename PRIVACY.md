# Privacy

Orange Dots is watch-only. Your browser turns the extended public key (xpub) or descriptor into addresses. **The xpub or descriptor never leaves your browser.** It is not sent to any server, not even to the local one, and it is never written to disk.

The only things that leave the page are the derived addresses (to look up their transactions) and price requests. Where they go depends on the data source you choose.

## Every network request, per mode

The page only talks to its own local server (`127.0.0.1:8735`, or the app on your Umbrel). The Content-Security-Policy enforces this (`connect-src 'self'`). The local server then forwards a short allow-list of read-only requests:

| Mode | Addresses go to | Prices go to | Who learns your addresses |
|---|---|---|---|
| Desktop, **My node** | Your Mempool instance (typed in the page, or `NODE_URL`) | Your Mempool instance | Nobody but you |
| Desktop, **Fulcrum / Electrs** | Your Electrum server (host and port typed in the page, or `ELECTRUM_URL`) | The mempool chosen next to it: your node's or mempool.space. Never an address, but the block time of each of your transactions (to price it). If that mempool is mempool.space, those timestamps could help it guess which transactions are yours; with your node's mempool nothing leaves your network. | Nobody but you |
| Desktop, **mempool.space** (your choice, with a warning on screen) | `https://mempool.space` | `https://mempool.space` | mempool.space: addresses and your IP. Never the xpub. |
| Umbrel (`SOURCES=node`) | The Mempool app on your Umbrel | The Mempool app on your Umbrel | Nobody but you. The public source is disabled on the server. |
| Testnet4 / Signet / Testnet3 (any mode) | `https://mempool.space/testnet4` (etc.) | Not requested (test coins have no price) | mempool.space: test addresses, worthless coins. Turn off with `TESTNETS=false`. |

Allowed requests (anything else gets `403`):

- `GET /api/address/<address>/txs` and `/txs/chain/<txid>` (transaction history of one address)
- `GET /api/v1/prices` and `/api/v1/historical-price?currency=…&timestamp=…` (mainnet sources only)
- Electrum source: only `blockchain.scripthash.get_history`, `blockchain.transaction.get`, `blockchain.block.header` and `server.version`, to the server you set. The local server only accepts these requests with an `X-Orange-Dots` header, which other websites cannot add without a CORS permission the server never grants, so a page you visit cannot make it connect anywhere. `ELECTRUM_FIXED=true` pins the server.

Only the page itself can use the local server:

- **Local names only.** The server answers only when the browser reached it as `127.0.0.1`, `localhost` or `[::1]` (or a name in `ALLOWED_HOSTS`). This blocks *DNS rebinding*, where a website points its own name at `127.0.0.1` to read your configuration or use the server as a relay. The Docker image sets `ALLOWED_HOSTS=*`, because on Umbrel the page arrives as `umbrel.local`, its IP or its Tailscale name, behind Umbrel's login; the standalone `docker-compose.yml` sets it back to local names.
- **A custom header on every data request.** `/api/…` and `/tor-status` need an `X-Orange-Dots` header, which another website cannot add without a CORS permission the server never grants.

Nothing else is contacted: no analytics, no telemetry, no update checks, no fonts or images from other sites (fonts are bundled). The server does not log requests.

## What mempool.space can see, if you choose it

- **Direct connection:** the addresses you look up and your IP. Requests go two at a time with random pauses of 0.3–2 s, but they still come from one IP, so it can link them and guess they belong to one wallet.
- **Through Tor** (*Connection: Tor* in the page): the requests go to mempool.space's own `.onion` address, each address on its own Tor circuit (a different SOCKS username per address; Tor isolates them by default), with the same random pauses. mempool.space does not see your IP and cannot link the addresses by IP; it can still see the addresses and the timing. Tor must be running: Tor Browser (port 9150), the Tor service (9050) or the port you type. If it is not, nothing is sent: the server never falls back to a direct connection. Your own node and Electrum server are reached directly (they are on your network); a `.onion` mempool or Electrum server always goes through Tor. `TOR=false` hides the option; `TOR_PROXY=host:port` pins the proxy.
- It never receives the xpub, so it cannot derive addresses you have not used yet.
- For real savings, use **My node**. Use mempool.space for practice or for wallets you don't mind exposing.

## What is stored on your device

In the browser's `localStorage`, under the page's address only:

- `orange-dots-prefs`: language, currency, network, source, and display options.
- `orange-dots-prefs` also holds the host and port of your mempool, your Electrum server and your Tor proxy, if you typed them.
- `orange-dots-prices`: prices you edited by hand, keyed by currency and transaction id.

The descriptor field is never saved. Reloading the page empties it. **Erase everything saved in this browser**, at the bottom of the page, removes both keys.

## Libraries

The JavaScript libraries ([@scure/bip32](https://github.com/paulmillr/scure-bip32), [@scure/btc-signer](https://github.com/paulmillr/scure-btc-signer), [Chart.js](https://www.chartjs.org/)) and the fonts are bundled at build time (`node build.mjs`) into the desktop executables and the Docker image.

If you run from source **without** building, the page loads the three libraries from jsDelivr with pinned versions. jsDelivr then sees your IP, but it never receives addresses or keys. Only in that case does the policy allow `cdn.jsdelivr.net`, and only for scripts.

## Checking the downloads

The executables and the Docker image carry a signed build provenance (GitHub artifact attestations, Sigstore): proof that they were built by this repository's workflow from a given commit.

```sh
gh attestation verify orange-dots-windows-x64.exe --repo JorgeBTCX21/orange-dots
gh attestation verify oci://ghcr.io/jorgebtcx21/orange-dots:<version> --repo JorgeBTCX21/orange-dots
```

## Checking it yourself

- `python -m unittest discover -s tests` runs the privacy tests: node-only mode refuses the public source, unknown endpoints are refused, the CSP is in place, the page contains no outside URLs except the pinned library fallback, foreign host names and requests without the header are refused, and Tor requests use the `.onion` address, one circuit per address, with no direct fallback. CI runs them on every push.
- Open your browser's developer tools, *Network* tab: every request goes to `127.0.0.1`.
