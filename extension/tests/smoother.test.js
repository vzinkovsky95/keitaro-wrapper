// Сглаживание сигналов: окно, объединение потоков, независимость кампаний.
import test from 'node:test';
import assert from 'node:assert/strict';
import { createSmoother, WINDOW_MS } from '../smoother.js';

function setup() {
  const sent = [];
  const timers = [];
  const push = createSmoother((signal) => sent.push(signal), {
    schedule: (run, delay) => timers.push({ run, delay }),
  });
  const closeWindows = () => timers.splice(0).forEach((timer) => timer.run());
  return { sent, timers, push, closeWindows };
}

const signal = (campaign_id, stream_id = null) => ({ campaign_id, stream_id });

test('повторы по одному потоку уходят одним сигналом в конце окна', () => {
  const { sent, timers, push, closeWindows } = setup();
  push(signal(1, 5));
  push(signal(1, 5));
  assert.deepEqual([sent.length, timers.length, timers[0].delay], [0, 1, WINDOW_MS]);
  closeWindows();
  assert.deepEqual(sent, [signal(1, 5)]);
});

test('два разных потока разом (стрелка порядка) — сигнал по всей кампании', () => {
  const { sent, push, closeWindows } = setup();
  push(signal(1, 604));
  push(signal(1, 605));
  push(signal(1, 604));
  closeWindows();
  assert.deepEqual(sent, [signal(1)]);
});

test('у каждой кампании и у списка своё окно', () => {
  const { sent, push, closeWindows } = setup();
  push(signal(1, 5));
  push(signal(2, 6));
  push(signal(null));
  push(signal(null));
  closeWindows();
  assert.deepEqual(sent, [signal(1, 5), signal(2, 6), signal(null)]);
});

test('после окна следующий сигнал уходит снова', () => {
  const { sent, push, closeWindows } = setup();
  push(signal(1, 5));
  closeWindows();
  push(signal(1, 6));
  closeWindows();
  assert.deepEqual(sent, [signal(1, 5), signal(1, 6)]);
});
