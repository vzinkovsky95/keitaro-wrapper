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

  let { stream, showAll, onchange } = $props();

  let busy = $state(false);
  let error = $state(null);
  let picked = $state(null);
  let pickerKey = $state(0);

  const locked = $derived(busy || stream.missing);
  const visibleOffers = $derived(stream.offers.filter((o) => o.active || showAll));
  const yellow = $derived(stream.color === 'yellow' || stream.color === 'orange');

  // Любое действие: выполнить, подставить новый вид потока, показать ошибку по коду.
  async function run(action) {
    busy = true;
    error = null;
    try {
      onchange(await action());
    } catch (e) {
      error = e;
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
    <small>{t('editor.stream_id', { id: stream.kt_stream_id })}</small>
    {#if stream.color === 'orange'}
      <span class="badge conflict">{t('editor.conflict')}</span>
    {:else if stream.color === 'blue'}
      <span class="badge blue-badge">{t('editor.changed_in_keitaro')}</span>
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
          <OfferPicker bind:selected={picked} />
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
        class="push"
        onclick={() => run(() => pushStream(stream.id))}
        disabled={locked || !stream.can_push}
      >
        {busy ? t('editor.pushing') : t('editor.push')}
      </button>
      {#if stream.push_error && (yellow || stream.changed_in_keitaro)}
        <span class="error">{errorText({ code: stream.push_error, details: {} })}</span>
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
  section { border: 1px solid #ccc; border-left-width: 6px; padding: 8px 12px; margin: 12px 0; background: #fff; }
  section.yellow { border-color: #c9a400; background: #fff8d6; }
  section.blue { border-color: #2f7fd8; background: #e6f1ff; }
  section.orange { border-color: #e07a1f; background: #ffe9d2; }
  section.missing { border-color: #999; background: #eee; color: #777; }
  header { display: flex; align-items: baseline; gap: 10px; }
  small, .muted { color: #666; }
  .badge.blue-badge { background: #2f7fd8; }
  .badge.conflict { background: #e07a1f; }
  .badge { background: #c9a400; color: #fff; padding: 1px 8px; border-radius: 10px; font-size: 12px; }
  ul { margin: 6px 0; padding: 0; }
  .add { display: flex; align-items: center; gap: 8px; margin-top: 8px; }
  .add :global(.picker) { flex: 1; }
  footer { display: flex; align-items: center; gap: 8px; margin-top: 10px; }
  .push { background: #bcd2f5; }
  .warning { color: #8a5a00; margin: 4px 0; }
  .error { color: #b00020; margin: 4px 0; }
  button { cursor: pointer; }
  button:disabled { cursor: not-allowed; opacity: 0.6; }
</style>
