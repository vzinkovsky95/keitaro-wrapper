// Настройки расширения и права на адреса. Чистые функции (тесты — tests/settings.test.js).
export const DEFAULT_SETTINGS = { tracker: '', wrapper: '', token: '', mode: 'emulator' };

// Из введённого адреса берём только «схема://хост:порт»; не http(s) — null.
export function originOf(address) {
  try {
    const url = new URL(String(address).trim());
    return url.protocol === 'http:' || url.protocol === 'https:' ? url.origin : null;
  } catch {
    return null;
  }
}

// Шаблон для permissions.request: порт в нём не указывается (Firefox его не принимает).
export function permissionPattern(origin) {
  const url = new URL(origin);
  return `${url.protocol}//${url.hostname}/*`;
}

// Права нужны только на два введённых адреса: трекер и обёртку.
export function permissionOrigins(settings) {
  const origins = [settings.tracker, settings.wrapper].map(originOf).filter(Boolean);
  return [...new Set(origins.map(permissionPattern))];
}

export function isComplete(settings) {
  return Boolean(originOf(settings.tracker) && originOf(settings.wrapper) && settings.token);
}
