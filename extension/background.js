// Фоновая часть расширения: смотрит на запросы админки Keitaro (только наблюдение), по таблице
// правил (rules.js) решает, было ли сохранение, и шлёт сигнал обёртке. Здесь только обвязка
// браузера; вся логика — в чистых модулях.
//
// Тело запроса: слушатель без requestBody смотрит на Admin API (эмулятор); слушатель с телом
// стоит всегда, но только на адресах /admin/?batch — это пакеты настоящего Keitaro. Эмулятор
// таких запросов не шлёт, так что тел его запросов браузер расширению не передаёт.
// Оба регистрируются один раз при запуске и не снимаются: браузер усыпляет фон и будит его по
// слушателю, запомненному под порядковым номером; добавленный позже потерял бы первое событие.
import { batchHasWrite, isRead, signalFor } from './rules.js';
import { createSmoother } from './smoother.js';
import { DEFAULT_SETTINGS, isComplete, originOf } from './settings.js';
import { deliver, signalBody, STATUS } from './sender.js';

const LOG_LIMIT = 20;
const BADGES = {
  [STATUS.OK]: { text: '✓', color: '#2e7d32' },
  [STATUS.UNAUTHORIZED]: { text: '!', color: '#b00020' },
  [STATUS.UNREACHABLE]: { text: '×', color: '#b00020' },
};
const API_FILTER = { urls: ['*://*/admin_api/v1/*'] };
const BATCH_FILTER = { urls: ['*://*/admin/?batch*'] };

const readSettings = async () =>
  (await chrome.storage.local.get('settings')).settings ?? DEFAULT_SETTINGS;

// Записи в журнал — строго по очереди, иначе параллельные затирают друг друга.
let queue = Promise.resolve();

async function record(signal, body, status) {
  const { log = [] } = await chrome.storage.local.get('log');
  log.unshift({ time: Date.now(), ...signal, status });
  await chrome.storage.local.set({ log: log.slice(0, LOG_LIMIT), status, lastSent: body });
  await chrome.action.setBadgeBackgroundColor({ color: BADGES[status].color });
  await chrome.action.setBadgeText({ text: BADGES[status].text });
}

async function send(signal) {
  const settings = await readSettings();
  if (!isComplete(settings)) return;
  const body = signalBody(signal);
  const status = await deliver(settings, body);
  queue = queue.then(() => record(signal, body, status)).catch(console.error);
}

const smooth = createSmoother(send);

// Адрес вкладки виден без права tabs: на адрес трекера есть доступ.
async function tabUrl(tabId) {
  if (tabId < 0) return null;
  try {
    return (await chrome.tabs.get(tabId)).url ?? null;
  } catch {
    return null;
  }
}

async function handle(details, requestBody) {
  if (isRead(details.method)) return;
  const [settings, tab] = await Promise.all([readSettings(), tabUrl(details.tabId)]);
  const signal = signalFor({
    mode: settings.mode,
    method: details.method,
    url: details.url,
    trackerOrigin: originOf(settings.tracker),
    tabUrl: tab,
    // тело смотрим только в режиме Keitaro и только чтобы узнать метод
    batchWrite: settings.mode === 'keitaro' && requestBody ? batchHasWrite(requestBody) : false,
  });
  if (signal) smooth(signal);
}

const requests = chrome.webRequest.onBeforeRequest;
requests.addListener((details) => {
  handle(details);
}, API_FILTER);
requests.addListener(
  (details) => {
    handle(details, details.requestBody);
  },
  BATCH_FILTER,
  ['requestBody'],
);
