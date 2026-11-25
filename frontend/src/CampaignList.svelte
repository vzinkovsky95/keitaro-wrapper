<!--
  Экран /campaigns: наши кампании (из нашей базы) и две кнопки — «Fetch campaigns from KT»
  (по нажатию показывает наши по префиксу кампании Keitaro, которых у нас ещё нет; клик по
  такой заводит её и сразу открывает в редакторе) и «+ New campaign». Имена в Keitaro могут
  повторяться, поэтому рядом всегда #id из Keitaro. По сигналу расширения список сам помечает
  кампании и показывает плашку «в Keitaro есть изменения».
-->
<script>
  import { onMount } from 'svelte';
  import { t, errorText } from './i18n.js';
  import { getCampaigns, getListState, fetchImportable, importCampaign } from './api.js';
  import { onSignal } from './events.js';
  import { link, navigate } from './router.svelte.js';

  let campaigns = $state(null);
  let importable = $state(null); // null — «Fetch campaigns from KT» ещё не нажимали
  let error = $state(null);
  let busy = $state(false);
  let listChanged = $state(false);

  // Только наша база: ни при открытии, ни по сигналу запросов в Keitaro нет.
  async function load() {
    try {
      const [list, state] = await Promise.all([getCampaigns(), getListState()]);
      campaigns = list;
      listChanged = state.changed_in_keitaro;
    } catch (e) {
      error = e;
    }
  }

  onMount(() => {
    load();
    return onSignal(load);
  });

  async function run(action) {
    busy = true;
    error = null;
    try {
      await action();
    } catch (e) {
      error = e;
    } finally {
      busy = false;
    }
  }

  const loadImportable = () =>
    run(async () => {
      importable = await fetchImportable();
      await load(); // плашка гаснет
    });

  const add = (ktCampaignId) =>
    run(async () => {
      const added = await importCampaign(ktCampaignId);
      navigate(`/campaigns/${added.campaign.local_id}`, { fetchError: added.fetch_error });
    });

  const when = (iso) => new Date(iso).toLocaleString();
</script>

<h2>{t('campaigns.title')}</h2>
<div class="bar">
  <button type="button" onclick={loadImportable} disabled={busy}>
    {t('campaigns.fetch_from_kt')}
  </button>
  <button type="button" class="primary" onclick={() => navigate('/campaigns/new')}>
    {t('campaigns.new')}
  </button>
  {#if busy}<span class="muted">{t('campaigns.loading')}</span>{/if}
</div>

{#if listChanged}
  <p class="notice-blue">{t('campaigns.changed_in_keitaro')}</p>
{/if}

{#if error}
  <p class="error">{errorText(error)}</p>
{/if}

{#if importable}
  <section>
    <h3>{t('campaigns.importable_title')}</h3>
    {#if importable.length === 0}
      <p class="muted">{t('campaigns.importable_empty')}</p>
    {:else}
      <ul>
        {#each importable as campaign (campaign.kt_campaign_id)}
          <li>
            <span>{campaign.name}</span>
            <span class="muted">{t('campaigns.kt_id', { id: campaign.kt_campaign_id })}</span>
            <button type="button" onclick={() => add(campaign.kt_campaign_id)} disabled={busy}>
              {t('campaigns.add')}
            </button>
          </li>
        {/each}
      </ul>
    {/if}
  </section>
{/if}

{#if campaigns === null}
  {#if !error}<p>{t('campaigns.loading')}</p>{/if}
{:else if campaigns.length === 0}
  <p class="empty muted">{t('campaigns.empty')}</p>
{:else}
  <ul>
    {#each campaigns as campaign (campaign.id)}
      <li>
        <a href={`/campaigns/${campaign.id}`} onclick={(e) => link(e, `/campaigns/${campaign.id}`)}>
          {campaign.name}
        </a>
        <span class="muted">{t('campaigns.kt_id', { id: campaign.kt_campaign_id })}</span>
        <small class="muted">
          {campaign.fetched_at
            ? t('campaigns.fetched', { time: when(campaign.fetched_at) })
            : t('campaigns.not_fetched')}
        </small>
        {#if campaign.changed_in_keitaro}
          <span class="badge-blue">{t('campaigns.saved_in_keitaro')}</span>
        {/if}
      </li>
    {/each}
  </ul>
{/if}

<style>
  .bar { display: flex; align-items: center; gap: var(--space-2); }
  ul { padding-left: var(--space-4); }
  li { margin: var(--space-2) 0; }
  li > * { margin-right: var(--space-2); }
  section { border-bottom: 1px solid var(--border); }
  .empty { border: 1px dashed var(--border); padding: var(--space-5); text-align: center; }
</style>
