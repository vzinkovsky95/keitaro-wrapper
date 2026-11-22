<!--
  Экран редактора кампании: Fetch streams from KT, View in KT, Show all offers и список потоков.
  Новые данные приходят с сервера после каждого действия; тут ничего не считается.
-->
<script>
  import { onMount } from 'svelte';
  import { t, errorText } from './i18n.js';
  import { getCampaign, checkCampaign, fetchStreams } from './api.js';
  import { link } from './router.svelte.js';
  import StreamCard from './StreamCard.svelte';

  let { campaignId } = $props();

  let data = $state(null);
  let error = $state(null);
  let busy = $state(false);
  let showAll = $state(false);
  let checking = $state(false);

  // Сначала быстро показываем сохранённое, потом контрольное чтение (один запрос к Keitaro):
  // потоки, изменённые в Keitaro, только помечаются — подтягивает их кнопка Fetch.
  onMount(async () => {
    try {
      data = await getCampaign(campaignId);
    } catch (e) {
      error = e;
      return;
    }
    checking = true;
    try {
      data = await checkCampaign(campaignId);
    } catch (e) {
      error = e;
    } finally {
      checking = false;
    }
  });

  async function fetchFromKeitaro() {
    busy = true;
    error = null;
    try {
      data = await fetchStreams(campaignId);
    } catch (e) {
      error = e;
    } finally {
      busy = false;
    }
  }

  // Действие над потоком вернуло его новый вид — заменяем поток в списке.
  function replaceStream(stream) {
    data.streams = data.streams.map((s) => (s.id === stream.id ? stream : s));
  }
</script>

<p><a href="/" onclick={(e) => link(e, '/')}>{t('editor.back')}</a></p>

{#if data}
  <h2>{data.campaign.name}</h2>
  <div class="bar">
    <button type="button" onclick={fetchFromKeitaro} disabled={busy}>
      {busy ? t('editor.fetching') : t('editor.fetch')}
    </button>
    <a href={data.campaign.admin_url} target="_blank" rel="noopener">{t('editor.view_in_kt')}</a>
    <label>
      <input type="checkbox" bind:checked={showAll} />
      {showAll ? t('editor.hide_removed') : t('editor.show_all')}
    </label>
    <small>{t('editor.fetched_at', { time: new Date(data.campaign.fetched_at).toLocaleString() })}</small>
    {#if checking}<small>{t('editor.checking')}</small>{/if}
  </div>

  {#if data.streams.length === 0}
    <p>{t('editor.no_streams')}</p>
  {/if}
  {#each data.streams as stream (stream.id)}
    <StreamCard {stream} {showAll} onchange={replaceStream} />
  {/each}
{/if}

{#if error}
  <p class="error">{errorText(error)}</p>
{/if}

<style>
  .bar { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
  small { color: #666; }
  .error { color: #b00020; }
  button { cursor: pointer; }
</style>
