// t('ключ.через.точку') — достаёт текст интерфейса из texts/en.json.
// Единственное место, откуда компоненты берут видимые строки.
// Подстановки: t('key', { n: 3 }) заменяет {n} в тексте; массивы склеиваются через запятую.
import en from './texts/en.json';

export function t(key, params = {}) {
  const text = key.split('.').reduce((node, part) => node?.[part], en);
  if (typeof text !== 'string') return key;
  return text.replace(/\{(\w+)\}/g, (_, name) => {
    const value = params[name];
    if (value === undefined) return `{${name}}`;
    return Array.isArray(value) ? value.join(', ') : String(value);
  });
}
