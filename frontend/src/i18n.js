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

// Текст ошибки API по её коду. Два сбоя создания кампании имеют отдельные тексты, потому что
// человеку нужно проверить Keitaro: результат неизвестен (кампания могла создаться) или откат
// не удался (осталась недосозданная кампания).
export function errorText(error) {
  const { code, details } = error;
  if (code === 'campaign_create_failed' && details.result_unknown) {
    return t('errors.campaign_create_unknown_result', details);
  }
  if (code === 'campaign_create_failed' && details.rolled_back === false) {
    return t('errors.campaign_create_failed_not_rolled_back', details);
  }
  const key = `errors.${code}`;
  const text = t(key, details);
  return text === key ? t('errors.internal_error') : text;
}
