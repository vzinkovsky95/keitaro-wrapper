<!--
  Экран /campaigns/<id>: Fetch streams from KT, View in KT, Hide removed offers и список потоков.
  Открытие читает только нашу базу — в Keitaro без нажатия ничего не уходит. Новые данные
  приходят с сервера после каждого действия и по сигналу расширения (тогда перечитывается наша
  база, и потоки синеют без перезагрузки); тут ничего не считается.
-->
<script>
  import { onMount } from 'svelte';
  import { t, errorText } from './i18n.js';
  import { getCampaign, fetchStreams } from './api.js';
  import { route } from './router.svelte.js';
  import { onSignal } from './events.js';
  import StreamCard from './StreamCard.svelte';

  let { campaignId } = $props();

  let data = $state(null);
  let error = $state(null);
  let busy = $state(false);
  let showAll = $state(true); // убранные офферы видны серыми, кнопка лишь прячет их
  let firstFetchError = $state(route.flash?.fetchError ?? null);
  // Потоки, у которых последний Fetch сбросил черновик: плашка до следующего Fetch или действия.
  let discarded = $state([]);

  // Номер изменения экрана: чтение, начатое раньше действия, не должно затереть его результат.
  let version = 0;

  async function load() {
    const mine = ++version;
    try {
      const loaded = await getCampaign(campaignId);
      if (mine === version) data = loaded;
    } catch (e) {
      error = e;
    }
  }

  onMount(() => {
    load();
    return onSignal((event) => {
      if (event === null || event.campaign_id === campaignId) load();
    });
  });

  async function fetchFromKeitaro() {
    busy = true;
    error = null;
    try {
      const fetched = await fetchStreams(campaignId);
      discarded = fetched.discarded_streams;
      data = fetched;
      version++;
      firstFetchError = null;
    } catch (e) {
      error = e;
    } finally {
      busy = false;
    }
  }

  // Действие над потоком вернуло его новый вид — заменяем поток в списке.
  function replaceStream(stream) {
    version++;
    discarded = discarded.filter((id) => id !== stream.id);
    data.streams = data.streams.map((s) => (s.id === stream.id ? stream : s));
  }
</script>

{#if data}
  <h2>{data.campaign.name}</h2>
  <div class="bar">
    <button type="button" onclick={fetchFromKeitaro} disabled={busy}>
      {busy ? t('editor.fetching') : t('editor.fetch')}
    </button>
    <a href={data.campaign.admin_url} target="_blank" rel="noopener">{t('editor.view_in_kt')}</a>
    <button type="button" onclick={() => (showAll = !showAll)}>
      {showAll ? t('editor.hide_removed') : t('editor.show_all')}
    </button>
    <small class="muted">
      {data.campaign.fetched_at
        ? t('editor.fetched_at', { time: new Date(data.campaign.fetched_at).toLocaleString() })
        : t('editor.not_fetched')}
    </small>
  </div>

  {#if data.campaign.changed_as_a_whole}
    <p class="notice-blue">{t('editor.saved_hint')}</p>
  {/if}

  {#if firstFetchError}
    <p class="warning">
      {t('editor.first_fetch_failed', {
        reason: errorText({ code: firstFetchError, details: {} }),
      })}
    </p>
  {/if}

  {#if data.streams.length === 0}
    <p>{data.campaign.fetched_at ? t('editor.empty_in_keitaro') : t('editor.no_streams')}</p>
  {/if}
  {#each data.streams as stream (stream.id)}
    <StreamCard
      {stream}
      {showAll}
      announced={data.campaign.changed_as_a_whole}
      discarded={discarded.includes(stream.id)}
      onchange={replaceStream}
      onrefresh={load}
    />
  {/each}
{/if}

{#if error}
  <p class="error">{errorText(error)}</p>
{/if}

<style>
  .bar { display: flex; align-items: center; gap: var(--space-3); flex-wrap: wrap; }
</style>
