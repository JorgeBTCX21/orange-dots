# Changelog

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
- Accessibility: toggle buttons announce their state (`aria-pressed`); animations and smooth scrolling respect *reduce motion*.
- Price hint and PRIVACY.md now say that, with mempool.space for prices, each transaction's block time is sent.
- Executables and Docker image carry signed build provenance (`gh attestation verify`).

## 0.1.1

- The average-price line breaks while the balance is zero instead of joining entries across the gap.

## 0.1.0

- First release.
