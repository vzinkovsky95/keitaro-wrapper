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

// ---- редактор ----
const post = (path, body) =>
  call(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });

export const getCampaigns = () => call('/api/campaigns');
export const getListState = () => call('/api/list-state');
export const fetchImportable = () => post('/api/keitaro-campaigns');
export const importCampaign = (ktCampaignId) =>
  post('/api/campaigns/import', { kt_campaign_id: ktCampaignId });
export const getCampaign = (id) => call(`/api/campaigns/${id}`);
export const fetchStreams = (id) => post(`/api/campaigns/${id}/fetch`);
export const addOffer = (streamId, offerId) => post(`/api/streams/${streamId}/offers`, { offer_id: offerId });
export const removeOffer = (linkId) => post(`/api/stream-offers/${linkId}/remove`);
export const bringBack = (linkId) => post(`/api/stream-offers/${linkId}/bring-back`);
export const setPin = (linkId, pinned, share = null) =>
  call(`/api/stream-offers/${linkId}/pin`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pinned, share }),
  });
export const pushStream = (streamId) => post(`/api/streams/${streamId}/push`);
export const recalculateStream = (streamId) => post(`/api/streams/${streamId}/recalculate`);
export const cancelStream = (streamId) => post(`/api/streams/${streamId}/cancel`);
