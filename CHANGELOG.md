# Changelog

## 0.1.4

- **Tor retries:** a request that hangs or breaks on one Tor circuit is tried again on a new one, up to three times, instead of cancelling the whole search after 90 seconds. It never falls back to a direct connection. Also for `.onion` Electrum servers.
- **Fewer price requests:** moves of the same block share one request instead of asking for the same price again. Searches through Tor finish sooner.
- **Straight to your node:** requests to your own mempool ignore the system's proxy, which could read every address, and stop if the node redirects to another server.
- **No false "nothing leaves your network":** if the server you type in *My node* or *Fulcrum / Electrs* does not look like one of your network, the page warns that whoever runs it sees your addresses and your IP. On test networks it now says that addresses go to mempool.space.
- **Links with Tor:** *View on mempool.space* opens outside Tor and would show your IP next to the transaction. With Tor in use it now asks first and offers the `.onion` address to copy.
- **Nothing from jsDelivr:** the libraries are in the repository, so running from source no longer downloads them. The executables, Docker and Umbrel already included them.
- **`.onion` in any spelling:** an Electrum server in capitals, or any server with a final dot, was looked up in the normal DNS. The name leaked, not your addresses.
- **Keys of another network ask first:** pasting a testnet key with *My node* selected switched to mempool.space without asking.
- **No silent fallback to mempool.space:** if the page could not read the server's settings it switched from *My node* to mempool.space, and remembered it. Now it stops and says so.
- **A search keeps the settings it started with:** changing from Tor to direct, or editing the node, no longer applies to the addresses still to be looked up.
- **No stragglers:** after cancelling a search (or an error), an address still waiting could go out a second later with the settings of the next one, for example without Tor. It is now dropped.
- **€ / $ follows the chosen source:** after switching to *My node*, changing currency still asked the previous source, with the time of each transaction.
- **Local names must lead home:** if a DNS server sends a name like `node.lan` to the internet, nothing is sent there.
- **Tor for prices:** *Fulcrum / Electrs* with prices from mempool.space now offers Tor and warns that it sees your IP.
- Asking for Tor on a server started without it is refused instead of going direct; the public mempool cannot redirect addresses elsewhere; cancelling drops the lookups still waiting; *Erase everything saved* also clears the server's memory; browsers are asked not to translate the page.
- **PRIVACY.md corrected:** mempool.space does see the next addresses you have not used yet (about 20 receive and 20 change). The page now says so too.

## 0.1.3

- **mempool.space without stalls:** looking up an xpub on mempool.space with the direct connection could hang for minutes or never finish, because the app went over that service's limit and got blocked. Address lookups now keep to it: the first ones go at once, then one every 3.4 seconds. A wallet that needs 50 lookups takes about 2 minutes. Your own node, Fulcrum and Electrs are not affected and stay fast.
- Direct requests to mempool.space reuse their connections, and an IP of theirs that cannot be reached is skipped after a few seconds instead of 21.
- The progress text counts addresses one by one, and a note explains the wait while mempool.space's limit applies.
- Switching language or theme while a search is running no longer causes an error.
- **Balance fixed** when coins arrive and leave in the same block, or when a block's clock is behind the previous one: the exit could be counted before the entry, showing a higher balance than the real one. Transactions now follow the blockchain's order.
- **Currencies no longer mix:** cancelling a switch between € and $ left some prices in the old currency under the new symbol. The change is now applied at once or not at all.
- **Password limit enforced** for guesses sent at the same time, which could slip past the lockout. If you use a password on a shared network, update.
- **A damaged password file keeps the app locked** instead of opening it.
- Answers from the mempool or Electrum server are checked before they are shown.
- Builds use a lockfile with the exact version and hash of every library.

## 0.1.2

- **Fulcrum and Electrs:** look your addresses up on your own Electrum server (TCP or SSL). Prices and transaction links still come from a mempool, with requests that carry no address.
- **Your node from anywhere:** type the IP or name and the port of your mempool and of your Electrum server in the page, for example your Umbrel's Tailscale IP. No command-line flags needed.
- **Every dot on the price line:** the price series was thinned by index, leaving gaps of up to six weeks where old data is weekly; it is now thinned by time and includes each move's own price.
- macOS ships one Intel build, which also runs on Apple Silicon through Rosetta 2.
- **Tor:** with mempool.space, choose *Connection: Direct* or *Tor* (Tor Browser, the Tor service or the local port you type). Through Tor, requests go to mempool.space's `.onion`, each address on its own circuit, and never directly if Tor is not running. `.onion` mempool and Electrum servers always go through Tor.
- **Spread-out requests to mempool.space:** two at a time, with random pauses.
- **Local server hardened:** it only answers pages opened as `localhost` / `127.0.0.1` (blocks DNS rebinding; `ALLOWED_HOSTS` for other names, `*` in the Docker image) and every data request needs the page's own header.
- **€ / $ next to the chart:** switching currency only reloads prices, without looking the addresses up again. Edited prices are now kept per currency.
- **Erase everything saved in this browser**, at the bottom of the page.
- **Shorter form:** network, currency and gap limit are folded under *Advanced options*, whose summary shows what is set.
- **Cancel** a search in progress; the previous results stay usable.
- **Long histories:** the table shows 50 moves at a time (*Show more*) and its header stays visible while scrolling.
- **Ctrl + Enter** (Cmd + Enter) analyzes from the descriptor field.
- **Password to open the app** (optional): set it at the bottom of the page or with `APP_PASSWORD`. Only a salted PBKDF2 hash is kept; without a session only the login page is served; wrong guesses are slowed down and locked out.
- **Faster Electrum scans:** one kept connection per server instead of one per address (about twice as fast over Tailscale). Through Tor each address still gets its own connection and circuit.
- **Umbrel:** addresses from your Electrs or Fulcrum when installed; test networks always through Umbrel's Tor (`TOR=always`, never directly); hardened container (read-only, no capabilities, `no-new-privileges`).
- Accessibility: toggle buttons announce their state (`aria-pressed`); animations and smooth scrolling respect *reduce motion*.
- Price hint and PRIVACY.md now say that, with mempool.space for prices, each transaction's block time is sent.
- Executables and Docker image carry signed build provenance (`gh attestation verify`).

## 0.1.1

- The average-price line breaks while the balance is zero instead of joining entries across the gap.

## 0.1.0

- First release.
