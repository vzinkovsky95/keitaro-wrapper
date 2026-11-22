<!--
  Одна строка оффера в потоке: название (или «#id — no access»), превью, доля (клик — ввод
  вручную = закрепить), пин, Remove / Bring back. Убранный оффер серый, доля 0%.
  Строка сама ничего не считает: все действия уходят наверх, а новые цифры приходят с сервера.
-->
<script>
  import { t } from './i18n.js';

  let { offer, disabled, onremove, onbringback, onpin, onshare } = $props();

  let editing = $state(false);
  let draft = $state('');

  const label = $derived(offer.name ?? t('editor.no_access', { id: offer.offer_id }));

  function startEdit() {
    if (disabled || !offer.active) return;
    draft = String(offer.share);
    editing = true;
  }

  function commit() {
    editing = false;
    const value = Number(draft);
    if (draft.trim() !== '' && Number.isInteger(value) && value !== offer.share) onshare(value);
  }
</script>

<li class:removed={!offer.active} class:changed={offer.dirty}>
  <span class="name">{label}</span>
  {#if offer.preview_url}
    <a href={offer.preview_url} target="_blank" rel="noopener">{t('editor.preview')}</a>
  {/if}
  <span class="spacer"></span>

  {#if editing}
    <input
      type="number"
      min="0"
      max="100"
      bind:value={draft}
      onblur={commit}
      onkeydown={(e) => e.key === 'Enter' && commit()}
    />
  {:else}
    <button type="button" class="share" title={t('editor.share_title')} onclick={startEdit} {disabled}>
      {t('editor.share_value', { value: offer.share })}
    </button>
  {/if}

  {#if offer.active}
    <button type="button" class:on={offer.pinned} onclick={onpin} {disabled}>
      {offer.pinned ? t('editor.unpin') : t('editor.pin')}
    </button>
    <button type="button" onclick={onremove} {disabled}>{t('editor.remove')}</button>
  {:else}
    <em>{t('editor.removed')}</em>
    <button type="button" onclick={onbringback} {disabled}>{t('editor.bring_back')}</button>
  {/if}
</li>

<style>
  li { display: flex; align-items: center; gap: 8px; padding: 4px 0; list-style: none; }
  .name { overflow-wrap: anywhere; }
  .spacer { flex: 1; }
  .removed { color: #888; }
  .removed .name { text-decoration: line-through; }
  .changed .share { border-color: #c9a400; }
  .share { min-width: 52px; }
  .on { background: #dbe7ff; }
  input { width: 64px; }
  button { cursor: pointer; }
  button:disabled { cursor: not-allowed; }
</style>
