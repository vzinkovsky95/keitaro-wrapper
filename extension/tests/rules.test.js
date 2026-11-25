// Таблица «запрос админки → сигнал»: строки — действия из замера админки эмулятора (FACTS.md).
import test from 'node:test';
import assert from 'node:assert/strict';
import { batchHasWrite, campaignFromTab, signalFor } from '../rules.js';

const TRACKER = 'https://tracker.test';
const TAB = `${TRACKER}/admin/#!/campaign/332/main`;
const LIST_TAB = `${TRACKER}/admin/#!/campaigns`;
const signal = (campaign_id, stream_id = null) => ({ campaign_id, stream_id });

const emulator = [
  // действие, метод, путь, вкладка, ожидаемый сигнал
  ['открыли кампанию', 'GET', '/admin_api/v1/campaigns/332/streams', TAB, null],
  ['чтение потока', 'GET', '/admin_api/v1/streams/605', TAB, null],
  ['preflight', 'OPTIONS', '/admin_api/v1/streams/605', TAB, null],
  ['телеметрия стенда', 'POST', '/admin/events', TAB, null],
  ['вход', 'POST', '/admin/session', TAB, null],
  ['«Сохранить» поток', 'PUT', '/admin_api/v1/streams/605', TAB, signal(332, 605)],
  ['стрелка порядка', 'PUT', '/admin_api/v1/streams/604', TAB, signal(332, 604)],
  ['удалили поток', 'DELETE', '/admin_api/v1/streams/605', TAB, signal(332, 605)],
  ['выключили поток', 'POST', '/admin_api/v1/streams/605/disable', TAB, signal(332, 605)],
  ['поток без кампании во вкладке', 'PUT', '/admin_api/v1/streams/605', LIST_TAB, signal(null)],
  ['создали поток', 'POST', '/admin_api/v1/streams', TAB, signal(332)],
  ['сохранили кампанию', 'PUT', '/admin_api/v1/campaigns/332', TAB, signal(332)],
  ['включили кампанию', 'POST', '/admin_api/v1/campaigns/332/enable', TAB, signal(332)],
  ['удалили кампанию из списка', 'DELETE', '/admin_api/v1/campaigns/340', LIST_TAB, signal(340)],
  ['id из пути важнее вкладки', 'DELETE', '/admin_api/v1/campaigns/340', TAB, signal(340)],
  ['создали кампанию', 'POST', '/admin_api/v1/campaigns', TAB, signal(null)],
  ['чужой путь', 'POST', '/admin_api/v1/offers', TAB, null],
  ['?batch в режиме эмулятора', 'POST', '/admin/?batch', TAB, null],
];

for (const [action, method, path, tabUrl, expected] of emulator) {
  test(`эмулятор: ${action}`, () => {
    const got = signalFor({
      mode: 'emulator', method, url: TRACKER + path, trackerOrigin: TRACKER, tabUrl,
    });
    assert.deepEqual(got, expected);
  });
}

const keitaro = [
  ['пакет с записью', 'POST', '/admin/?batch', TAB, true, signal(332)],
  ['пакет только из чтений', 'POST', '/admin/?batch', TAB, false, null],
  ['запись без кампании во вкладке', 'POST', '/admin/?batch', LIST_TAB, true, signal(null)],
  ['не пакет', 'POST', '/admin/?object=x', TAB, true, null],
  ['Admin API в режиме Keitaro', 'PUT', '/admin_api/v1/streams/605', TAB, false, null],
];

for (const [action, method, path, tabUrl, batchWrite, expected] of keitaro) {
  test(`Keitaro: ${action}`, () => {
    const got = signalFor({
      mode: 'keitaro', method, url: TRACKER + path, trackerOrigin: TRACKER, tabUrl, batchWrite,
    });
    assert.deepEqual(got, expected);
  });
}

test('запрос не к трекеру из настроек — не сигнал', () => {
  for (const origin of ['https://other.test', 'http://tracker.test', 'https://tracker.test:8443']) {
    const got = signalFor({
      mode: 'emulator', method: 'PUT', url: `${origin}/admin_api/v1/streams/1`,
      trackerOrigin: TRACKER, tabUrl: TAB,
    });
    assert.equal(got, null);
  }
});

test('id кампании из адреса вкладки', () => {
  assert.equal(campaignFromTab(TAB), 332);
  assert.equal(campaignFromTab(`${TRACKER}/admin/#!/campaign/7`), 7);
  for (const url of [LIST_TAB, `${TRACKER}/admin/`, `${TRACKER}/admin/#!/offer/5/x`, null]) {
    assert.equal(campaignFromTab(url), null);
  }
});

const raw = (...texts) => ({ raw: texts.map((text) => ({ bytes: new TextEncoder().encode(text) })) });
const read = { method: 'GET', params: { object: 'diagnostics.index' }, path: '' };

test('тело пакета: есть ли пишущий элемент', () => {
  assert.equal(batchHasWrite(raw(JSON.stringify([read]))), false);
  assert.equal(batchHasWrite(raw(JSON.stringify([read, { method: 'POST', params: {} }]))), true);
  assert.equal(batchHasWrite(raw(JSON.stringify([{ method: 'delete' }]))), true);
  const split = JSON.stringify([{ method: 'PUT', params: { name: 'поток' } }]);
  assert.equal(batchHasWrite(raw(split.slice(0, 10), split.slice(10))), true);
});

test('непонятное тело — не сигнал', () => {
  for (const body of [undefined, {}, { formData: { a: ['1'] } }, raw('не json'), raw('{"method":"POST"}'), raw('[1,null]')]) {
    assert.equal(batchHasWrite(body), false);
  }
});
