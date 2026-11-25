// Сглаживание: не больше одного сигнала на кампанию (и на список) за короткий интервал.
// Первый сигнал открывает окно, всё пришедшее за окно объединяется и уходит одним сообщением в
// конце. Разные потоки в одном окне (стрелка порядка шлёт два PUT разом) объединяются в сигнал
// по всей кампании, чтобы ни один не потерялся. Тесты — tests/smoother.test.js.
export const WINDOW_MS = 1000;

export function mergeSignals(first, second) {
  return {
    campaign_id: first.campaign_id,
    stream_id: first.stream_id === second.stream_id ? first.stream_id : null,
  };
}

// send(signal) вызывается по закрытии окна; schedule подменяется в тестах.
export function createSmoother(send, { delay = WINDOW_MS, schedule = setTimeout } = {}) {
  const pending = new Map();
  return (signal) => {
    const key = signal.campaign_id ?? 'list';
    const waiting = pending.get(key);
    if (waiting) {
      pending.set(key, mergeSignals(waiting, signal));
      return;
    }
    pending.set(key, signal);
    schedule(() => {
      const ready = pending.get(key);
      pending.delete(key);
      send(ready);
    }, delay);
  };
}
