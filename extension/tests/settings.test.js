// Адреса из настроек, права на них и неизменность минимальных прав в манифесте.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { isComplete, originOf, permissionOrigins } from '../settings.js';

test('из адреса берётся только origin, не http(s) не принимаем', () => {
  assert.equal(originOf(' https://tracker.test/admin/#!/x '), 'https://tracker.test');
  assert.equal(originOf('http://127.0.0.1:8000/'), 'http://127.0.0.1:8000');
  for (const bad of ['', 'tracker.test', 'ftp://tracker.test', 'javascript:alert(1)']) {
    assert.equal(originOf(bad), null);
  }
});

test('права — только на два введённых адреса, без порта и без повторов', () => {
  assert.deepEqual(permissionOrigins({ tracker: 'https://tracker.test/admin', wrapper: 'http://127.0.0.1:8000' }), [
    'https://tracker.test/*', 'http://127.0.0.1/*',
  ]);
  assert.deepEqual(permissionOrigins({ tracker: 'http://h:1', wrapper: 'http://h:2' }), ['http://h/*']);
});

test('настройки полны, только когда есть оба адреса и токен', () => {
  const full = { tracker: 'https://a.test', wrapper: 'https://b.test', token: 't' };
  assert.equal(isComplete(full), true);
  for (const key of Object.keys(full)) assert.equal(isComplete({ ...full, [key]: '' }), false);
});

test('манифест: права минимальные', () => {
  const manifest = JSON.parse(readFileSync(new URL('../manifest.json', import.meta.url)));
  assert.deepEqual(manifest.permissions, ['webRequest', 'storage']);
  assert.deepEqual(manifest.optional_host_permissions, ['http://*/*', 'https://*/*']);
  assert.equal(manifest.host_permissions, undefined);
  assert.equal(manifest.content_scripts, undefined);
  assert.deepEqual(manifest.background.scripts, [manifest.background.service_worker]);
});
