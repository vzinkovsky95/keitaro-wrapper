<!-- Список наших кампаний с переходом в редактор. -->
<script>
  import { onMount } from 'svelte';
  import { t, errorText } from './i18n.js';
  import { getCampaigns } from './api.js';
  import { link } from './router.svelte.js';

  let campaigns = $state(null);
  let error = $state(null);

  onMount(async () => {
    try {
      campaigns = await getCampaigns();
    } catch (e) {
      error = e;
    }
  });

  const when = (iso) => new Date(iso).toLocaleString();
</script>

<h2>{t('campaigns.title')}</h2>
{#if error}
  <p class="error">{errorText(error)}</p>
{:else if campaigns === null}
  <p>{t('campaigns.loading')}</p>
{:else if campaigns.length === 0}
  <p>{t('campaigns.empty')}</p>
{:else}
  <ul>
    {#each campaigns as campaign (campaign.id)}
      <li>
        <a href={`/campaigns/${campaign.id}`} onclick={(e) => link(e, `/campaigns/${campaign.id}`)}>
          {campaign.name}
        </a>
        <small>{t('campaigns.fetched', { time: when(campaign.fetched_at) })}</small>
      </li>
    {/each}
  </ul>
{/if}

<style>
  ul { padding-left: 18px; }
  li { margin: 6px 0; }
  small { color: #666; margin-left: 8px; }
  .error { color: #b00020; }
</style>
