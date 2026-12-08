const DICT = {
  es: {
    subtitle: 'Tus entradas en bitcoin sobre la gráfica del precio. Todo se consulta en tu propio nodo y nada se guarda.',
    descLabel: 'Descriptor o xpub / ypub / zpub',
    descPlaceholder: 'wsh(sortedmulti(2,[a1b2c3d4/48h/0h/0h/2h]xpub6E…/<0;1>/*,[…]xpub6F…/<0;1>/*,[…]xpub6G…/<0;1>/*))#checksum\no simplemente: zpub6r…',
    descHint: 'Sparrow: Settings → Export → Output Descriptor. Specter: Settings → Export. Sirve multifirma (wsh / sh-wsh con multi o sortedmulti), wpkh, sh(wpkh), pkh y tr.',
    addrType: 'Tipo de dirección',
    typeWpkh: 'Nativa SegWit (bc1q…)', typeShWpkh: 'SegWit anidada (3…)', typePkh: 'Legacy (1…)', typeTr: 'Taproot (bc1p…)',
    currency: 'Moneda', gap: 'Límite de huecos (gap)',
    network: 'Red', netMain: 'Mainnet (tu nodo)', netTestnet4: 'Testnet4 (prácticas)', netSignet: 'Signet (prácticas)', netTestnet3: 'Testnet3 (antigua)',
    testnetNotice: 'Red de pruebas: las monedas no tienen valor. Se valoran con el precio real de BTC de tu nodo para que puedas practicar. Las transacciones de prueba salen de mempool.space; los precios, siempre de tu mempool local.',
    netSwitched: 'La clave es de {kind}; he cambiado la red a {net}.', kindTest: 'testnet', kindMain: 'mainnet',
    viewTx: 'Ver', clickHint: 'Haz clic en un punto para abrir la transacción en la mempool.', tipClick: 'Clic para abrir en la mempool',
    connection: 'Conexión con el nodo',
    apiLabel: 'API del mempool',
    apiHint: '«/api» pasa por el servidor local hacia tu nodo. No pongas un mempool público con tu descriptor real: le darías todas tus direcciones.',
    explorerLabel: 'Explorador para los enlaces',
    analyze: 'Analizar', demo: 'Ver demo',
    firstAddr: 'Primera dirección de recepción: <b>{addr}</b>',
    firstAddrHint: 'Compárala con la de tu wallet. Si no coincide, el descriptor o el tipo de dirección no son los correctos.',
    onlyOneChain: 'El descriptor solo traía una cadena; también se revisan las direcciones de cambio.',
    demoNotice: 'Modo demo: movimientos inventados con precios reales de tu nodo.',
    kpiPnlPct: 'Beneficio actual', kpiPnl: 'Ganancia sin realizar', kpiBalance: 'Saldo', kpiValue: 'Valor hoy',
    kpiCost: 'Coste de lo que tienes', kpiAvg: 'Tu precio medio', kpiPrice: 'Precio BTC ahora', kpiInvested: 'Total aportado',
    kpiMultiple: 'Múltiplo', kpiEntries: 'Entradas',
    chartTitle: 'Precio de BTC y tus entradas',
    legPrice: 'Precio BTC', legBuys: 'Entradas (tamaño = cantidad)', legSells: 'Salidas', legAvg: 'Tu precio medio',
    log: 'Log', rangeAll: 'Todo', range1: '1A', range3: '3A', range5: '5A',
    movesTitle: 'Movimientos',
    movesHint: 'El precio de cada entrada es el del bloque en que llegó a la wallet. Si compraste antes en un exchange, escribe tu precio real; para regalos o minería, pon 0. Se guarda solo en este navegador.',
    resetPrices: 'Quitar precios corregidos', exportCsv: 'Exportar CSV',
    thDate: 'Fecha', thType: 'Tipo', thAmount: 'Cantidad', thPrice: 'Precio', thValue: 'Valor hoy', thResult: 'Resultado', thTx: 'Tx',
    in: 'Entrada', out: 'Salida', pending: 'pendiente',
    scanning: 'Revisando direcciones de {chain}: {from}–{to}…',
    chainReceive: 'recepción', chainChange: 'cambio', chainSingle: 'la wallet',
    loadingPrices: 'Cargando precios…', pricing: 'Precio de cada movimiento: {n}/{total}…',
    done: 'Listo: {addrs} direcciones usadas · {moves} movimientos.',
    errNoInput: 'Pega primero un descriptor o una xpub.',
    errNoMoves: 'No hay movimientos en estas direcciones. Revisa que la primera dirección coincide con tu wallet.',
    errNoPrices: 'Tu mempool no tiene precios históricos. Actívalos en su configuración.',
    errFile: 'Has abierto el archivo directamente. Arranca el servidor (start.bat / start.sh) y abre http://127.0.0.1:8735.',
    errYZpub: 'Una Ypub/Zpub es una pieza de multifirma: hace falta el descriptor completo con todas las claves.',
    errKey: 'Clave no reconocida: {k}…', errMalformed: 'Clave mal formada: {k}…',
    errPath: 'La ruta de la clave debe terminar en /* (sin derivación endurecida).',
    errSegment: 'Segmento de ruta no admitido: {s}',
    errTrTree: 'Taproot con árbol de scripts no está soportado.',
    errFunc: 'Función de descriptor no soportada: {f}()',
    errParse: 'No entiendo esta parte del descriptor: {s}…',
    err429: 'El nodo rechaza demasiadas peticiones (429). Prueba en un minuto.',
    errHttp: 'Error {code} del nodo: {msg}',
    errNetwork: 'No hay conexión con el servidor local. ¿Sigue abierto?',
    tipEntry: 'Entrada', tipExit: 'Salida', tipPrice: 'Precio', tipToday: 'Hoy', marketPrice: 'Precio de mercado: {p}',
    hide: 'Ocultar cantidades', show: 'Mostrar cantidades',
    footer: 'Código abierto · MIT · Solo de lectura: nunca pide claves privadas.',
    csvName: 'entradas-btc',
  },
  en: {
    subtitle: 'Your bitcoin entries on top of the price chart. Everything is queried from your own node and nothing is stored.',
    descLabel: 'Descriptor or xpub / ypub / zpub',
    descPlaceholder: 'wsh(sortedmulti(2,[a1b2c3d4/48h/0h/0h/2h]xpub6E…/<0;1>/*,[…]xpub6F…/<0;1>/*,[…]xpub6G…/<0;1>/*))#checksum\nor just: zpub6r…',
    descHint: 'Sparrow: Settings → Export → Output Descriptor. Specter: Settings → Export. Supports multisig (wsh / sh-wsh with multi or sortedmulti), wpkh, sh(wpkh), pkh and tr.',
    addrType: 'Address type',
    typeWpkh: 'Native SegWit (bc1q…)', typeShWpkh: 'Nested SegWit (3…)', typePkh: 'Legacy (1…)', typeTr: 'Taproot (bc1p…)',
    currency: 'Currency', gap: 'Gap limit',
    network: 'Network', netMain: 'Mainnet (your node)', netTestnet4: 'Testnet4 (practice)', netSignet: 'Signet (practice)', netTestnet3: 'Testnet3 (legacy)',
    testnetNotice: 'Test network: these coins are worthless. They are valued at the real BTC price from your node so you can practice. Test transactions come from mempool.space; prices always come from your local mempool.',
    netSwitched: 'This is a {kind} key; network switched to {net}.', kindTest: 'testnet', kindMain: 'mainnet',
    viewTx: 'View', clickHint: 'Click a dot to open the transaction in the mempool.', tipClick: 'Click to open in the mempool',
    connection: 'Node connection',
    apiLabel: 'Mempool API',
    apiHint: '"/api" goes through the local server to your node. Never point it at a public mempool with your real descriptor: you would hand over all your addresses.',
    explorerLabel: 'Explorer for links',
    analyze: 'Analyze', demo: 'Try demo',
    firstAddr: 'First receive address: <b>{addr}</b>',
    firstAddrHint: 'Compare it with your wallet. If it does not match, the descriptor or the address type is wrong.',
    onlyOneChain: 'The descriptor had a single chain; change addresses are scanned too.',
    demoNotice: 'Demo mode: made-up transactions priced with real data from your node.',
    kpiPnlPct: 'Current return', kpiPnl: 'Unrealized gain', kpiBalance: 'Balance', kpiValue: 'Value today',
    kpiCost: 'Cost of holdings', kpiAvg: 'Your average price', kpiPrice: 'BTC price now', kpiInvested: 'Total invested',
    kpiMultiple: 'Multiple', kpiEntries: 'Entries',
    chartTitle: 'BTC price and your entries',
    legPrice: 'BTC price', legBuys: 'Entries (size = amount)', legSells: 'Exits', legAvg: 'Your average price',
    log: 'Log', rangeAll: 'All', range1: '1Y', range3: '3Y', range5: '5Y',
    movesTitle: 'Transactions',
    movesHint: 'Each entry is priced at the block in which it reached the wallet. If you bought earlier on an exchange, type your real price; for gifts or mining, use 0. Stored only in this browser.',
    resetPrices: 'Clear edited prices', exportCsv: 'Export CSV',
    thDate: 'Date', thType: 'Type', thAmount: 'Amount', thPrice: 'Price', thValue: 'Value today', thResult: 'Return', thTx: 'Tx',
    in: 'Entry', out: 'Exit', pending: 'pending',
    scanning: 'Scanning {chain} addresses: {from}–{to}…',
    chainReceive: 'receive', chainChange: 'change', chainSingle: 'wallet',
    loadingPrices: 'Loading prices…', pricing: 'Pricing each transaction: {n}/{total}…',
    done: 'Done: {addrs} used addresses · {moves} transactions.',
    errNoInput: 'Paste a descriptor or an xpub first.',
    errNoMoves: 'No transactions found. Check that the first address matches your wallet.',
    errNoPrices: 'Your mempool has no historical prices. Enable them in its settings.',
    errFile: 'You opened the file directly. Start the server (start.bat / start.sh) and open http://127.0.0.1:8735.',
    errYZpub: 'A Ypub/Zpub is one piece of a multisig: paste the full descriptor with every key.',
    errKey: 'Unknown key: {k}…', errMalformed: 'Malformed key: {k}…',
    errPath: 'The key path must end in /* (no hardened derivation).',
    errSegment: 'Unsupported path segment: {s}',
    errTrTree: 'Taproot with a script tree is not supported.',
    errFunc: 'Unsupported descriptor function: {f}()',
    errParse: 'Cannot understand this part of the descriptor: {s}…',
    err429: 'The node is rejecting too many requests (429). Try again in a minute.',
    errHttp: 'Node error {code}: {msg}',
    errNetwork: 'Cannot reach the local server. Is it still running?',
    tipEntry: 'Entry', tipExit: 'Exit', tipPrice: 'Price', tipToday: 'Today', marketPrice: 'Market price: {p}',
    hide: 'Hide amounts', show: 'Show amounts',
    footer: 'Open source · MIT · Read-only: never asks for private keys.',
    csvName: 'btc-entries',
  },
};

let current = 'es';

export function setLang(l) {
  current = DICT[l] ? l : 'en';
  document.documentElement.lang = current;
  document.querySelectorAll('[data-i18n]').forEach((el) => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll('[data-i18n-ph]').forEach((el) => { el.placeholder = t(el.dataset.i18nPh); });
  document.querySelectorAll('[data-i18n-title]').forEach((el) => { el.title = t(el.dataset.i18nTitle); });
}

export const lang = () => current;
export const locale = () => (current === 'es' ? 'es-ES' : 'en-US');

export function t(key, vars = {}) {
  const s = DICT[current][key] ?? DICT.en[key] ?? key;
  return s.replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? `{${k}}`));
}

export function guessLang() {
  return (navigator.language || 'en').toLowerCase().startsWith('es') ? 'es' : 'en';
}
