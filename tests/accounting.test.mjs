// Accounting tests with invented transactions. Run: node --test tests/accounting.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { compute, toMoves, validTxs } from '../app/accounting.js';

const ME = 'mine', BTC = 1e8;
const mine = new Map([[ME, 'Wallet']]);
const id = (c) => c.repeat(64);
const tx = (txid, height, time, spent, received) => ({
  txid,
  status: height ? { confirmed: true, block_height: height, block_time: time } : { confirmed: false },
  vin: [{ prevout: { scriptpubkey_address: spent ? ME : 'other', value: spent || 1 } }],
  vout: [{ scriptpubkey_address: received ? ME : 'other', value: received || 1 }],
});
const balance = (txs, price = 20000) => {
  const moves = toMoves(txs, mine, 2e9);
  moves.forEach((m) => { m.price = price; });
  return compute(moves, {}, price);
};
const old = tx(id('c'), 790000, 1690000000, 0, BTC / 2);

test('receiving and spending in the same block', () => {
  const r = balance([tx(id('b'), 800000, 1700000000, BTC, 0), tx(id('a'), 800000, 1700000000, 0, BTC), old]);
  assert.equal(r.balance, 0.5);
  assert.equal(r.cost, 10000);
});

test('a later block with an earlier clock', () => {
  const r = balance([tx(id('b'), 800001, 1699999400, BTC, 0), tx(id('a'), 800000, 1700000000, 0, BTC), old]);
  assert.equal(r.balance, 0.5);
  assert.deepEqual(r.steps.map((s) => s.t), [...r.steps.map((s) => s.t)].sort((x, y) => x - y));
});

test('unconfirmed transactions come last, entries first', () => {
  const r = balance([tx(id('b'), 0, 0, BTC, 0), tx(id('a'), 0, 0, 0, BTC), old]);
  assert.equal(r.balance, 0.5);
});

test('transfers between your own wallets only cost the fee', () => {
  const own = tx(id('d'), 800002, 1700000600, BTC / 2, BTC / 2 - 1000);
  assert.equal(balance([own, old]).balance, 0.49999);
});

test('average cost and return', () => {
  const moves = toMoves([tx(id('a'), 1, 100, 0, BTC), tx(id('b'), 2, 200, 0, BTC), tx(id('d'), 3, 300, BTC, 0)], mine);
  [10000, 30000, 40000].forEach((p, i) => { moves[i].price = p; });
  const r = compute(moves, {}, 40000);
  assert.deepEqual([r.balance, r.avg, r.cost, r.pnl, r.pct], [1, 20000, 20000, 20000, 100]);
  assert.equal(compute(moves, { [id('a')]: 20000 }, 40000).avg, 25000); // an edited price
});

test('data that are not transactions are refused', () => {
  assert.ok(validTxs([old, tx(id('b'), 0, 0, 0, 1)]) && validTxs([]));
  assert.ok(validTxs([{ ...old, vin: [{ is_coinbase: true, prevout: null }] }]));
  for (const bad of [null, {}, [null], [{ ...old, txid: '"><img src=x>' }], [{ ...old, vout: [{ value: '1' }] }], [{ ...old, vout: [{ value: -1 }] }],
    [{ ...old, status: { confirmed: true, block_height: '<b>1</b>', block_time: 1 } }], [{ ...old, vin: null }]]) assert.equal(validTxs(bad), false);
});
