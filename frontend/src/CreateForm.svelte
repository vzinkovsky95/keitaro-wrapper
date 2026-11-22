<!--
  Форма создания кампании (макет из ТЗ: Name · Geo · Offer · Create) плюс домен/группа/источник.
  Префикс кампаний показан перед именем и подставляется на сервере. После успеха — ссылка
  на кампанию в админке Keitaro. Все подписи — из texts/en.json, ошибки — по коду из API.
-->
<script>
  import { onMount } from 'svelte';
  import { t, errorText } from './i18n.js';
  import { getDictionaries, createCampaign } from './api.js';
  import { link } from './router.svelte.js';
  import OfferPicker from './OfferPicker.svelte';

  let { oncreated = () => {} } = $props();

  let dict = $state(null);
  let error = $state(null);
  let result = $state(null);
  let busy = $state(false);

  let name = $state('');
  let geo = $state('');
  let offer = $state(null);
  let domainId = $state(null);
  let groupId = $state(null);
  let sourceId = $state(null);

  onMount(async () => {
    try {
      dict = await getDictionaries();
      domainId = dict.defaults.domain_id;
      groupId = dict.defaults.group_id;
      sourceId = dict.defaults.traffic_source_id;
    } catch (e) {
      error = e;
    }
  });

  const ready = $derived(name.trim() !== '' && geo.trim() !== '' && offer !== null && !busy);

  async function submit(event) {
    event.preventDefault();
    busy = true;
    error = null;
    result = null;
    try {
      const created = await createCampaign({
        name,
        geo,
        offer_id: offer.id,
        domain_id: domainId,
        group_id: groupId,
        traffic_source_id: sourceId,
      });
      result = created;
      oncreated();
    } catch (e) {
      error = e;
    } finally {
      busy = false;
    }
  }
</script>

<h2>{t('create.title')}</h2>

{#if !dict && !error}
  <p>{t('create.loading')}</p>
{/if}

{#if dict}
  <form onsubmit={submit}>
    <label>
      <span>{t('create.name')}</span>
      <span class="name-row">
        <code>{dict.campaign_prefix}</code>
        <input type="text" bind:value={name} placeholder={t('create.name_placeholder')} />
      </span>
    </label>
    <label>
      <span>{t('create.geo')}</span>
      <input type="text" bind:value={geo} placeholder={t('create.geo_placeholder')} />
    </label>
    <div class="field">
      <span>{t('create.offer')}</span>
      <OfferPicker bind:selected={offer} />
    </div>
    <label>
      <span>{t('create.domain')}</span>
      <select bind:value={domainId}>
        {#each dict.domains as item (item.id)}<option value={item.id}>{item.name}</option>{/each}
      </select>
    </label>
    <label>
      <span>{t('create.group')}</span>
      <select bind:value={groupId}>
        {#each dict.groups as item (item.id)}<option value={item.id}>{item.name}</option>{/each}
      </select>
    </label>
    <label>
      <span>{t('create.traffic_source')}</span>
      <select bind:value={sourceId}>
        {#each dict.traffic_sources as item (item.id)}<option value={item.id}>{item.name}</option>{/each}
      </select>
    </label>
    <button type="submit" disabled={!ready}>
      {busy ? t('create.submitting') : t('create.submit')}
    </button>
  </form>
{/if}

{#if error}
  <p class="error">{errorText(error)}</p>
{/if}

{#if result}
  <section class="done">
    <p>{t('create.done')}: <strong>{result.campaign.name}</strong></p>
    <p><a href={result.campaign.admin_url} target="_blank" rel="noopener">{t('create.open_in_keitaro')}</a></p>
    <p>
      <a href={`/campaigns/${result.campaign.local_id}`} onclick={(e) => link(e, `/campaigns/${result.campaign.local_id}`)}>
        {t('create.open_editor')}
      </a>
    </p>
    <p>{t('create.streams')}: {result.streams.map((s) => `${s.name} (#${s.id})`).join(', ')}</p>
  </section>
{/if}

<style>
  form { display: grid; gap: 12px; max-width: 480px; }
  label, .field { display: grid; gap: 4px; }
  .name-row { display: flex; gap: 6px; align-items: center; }
  .name-row input { flex: 1; }
  input, select { padding: 6px 8px; }
  button[type='submit'] { padding: 8px 12px; background: #bcd2f5; border: 1px solid #889; cursor: pointer; }
  button[type='submit']:disabled { opacity: 0.5; cursor: not-allowed; }
  .error { color: #b00020; }
  .done { margin-top: 16px; padding: 8px 12px; background: #e8f5e9; max-width: 480px; }
</style>
