// Разбор ручной доли: что уйдёт на сервер, что нет.
import test from 'node:test';
import assert from 'node:assert/strict';
import { parseShare } from '../src/share.js';

const cases = [
  ['34', { share: 34 }],
  [' 50 ', { share: 50 }],
  ['0', { share: 0 }],
  ['007', { share: 7 }],
  [34, { share: 34 }], // число (так отдаёт поле type=number) не роняет разбор
  ['101', { share: 101 }], // диапазон проверяет сервер и объясняет отказ
  ['-1', { share: -1 }],
  ['', { empty: true }],
  ['   ', { empty: true }],
  [null, { empty: true }],
  [undefined, { empty: true }],
  ['12.5', { error: 'share_invalid' }],
  ['12,5', { error: 'share_invalid' }],
  ['abc', { error: 'share_invalid' }],
  ['1e2', { error: 'share_invalid' }],
  ['0x10', { error: 'share_invalid' }],
  ['50%', { error: 'share_invalid' }],
];

for (const [input, expected] of cases) {
  test(`parseShare(${JSON.stringify(input)})`, () => {
    assert.deepEqual(parseShare(input), expected);
  });
}
