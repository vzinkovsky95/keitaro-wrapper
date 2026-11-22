// Обращения к API обёртки. Ошибки приходят как {"error": {"code", "details"}} —
// превращаем их в ApiError, а текст по коду подбирает i18n.errorText.

export class ApiError extends Error {
  constructor(code, details = {}) {
    super(code);
    this.code = code;
    this.details = details;
  }
}

async function call(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new ApiError('network');
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(data?.error?.code ?? 'internal_error', data?.error?.details ?? {});
  }
  return data;
}

export const getDictionaries = () => call('/api/dictionaries');
export const searchOffers = (q) => call(`/api/offers?q=${encodeURIComponent(q)}`);
export const checkOffer = (id) => call(`/api/offers/${id}`);
export const createCampaign = (body) =>
  call('/api/campaigns', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
