// Отправка сигнала обёртке. Уходят только campaign_id и stream_id в теле и токен сигналов в
// заголовке; куки не отправляются. Тесты — tests/sender.test.js.
import { originOf } from './settings.js';

const TIMEOUT_MS = 5000;

export const STATUS = { OK: 'ok', UNAUTHORIZED: 'unauthorized', UNREACHABLE: 'unreachable' };

// Тело собирается из двух полей поимённо: ничего лишнего из объекта сигнала не утечёт.
export const signalBody = ({ campaign_id, stream_id }) => JSON.stringify({ campaign_id, stream_id });

// Отправляет готовое тело; возвращает статус связи по итогу.
export async function deliver(settings, body, fetchImpl = fetch) {
  try {
    const response = await fetchImpl(`${originOf(settings.wrapper)}/api/signals`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Signal-Token': settings.token },
      body,
      credentials: 'omit',
      cache: 'no-store',
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    if (response.ok) return STATUS.OK;
    return response.status === 401 ? STATUS.UNAUTHORIZED : STATUS.UNREACHABLE;
  } catch {
    return STATUS.UNREACHABLE;
  }
}
