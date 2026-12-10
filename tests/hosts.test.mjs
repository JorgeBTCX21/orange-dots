// Which servers count as "on your network". Run: node --test tests/*.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { hostOf, whereIs } from '../app/hosts.js';

test('home names, private IPs and Tailscale are local', () => {
  for (const h of ['umbrel.local', 'UMBREL.local.', 'localhost', 'umbrel', 'mempool_web_1', 'nodo.lan', 'mempool.startos',
    'umbrel.tail1234.ts.net', '127.0.0.1', '192.168.1.50', '10.21.21.8', '172.16.0.1', '172.31.255.1', '169.254.1.1',
    '100.64.0.1', '100.127.9.9', '::1', 'fd7a:115c:a1e0::1', 'fe80::1']) assert.equal(whereIs(h), 'local', h);
});

test('everything else is outside, however it is written', () => {
  for (const h of ['mempool.space', 'electrum.blockstream.info', 'umbrel.local.evil.com', 'evillocal.com', 'notlocal.example', '8.8.8.8',
    '172.15.0.1', '172.32.0.1', '100.63.0.1', '100.128.0.1', '192.169.0.1', '134744072', '0x8080808', '8.8', '2606:4700::1111', '']) {
    assert.equal(whereIs(h), 'outside', h);
  }
});

test('.onion is told apart in any spelling', () => {
  for (const h of ['abc.onion', 'ABC.ONION', 'abc.onion.']) assert.equal(whereIs(h), 'onion', h);
});

test('host taken from a typed server', () => {
  assert.equal(hostOf('http://umbrel.local:3006/'), 'umbrel.local');
  assert.equal(hostOf('ssl://electrum.example.com:50002'), 'electrum.example.com');
  assert.equal(hostOf('tcp://[fd00::1]:50001'), 'fd00::1');
  assert.equal(hostOf('https://mempool.space'), 'mempool.space');
});
