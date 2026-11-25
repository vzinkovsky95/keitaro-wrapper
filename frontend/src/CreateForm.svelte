<!--
  Экран /campaigns/new: форма создания кампании (макет из ТЗ: Name · Geo · Offer · Create) плюс
  домен/группа/источник. Префикс кампаний показан перед именем и подставляется на сервере.
  После успеха сразу открывается редактор новой кампании. Кнопка выключена, пока запрос идёт.
  Все подписи — из texts/en.json, ошибки — по коду из API.
-->
<script>
  import { onMount } from 'svelte';
  import { t, errorText } from './i18n.js';
  import { getDictionaries, createCampaign } from './api.js';
  import { navigate } from './router.svelte.js';
  import OfferPicker from './OfferPicker.svelte';

  let dict = $state(null);
  let error = $state(null);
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
    if (!ready) return;
    busy = true;
    error = null;
    try {
      const created = await createCampaign({
        name,
        geo,
        offer_id: offer.id,
        domain_id: domainId,
        group_id: groupId,
        traffic_source_id: sourceId,
      });
      navigate(`/campaigns/${created.campaign.local_id}`, { fetchError: created.fetch_error });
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
      <OfferPicker bind:selected={offer} onactivity={() => (error = null)} />
    </div>
    <label>
      <span>{t('create.domain')}</span>
      <select bind:value={domainId}>
        {#each dict.domains as item (item.id)}
          <option value={item.id}>{t('create.option', item)}</option>
        {/each}
      </select>
    </label>
    <label>
      <span>{t('create.group')}</span>
      <select bind:value={groupId}>
        {#each dict.groups as item (item.id)}
          <option value={item.id}>{t('create.option', item)}</option>
        {/each}
      </select>
    </label>
    <label>
      <span>{t('create.traffic_source')}</span>
      <select bind:value={sourceId}>
        {#each dict.traffic_sources as item (item.id)}
          <option value={item.id}>{t('create.option', item)}</option>
        {/each}
      </select>
    </label>
    <button type="submit" class="primary" disabled={!ready}>
      {busy ? t('create.submitting') : t('create.submit')}
    </button>
  </form>
{/if}

{#if error}
  <p class="error">{errorText(error)}</p>
{/if}

<style>
  form { display: grid; gap: var(--space-3); max-width: 480px; }
  label, .field { display: grid; gap: var(--space-1); }
  .name-row { display: flex; gap: var(--space-2); align-items: center; }
  .name-row input { flex: 1; }
</style>
