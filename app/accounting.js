// Accounting: from the transactions of your addresses to entries, exits, balance and average
// cost. No network and no page here, so it can be tested on its own (tests/accounting.test.mjs).
export const SAT = 1e8;

const TXID = /^[0-9a-f]{64}$/;
const isAmount = (v) => Number.isSafeInteger(v) && v >= 0;
const isOut = (o) => !!o && isAmount(o.value);

/** True if a list of transactions has the shape the app relies on (your node is not trusted blindly). */
export function validTxs(list) {
  return Array.isArray(list) && list.every((x) => x && TXID.test(x.txid) && x.status
    && (!x.status.confirmed || (Number.isSafeInteger(x.status.block_time) && Number.isSafeInteger(x.status.block_height)))
    && Array.isArray(x.vout) && x.vout.every(isOut)
    && Array.isArray(x.vin) && x.vin.every((v) => v && (!v.prevout || isOut(v.prevout))));
}

// The blockchain's order, not the clock's: a block may carry an earlier time than the one
// before it. Inside a block, entries go before exits, so coins never leave before they arrive.
const byChain = (a, b) => (a.pending - b.pending) || ((a.height ?? 0) - (b.height ?? 0)) || ((b.net > 0) - (a.net > 0)) || (a.t - b.t);

/** Net effect of each transaction on your wallets. mine: address -> wallet name. */
export function toMoves(txs, mine, now = Math.floor(Date.now() / 1000)) {
  return txs.map((x) => {
    const outs = x.vout.filter((o) => mine.has(o.scriptpubkey_address));
    const ins = x.vin.filter((v) => v.prevout && mine.has(v.prevout.scriptpubkey_address));
    const inSum = outs.reduce((s, o) => s + o.value, 0);
    const outSum = ins.reduce((s, v) => s + v.prevout.value, 0);
    // Which of your wallets the transaction touched (shown when there are several).
    const who = [...new Set([...ins.map((v) => mine.get(v.prevout.scriptpubkey_address)), ...outs.map((o) => mine.get(o.scriptpubkey_address))])];
    return { txid: x.txid, t: x.status.block_time || now, height: x.status.block_height ?? null, pending: !x.status.confirmed, net: inSum - outSum, who };
  }).filter((m) => m.net !== 0).sort(byChain);
}

/** Balance, average cost and return. moves must come in the order of toMoves. */
export function compute(moves, edits, now) {
  let sats = 0, cost = 0, invested = 0, entries = 0, t = 0;
  const steps = [];
  for (const m of moves) {
    m.used = m.net > 0 && edits[m.txid] != null ? edits[m.txid] : m.price;
    if (m.net > 0) {
      const b = m.net / SAT;
      sats += m.net; cost += b * m.used; invested += b * m.used; entries++;
    } else {
      const avg = sats > 0 ? cost / (sats / SAT) : 0;
      sats += m.net; cost -= (-m.net / SAT) * avg;
      if (sats <= 0) { sats = 0; cost = 0; }
    }
    t = Math.max(t, m.t); // the average line never goes back in time
    steps.push({ t, avg: sats > 0 ? cost / (sats / SAT) : null });
  }
  const balance = sats / SAT, value = balance * now;
  return { balance, cost, invested, entries, value, avg: balance > 0 ? cost / balance : 0, pnl: value - cost, pct: cost > 0 ? (value / cost - 1) * 100 : null, steps };
}
