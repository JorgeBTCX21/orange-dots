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
| Umbrel (`SOURCES=node,electrum`) | Your Electrs or Fulcrum app (or the Mempool app if neither is installed) | The Mempool app on your Umbrel | Nobody but you. The public source is disabled on the server. |
| Testnet4 / Signet / Testnet3 (any mode) | `https://mempool.space/testnet4` (etc.) | Same source as mainnet: your node's mempool, or mempool.space if that is what you chose. Test coins have no price, so the chart uses bitcoin's; the request carries the block time of each test transaction, never an address. | mempool.space: test addresses, worthless coins. On Umbrel always through Umbrel's Tor (`TOR=always`): your home IP is never shown, and nothing is sent if Tor is down. Turn off with `TESTNETS=false`. |

Allowed requests (anything else gets `403`):

- `GET /api/address/<address>/txs` and `/txs/chain/<txid>` (transaction history of one address)
- `GET /api/v1/prices` and `/api/v1/historical-price?currency=…&timestamp=…` (mainnet sources only)
- Electrum source: only `blockchain.scripthash.get_history`, `blockchain.transaction.get`, `blockchain.block.header` and `server.version`, to the server you set. The local server only accepts these requests with an `X-Orange-Dots` header, which other websites cannot add without a CORS permission the server never grants, so a page you visit cannot make it connect anywhere. `ELECTRUM_FIXED=true` pins the server.

Only the page itself can use the local server:

- **Local names only.** The server answers only when the browser reached it as `127.0.0.1`, `localhost` or `[::1]` (or a name in `ALLOWED_HOSTS`). This blocks *DNS rebinding*, where a website points its own name at `127.0.0.1` to read your configuration or use the server as a relay. The Docker image sets `ALLOWED_HOSTS=*`, because on Umbrel the page arrives as `umbrel.local`, its IP or its Tailscale name, behind Umbrel's login; the standalone `docker-compose.yml` sets it back to local names.
- **A custom header on every data request.** `/api/…` and `/tor-status` need an `X-Orange-Dots` header, which another website cannot add without a CORS permission the server never grants.

Your own servers are reached straight:

- **No proxy in between.** Requests to your node ignore the proxy configured in the system, which would read every address. Only mempool.space is reached through it.
- **No redirects elsewhere.** If a mempool, yours or the public one, redirects to another host name, the request stops there.
- **Local names must lead home.** For a server that looks local, the real IP is checked before connecting: if a DNS server sends `umbrel.local` or `node.lan` to the internet, nothing is sent.
- **A search keeps the settings it started with.** Changing the source, the node or Tor does not redirect addresses already on their way, and cancelling also drops the lookups waiting for their turn.
- **No configuration, no requests.** If the page cannot read the local server's settings it stops, instead of falling back to a public source.
- **A server that is not on your network is pointed out.** The page says "nothing leaves your network" only when the name or IP you typed is a local one (private or Tailscale IP, `.local`, `.lan`...). Otherwise it warns that whoever runs that server sees your addresses and your IP.
- **Keys of another network ask first.** Pasting a testnet key (or a mainnet one) while another network is selected asks before any address goes to mempool.space or to a server outside your network.
- **SSL certificates of Electrum servers are not checked**, because personal servers use self-signed ones. SSL hides the traffic from onlookers, but not from someone who can impersonate the server on that network. Away from home use Tailscale, which does check who is on the other side. The certificate of an `https://` mempool is always checked.

Nothing else is contacted: no analytics, no telemetry, no update checks, no fonts or images from other sites (fonts are bundled). The server does not log requests.

## What mempool.space can see, if you choose it

- **Direct connection:** the addresses you look up and your IP. Requests go two at a time with random pauses of 0.3–2 s, but they still come from one IP and share a few kept connections, so it can link them and guess they belong to one wallet. After the first 18, address lookups are spaced 3.4 s apart to respect mempool.space's limit.
- **Through Tor** (*Connection: Tor* in the page): the requests go to mempool.space's own `.onion` address, each address on its own Tor circuit (a different SOCKS username per address; Tor isolates them by default), with the same random pauses. mempool.space does not see your IP and cannot link the addresses by IP; it can still see the addresses and the timing. Tor must be running: Tor Browser (port 9150), the Tor service (9050) or the port you type. If it is not, nothing is sent: the server never falls back to a direct connection. A request that hangs or breaks is tried again on a new Tor circuit, up to three times. Your own node and Electrum server are reached directly (they are on your network); a `.onion` mempool or Electrum server always goes through Tor, however its name is written. Links to transactions open in your normal browser, outside Tor: while Tor is in use they ask first and offer the `.onion` address to copy into Tor Browser. `TOR=false` hides the option; `TOR_PROXY=host:port` pins the proxy.
- It never receives the xpub, so it cannot derive your addresses on its own. **But it does see some you have not used yet:** to find your transactions the app looks addresses up until it meets a run of unused ones, so the next 20 or so receive addresses and as many change addresses (the *gap limit*) are sent too, up to twice that when the last used one falls late in a batch. Whoever keeps that list could recognize your next transactions on them.
- For real savings, use **My node**. Use mempool.space for practice or for wallets you don't mind exposing.

## What is stored on your device

In the browser's `localStorage`, under the page's address only:

- `orange-dots-prefs`: language, currency, network, source, and display options.
- `orange-dots-prefs` also holds the host and port of your mempool, your Electrum server and your Tor proxy, if you typed them.
- `orange-dots-prices`: prices you edited by hand, keyed by currency and transaction id.

The descriptor field is never saved. Reloading the page empties it. **Erase everything saved in this browser**, at the bottom of the page, removes both keys.

The local server writes nothing about your wallet to disk. With an Electrum server it keeps the transactions it has downloaded in memory, so the next search is faster; they go away when you close it or with *Erase everything saved*.

The page asks the browser not to translate it (`translate="no"`): a built-in translator would send your balances and addresses to its provider.

## Libraries

The JavaScript libraries ([@scure/bip32](https://github.com/paulmillr/scure-bip32), [@scure/btc-signer](https://github.com/paulmillr/scure-btc-signer), [Chart.js](https://www.chartjs.org/)) and the fonts are in the repository (`app/vendor`), so the page never loads anything from the internet, not even when you run it from source. They are the output of `node build.mjs` with the exact versions and hashes of `package-lock.json`; CI builds them again on every push and fails if a single byte differs.

## Password

Optional, to keep other people who use the same computer or network from opening the app: **Password** at the bottom of the page (or `APP_PASSWORD` when the server starts, which the page cannot change).

- The password itself is never stored: only a PBKDF2-SHA256 hash (600,000 rounds, random salt) in `auth.json`, in your settings folder (`%APPDATA%\OrangeDots` on Windows, `~/Library/Application Support/OrangeDots` on macOS, `~/.config/orange-dots` on Linux) or in `/data` in Docker and on Umbrel.
- With a password set, the server serves only the login page until you log in: the app, its configuration (your node's address) and every data request answer `401`.
- The session is an `HttpOnly`, `SameSite=Strict` cookie with a random token, valid for 12 hours or until the server restarts. Changing or removing the password asks for the current one and logs every other session out.
- Wrong passwords wait one second each; after 5 in a row from one address, that address waits 60 seconds. Guesses sent at the same time count too. On Umbrel and StartOS every visitor reaches the app through the system's proxy, so the wait applies to everyone at once.
- If `auth.json` exists but is damaged, the app stays locked. Delete the file and restart to remove the password.
- Over plain HTTP on your network (e.g. Umbrel on `umbrel.local`) the password travels unencrypted inside your LAN or Tailscale tunnel (Tailscale encrypts it).

## Checking the downloads

The executables and the Docker image carry a signed build provenance (GitHub artifact attestations, Sigstore): proof that they were built by this repository's workflow from a given commit.

```sh
gh attestation verify orange-dots-windows-x64.exe --repo JorgeBTCX21/orange-dots
gh attestation verify oci://ghcr.io/jorgebtcx21/orange-dots:<version> --repo JorgeBTCX21/orange-dots
```

## Checking it yourself

- `python -m unittest discover -s tests` runs the privacy tests: node-only mode refuses the public source, unknown endpoints are refused, the CSP is in place, requests to your node skip the system's proxy and never follow a redirect to another server, the page contains no outside URLs, foreign host names and requests without the header are refused, and Tor requests use the `.onion` address, one circuit per address, with no direct fallback. CI runs them on every push.
- Open your browser's developer tools, *Network* tab: every request goes to `127.0.0.1`.
