# Entry Points

**Cada entrada de bitcoin sobre la gráfica del precio, con tu coste medio. Directamente desde tu nodo.**

Pegas un descriptor o una xpub, también de multifirma, y Entry Points dibuja el precio de BTC con un punto por cada entrada a tu wallet, más grande cuantos más sats. También muestra la línea de tu precio medio y tu rentabilidad actual. Es solo de lectura: nunca pide claves privadas.

[Read in English](README.md)

![Demo de Entry Points](docs/screenshot.jpg)

## Arranque rápido

```sh
python3 server.py --mempool http://umbrel.local:3006
# Windows: doble clic en start.bat
```

Abre <http://127.0.0.1:8735>, pega el descriptor y pulsa **Analizar**. Comprueba que la «primera dirección de recepción» coincide con la de tu wallet.

- **Sparrow:** Settings → Export → Output Descriptor.
- **Specter:** Settings → Export.

## Enlaces y testnet

- **Enlaces:** haz clic en un punto de la gráfica, o en «Ver ↗» en la tabla, para abrir la transacción en la mempool.
- **Prácticas en testnet:** puedes usar testnet4, signet o testnet3. En Sparrow, *Tools → Restart in → Testnet4*: crea una wallet (también multifirma), pide monedas a un faucet, haz unas cuantas transacciones y pega el descriptor. Con una `tpub`/`vpub` la red cambia sola. Las monedas de prueba se valoran al precio real de BTC para que practiques el flujo completo.

## Privacidad

- El descriptor no se guarda ni se registra, y solo viaja a **tu** mempool.
- El servidor solo reenvía unas pocas consultas de solo lectura: historial de direcciones y precios.
- Nunca uses un mempool público con tu descriptor real.

## Qué calcula

- **Entrada:** transacción que suma sats a la wallet. Su precio es el del bloque en que llegó.
- **Salida:** transacción que resta sats. Reduce el saldo a precio medio.
- Si compraste en un exchange antes de retirar, corrige el precio en la tabla. Para regalos o minería, pon 0.

El resto de la documentación (Docker, variables, Umbrel, limitaciones) está en el [README en inglés](README.md).
