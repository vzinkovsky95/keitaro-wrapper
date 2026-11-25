// Правила «запрос админки → сигнал». Всё знание о том, что считать сохранением, — в таблице
// RULES: новый вид сигнала = новая строка, логика ниже не меняется. Чистые функции без chrome.*
// (тесты — tests/rules.test.js).
//
//   scope: 'stream'   — сигнал про поток (id из пути), кампания — из адреса вкладки;
//          'campaign' — про кампанию (id из пути, а если его там нет — из адреса вкладки);
//          'list'     — про список кампаний.
// Кампанию узнать неоткуда — сигнал уровня списка (campaign_id = null).

const READ_METHODS = new Set(['GET', 'HEAD', 'OPTIONS']);
const ANY_WRITE = 'any write';

export const RULES = [
  // эмулятор: админка пишет прямо в Admin API
  { mode: 'emulator', method: ANY_WRITE, path: /^\/admin_api\/v1\/streams\/(?<stream>\d+)(\/|$)/, scope: 'stream' },
  { mode: 'emulator', method: 'POST', path: /^\/admin_api\/v1\/streams\/?$/, scope: 'campaign' },
  { mode: 'emulator', method: ANY_WRITE, path: /^\/admin_api\/v1\/campaigns\/(?<campaign>\d+)(\/|$)/, scope: 'campaign' },
  { mode: 'emulator', method: 'POST', path: /^\/admin_api\/v1\/campaigns\/?$/, scope: 'list' },
  // настоящий Keitaro: всё идёт пакетами POST /admin/?batch; поток из пакета не известен
  { mode: 'keitaro', method: 'POST', path: /^\/admin\/?$/, batch: true, scope: 'campaign' },
];

export const isRead = (method) => READ_METHODS.has(String(method).toUpperCase());

// id кампании из адреса вкладки админки: …/admin/#!/campaign/<id>/<вкладка>
export function campaignFromTab(tabUrl) {
  const found = String(tabUrl ?? '').match(/#!\/campaign\/(\d+)(?:[/?]|$)/);
  return found ? Number(found[1]) : null;
}

// Есть ли в теле пакета ?batch хоть один пишущий элемент. На вход — details.requestBody из
// webRequest. Непонятное тело — не сигнал. Само тело дальше этой функции не уходит.
export function batchHasWrite(requestBody) {
  const chunks = (requestBody?.raw ?? []).filter((part) => part.bytes);
  const decoder = new TextDecoder();
  const text = chunks.map((part) => decoder.decode(part.bytes, { stream: true })).join('') + decoder.decode();
  let items;
  try {
    items = JSON.parse(text);
  } catch {
    return false;
  }
  return Array.isArray(items) && items.some((item) => typeof item?.method === 'string' && !isRead(item.method));
}

function matches(rule, mode, method, url) {
  if (rule.mode !== mode || !rule.path.test(url.pathname)) return false;
  if (rule.batch && !url.searchParams.has('batch')) return false;
  return rule.method === ANY_WRITE ? !isRead(method) : rule.method === method;
}

// Сигнал { campaign_id, stream_id } для запроса или null. batchWrite — итог batchHasWrite.
export function signalFor({ mode, method, url, trackerOrigin, tabUrl, batchWrite = false }) {
  const parsed = new URL(url);
  if (parsed.origin !== trackerOrigin) return null;
  const rule = RULES.find((candidate) => matches(candidate, mode, method, parsed));
  if (!rule || (rule.batch && !batchWrite)) return null;

  const groups = parsed.pathname.match(rule.path).groups ?? {};
  let campaign = null;
  if (rule.scope !== 'list') {
    campaign = groups.campaign ? Number(groups.campaign) : campaignFromTab(tabUrl);
  }
  const stream = rule.scope === 'stream' && campaign !== null ? Number(groups.stream) : null;
  return { campaign_id: campaign, stream_id: stream };
}
