<!--
  Карточка потока. Цвет рамки показывает состояние: жёлтый — есть неотправленное, синий — поток
  изменили в Keitaro (нужен Fetch), оранжевый — и то и другое (конфликт, Push заблокирован),
  серый — поток удалён в Keitaro. Поток без офферов показывается только именем. Кнопки Push/Cancel
  активны, пока поток жёлтый; сервер возвращает can_push и причину отказа (push_error).
-->
<script>
  import { t, errorText } from './i18n.js';
  import {
    addOffer, removeOffer, bringBack, setPin, pushStream, cancelStream, recalculateStream,
  } from './api.js';
  import OfferPicker from './OfferPicker.svelte';
  import OfferRow from './OfferRow.svelte';

  let { stream, showAll, onchange, onrefresh } = $props();

  let busy = $state(false);
  let error = $state(null);
  let picked = $state(null);
  let pickerKey = $state(0);

  const locked = $derived(busy || stream.missing);
  const visibleOffers = $derived(stream.offers.filter((o) => o.active || showAll));
  // Активные в этом потоке: в подсказках они помечены и не выбираются (убранные — можно).
  const activeIds = $derived(new Set(stream.offers.filter((o) => o.active).map((o) => o.offer_id)));
  const yellow = $derived(stream.color === 'yellow' || stream.color === 'orange');

  // Любое действие: выполнить, подставить новый вид потока, показать ошибку по коду.
  async function run(action) {
    busy = true;
    error = null;
    try {
      onchange(await action());
    } catch (e) {
      if (e.code === 'stream_changed_in_keitaro') {
        await onrefresh(); // сервер пометил поток: перечитываем, причина будет в самой карточке
      } else {
        error = e;
      }
    } finally {
      busy = false;
    }
  }

  async function add() {
    const offer = picked;
    await run(() => addOffer(stream.id, offer.id));
    if (!error) {
      picked = null;
      pickerKey++;
    }
  }
</script>

<section
  class:yellow={stream.color === 'yellow'}
  class:blue={stream.color === 'blue'}
  class:orange={stream.color === 'orange'}
  class:missing={stream.missing}
>
  <header>
    <strong>{stream.name}</strong>
    <small class="muted">{t('editor.stream_id', { id: stream.kt_stream_id })}</small>
    {#if stream.color === 'orange'}
      <span class="badge">{t('editor.conflict')}</span>
    {:else if stream.color === 'blue'}
      <span class="badge">{t('editor.changed_in_keitaro')}</span>
    {:else if yellow}
      <span class="badge">{t('editor.unpublished')}</span>
    {/if}
  </header>

  {#if stream.missing}
    <p class="muted">{t('editor.missing')}</p>
  {/if}

  {#if !stream.editable && !stream.missing}
    <p class="muted">{t('editor.no_offers')}</p>
  {:else}
    <ul>
      {#each visibleOffers as offer (offer.id)}
        <OfferRow
          {offer}
          disabled={locked}
          onremove={() => run(() => removeOffer(offer.id))}
          onbringback={() => run(() => bringBack(offer.id))}
          onpin={() => run(() => setPin(offer.id, !offer.pinned))}
          onshare={(value) => run(() => setPin(offer.id, true, value))}
          onerror={(code) => (error = { code, details: {} })}
        />
      {/each}
    </ul>

    {#each stream.warnings as warning}
      <p class="warning">{t(`editor.warning.${warning}`)}</p>
    {/each}

    {#if !locked || busy}
      <div class="add">
        <span>{t('editor.add_offer')}</span>
        {#key pickerKey}
          <OfferPicker bind:selected={picked} taken={activeIds} onactivity={() => (error = null)} />
        {/key}
        <button type="button" onclick={add} disabled={locked || picked === null}>
          {t('editor.add_button')}
        </button>
      </div>
    {/if}

    <footer>
      <button type="button" onclick={() => run(() => cancelStream(stream.id))} disabled={locked || !yellow}>
        {t('editor.cancel')}
      </button>
      <button
        type="button"
        class="primary"
        onclick={() => run(() => pushStream(stream.id))}
        disabled={locked || !stream.can_push}
      >
        {busy ? t('editor.pushing') : t('editor.push')}
      </button>
      {#if stream.push_error && (yellow || stream.changed_in_keitaro)}
        <span class="error">
          {errorText({ code: stream.push_error, details: {} })}
          {#if stream.color === 'orange'}{t('editor.draft_kept')}{/if}
        </span>
        {#if stream.push_error === 'shares_sum_not_100'}
          <button type="button" onclick={() => run(() => recalculateStream(stream.id))} disabled={locked}>
            {t('editor.recalculate')}
          </button>
        {/if}
      {/if}
    </footer>
  {/if}

  {#if error}
    <p class="error">{errorText(error)}</p>
  {/if}
</section>

<style>
  section {
    --state: var(--border);
    border: 1px solid var(--state);
    border-left-width: 6px;
    padding: var(--space-2) var(--space-3);
    margin: var(--space-3) 0;
  }
  section.yellow { --state: var(--yellow); background: var(--yellow-bg); }
  section.blue { --state: var(--blue); background: var(--blue-bg); }
  section.orange { --state: var(--orange); background: var(--orange-bg); }
  section.missing { --state: var(--text-faint); background: var(--bg-muted); color: var(--text-faint); }
  header { display: flex; align-items: baseline; gap: var(--space-2); }
  .badge {
    background: var(--state);
    color: var(--text-on-color);
    padding: 1px var(--space-2);
    border-radius: 10px;
    font-size: 12px;
  }
  ul { margin: var(--space-2) 0; padding: 0; }
  .add { display: flex; align-items: center; gap: var(--space-2); margin-top: var(--space-2); }
  .add :global(.picker) { flex: 1; }
  footer { display: flex; align-items: center; gap: var(--space-2); margin-top: var(--space-3); }
</style>
