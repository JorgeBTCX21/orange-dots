# Roadmap

## Umbrel
- [x] JS libraries bundled in the image and a strict Content-Security-Policy.
- [x] GitHub Actions workflow for a multi-arch image (amd64 + arm64) on ghcr.io.
- [x] Community app store package that reaches Mempool through `$APP_MEMPOOL_IP:$APP_MEMPOOL_PORT`.
- [ ] Fonts bundled locally (system fonts are used offline for now).
- [ ] Test the install on a real umbrelOS device.
- [ ] Three 1440×900 gallery images.
- [ ] Submit to `getumbrel/umbrel-apps` once submissions reopen.

## UX / UI
- [ ] Onboarding: "Where do I find my descriptor?" with step-by-step guides for Sparrow, Specter, Nunchuk, Coldcard and BlueWallet, plus a camera QR scan of the descriptor.
- [ ] Saved wallets on the node (Umbrel data volume, optional passphrase), a wallet switcher and an aggregated view.
- [ ] BIP-329 label import (Sparrow): show labels in tooltips and the table, and mark self-transfers so they are not counted as exits and entries.
- [ ] Exchange CSV import (Kraken, Bitpanda, Relai, Pocket…), auto-matched to withdrawals to get the real purchase price.
- [ ] "Value vs. cost" view: portfolio value over time against cumulative invested capital.
- [ ] DCA benchmark: "the same money, invested weekly".
- [ ] Shareable image: a PNG card with the chart and the percentages, amounts hidden.
- [ ] More KPIs: annualized return (CAGR), average holding time, best and worst entry, share of the stack in profit, sats per unit of fiat.
- [ ] Chart: zoom and pan, crosshair, halving markers.
- [ ] Live updates via the Mempool websocket (new incoming tx, unconfirmed badge).
- [ ] Mobile: the table becomes cards. Keyboard navigation and colorblind-safe colors.
- [ ] Umbrel dashboard widget with the current return.

## Accounting
- [ ] Cost-basis methods: average, FIFO (required in some jurisdictions, e.g. Spain), LIFO, HIFO.
- [ ] Realized gains per year and a report export.
- [ ] Cache scans in IndexedDB with incremental rescans, and switch currency without rescanning.
