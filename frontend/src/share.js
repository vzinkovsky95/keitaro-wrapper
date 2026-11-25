// Разбор доли, введённой руками. Чистая функция (тест — tests/share.test.js).
//   { empty: true }          — ничего не ввели: менять нечего;
//   { share: 34 }            — целое число; диапазон 0..100 проверяет сервер (share_invalid);
//   { error: 'share_invalid' } — не целое число, на сервер не отправляем.
export function parseShare(draft) {
  const text = String(draft ?? '').trim();
  if (text === '') return { empty: true };
  if (!/^-?\d+$/.test(text)) return { error: 'share_invalid' };
  return { share: Number(text) };
}
