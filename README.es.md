# Orange Dots

**Cada entrada de bitcoin como un punto naranja sobre la gráfica del precio, con tu precio medio.**

Pegas un descriptor o una xpub, también de multifirma, y Orange Dots dibuja el precio de BTC con un punto por cada entrada a tu wallet, más grande cuantos más sats. También muestra la línea de tu precio medio y tu rentabilidad actual. Al hacer clic en un punto ves la fecha, la hora, el bloque, la cantidad y el precio, con un enlace a la transacción en la mempool. Es solo de lectura: nunca pide claves privadas.

[Read in English](README.md)

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshot-dark.png"><img alt="Demo de Orange Dots: entradas, precio medio y rentabilidad" src="docs/screenshot-light.png"></picture>

## Dos formas de usarlo

- **Escritorio:** se conecta a **mempool.space**, sin necesidad de nodo, a **la mempool de tu nodo** o a **tu Fulcrum o Electrs** (con host y puerto; en Umbrel, Fulcrum usa el 50002 y Electrs el 50001), según lo que elijas en la página. Con Fulcrum o Electrs, los precios y los enlaces siguen saliendo de una mempool, pero esas consultas no llevan ninguna dirección. La IP y el puerto de tu mempool y de tu Fulcrum se escriben en la página, así que funciona fuera de casa por VPN (por ejemplo, con la IP 100.x de Tailscale de tu Umbrel). Con mempool.space, ese servicio ve las direcciones que consultas y tu IP, y la página te avisa de ello. Con **Conexión: Tor** no ve tu IP: las consultas van a la dirección .onion de mempool.space, cada dirección por un circuito distinto y con pausas aleatorias, y si Tor no está abierto no sale nada.
- **Umbrel:** solo a través de **tu nodo**, con la app Mempool. Nada sale de tu red.

## Arranque rápido (escritorio: Windows, macOS y Linux)

- **Sin instalar nada:** descarga el ejecutable de tu sistema desde *Releases* (Windows `.exe`, macOS, Linux).
- **Con Python 3:**
  - Windows: doble clic en `start.bat`.
  - macOS: doble clic en `start.command`.
  - Linux: `./start.sh`.

Abre <http://127.0.0.1:8735>, elige «mempool.space» o «Mi nodo», pega el descriptor y pulsa **Analizar**. Comprueba que la «primera dirección de recepción» coincide con la de tu wallet.

- **Sparrow:** Settings → Export → Output Descriptor.
- **Specter:** Settings → Export.

Si tu nodo no está en `umbrel.local:3006`, escribe su IP y su puerto en la página (también la IP de Tailscale) o arranca con `python3 server.py --node http://IP-DE-TU-NODO:3006`.

## Contraseña

Al pie de la página, **Contraseña** permite pedir una contraseña al abrir la app. Solo se guarda un hash con sal (nunca la contraseña), y sin sesión el servidor solo enseña la página de entrada. En Docker y Umbrel también se puede fijar con `APP_PASSWORD`.

## Practicar en testnet

En Sparrow, crea una wallet en Testnet4 o Signet (también multifirma), pide monedas a un faucet, haz algunas transacciones y pega el descriptor. Con una `tpub`/`vpub` la red cambia sola.

## Qué calcula

- **Entrada:** transacción que suma sats a la wallet. Su precio es el del bloque en que llegó.
- **Salida:** transacción que resta sats. Reduce el saldo a precio medio.
- Si compraste en un exchange antes de retirar, corrige el precio en la tabla. Para regalos o minería, pon 0.
- **Varias carteras en una gráfica:** pon un descriptor, una xpub o una dirección suelta por línea, con nombre si quieres (`Ahorro: wsh(...)`). Todo se suma en una sola cartera; los envíos entre tus propias carteras solo cuentan la comisión, y cada punto indica de qué cartera es.
- **Modo claro y oscuro:** sigue al sistema, o elige uno con el botón de la barra superior.

El resto de la documentación (Docker, variables, Umbrel, limitaciones) está en el [README en inglés](README.md).
