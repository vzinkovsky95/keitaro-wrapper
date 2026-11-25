// Что именно уходит обёртке и как читается её ответ.
import test from 'node:test';
import assert from 'node:assert/strict';
import { deliver, signalBody, STATUS } from '../sender.js';

const settings = { wrapper: 'http://127.0.0.1:8000/campaigns', token: 'secret', tracker: '', mode: 'emulator' };

test('в теле только campaign_id и stream_id', () => {
  const body = signalBody({ campaign_id: 1, stream_id: null, url: 'x', requestBody: 'y' });
  assert.equal(body, '{"campaign_id":1,"stream_id":null}');
});

test('запрос: адрес обёртки, токен в заголовке, без куки', async () => {
  let seen;
  await deliver(settings, '{}', async (url, options) => {
    seen = { url, options };
    return { ok: true, status: 200 };
  });
  assert.equal(seen.url, 'http://127.0.0.1:8000/api/signals');
  assert.equal(seen.options.method, 'POST');
  assert.equal(seen.options.credentials, 'omit');
  assert.deepEqual(seen.options.headers, { 'Content-Type': 'application/json', 'X-Signal-Token': 'secret' });
  assert.equal(seen.options.body, '{}');
});

const answers = [
  [async () => ({ ok: true, status: 200 }), STATUS.OK],
  [async () => ({ ok: false, status: 401 }), STATUS.UNAUTHORIZED],
  [async () => ({ ok: false, status: 500 }), STATUS.UNREACHABLE],
  [async () => { throw new TypeError('network'); }, STATUS.UNREACHABLE],
];

for (const [index, [answer, expected]] of answers.entries()) {
  test(`статус связи #${index}: ${expected}`, async () => {
    assert.equal(await deliver(settings, '{}', answer), expected);
  });
}
