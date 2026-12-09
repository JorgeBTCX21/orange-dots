# Changelog

## 0.1.2

- **Fulcrum and Electrs:** look your addresses up on your own Electrum server (TCP or SSL). Prices and transaction links still come from a mempool, with requests that carry no address.
- **Your node from anywhere:** type the IP or name and the port of your mempool and of your Electrum server in the page, for example your Umbrel's Tailscale IP. No command-line flags needed.
- **Every dot on the price line:** the price series was thinned by index, leaving gaps of up to six weeks where old data is weekly; it is now thinned by time and includes each move's own price.
- macOS ships one Intel build, which also runs on Apple Silicon through Rosetta 2.

## 0.1.1

- The average-price line breaks while the balance is zero instead of joining entries across the gap.

## 0.1.0

- First release.
