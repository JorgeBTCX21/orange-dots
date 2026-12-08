# JORGE BTC community app store for umbrelOS

This folder is a ready-made [Umbrel community app store](https://github.com/getumbrel/umbrel-community-app-store) that installs **Orange Dots**.
Umbrel reads `umbrel-app-store.yml` from the **root** of a repository, so publish this folder as its own repository (e.g. `umbrel-app-store`).

On Umbrel, the app runs in node-only mode (`SOURCES=node`): mainnet addresses and prices go only through the Mempool app on the same device.

## Publishing checklist

1. Push the main `orange-dots` repository to GitHub, then push a tag such as `v0.1.0`. The **Docker image** workflow builds the image for amd64 and arm64 and publishes it to `ghcr.io/jorgecrego/orange-dots`.
2. In GitHub, go to *Packages → orange-dots → Package settings* and set the visibility to **Public**.
3. Copy the digest from the workflow summary into `jorgebtc-orange-dots/docker-compose.yml` (in place of `REPLACE_WITH_DIGEST`).
4. Publish this folder as its own repository.
5. In umbrelOS, go to *App Store → ⋯ → Community App Stores* and paste the repository URL.

## Note

The official Umbrel App Store is not accepting submissions at the moment (see the [umbrel-apps README](https://github.com/getumbrel/umbrel-apps)). A community store is the supported way to distribute the app until then.
