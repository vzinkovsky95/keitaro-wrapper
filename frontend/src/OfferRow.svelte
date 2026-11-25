<!--
  Одна строка оффера в потоке: название (или «#id — name unavailable»), превью, доля, пин,
  Remove / Bring back. Убранный оффер серый, доля 0%.
  Ручной ввод доли (клик по проценту) применяется ТОЛЬКО явно: кнопкой «Apply», Enter или Pin
  (всё это закрепляет введённое). Клик мимо закрывает поле без изменений, Esc отменяет.
  Строка сама ничего не считает: все действия уходят наверх, а новые цифры приходят с сервера.
-->
<script>
  import { t } from './i18n.js';
  import { parseShare } from './share.js';

  let { offer, disabled, onremove, onbringback, onpin, onshare, onerror } = $props();

  let editing = $state(false);
  let draft = $state('');

  const label = $derived(offer.name ?? t('editor.name_unavailable', { id: offer.offer_id }));

  function startEdit() {
    if (disabled || !offer.active) return;
    draft = String(offer.share);
    editing = true;
  }

  function apply() {
    const parsed = parseShare(draft);
    editing = false;
    if (parsed.error) onerror(parsed.error);
    else if (!parsed.empty) onshare(parsed.share);
  }

  function onKey(event) {
    if (event.key === 'Enter') apply();
    if (event.key === 'Escape') editing = false;
  }

  // Фокус ушёл из поля и его кнопки — закрываем без изменений.
  function onFocusOut(event) {
    if (!event.currentTarget.contains(event.relatedTarget)) editing = false;
  }

  // Нажатие мыши на «Apply» и «Pin» не должно забирать фокус из поля раньше самого клика.
  const keepFocus = (event) => event.preventDefault();

  function focusAndSelect(node) {
    node.focus();
    node.select();
  }
</script>

<li class:removed={!offer.active} class:changed={offer.dirty}>
  <span class="name">{label}</span>
  {#if offer.preview_url}
    <a href={offer.preview_url} target="_blank" rel="noopener">{t('editor.preview')}</a>
  {/if}
  <span class="spacer"></span>

  <!-- ширина постоянная: закрытие поля не сдвигает кнопки справа из-под курсора -->
  <span class="share-cell">
    {#if editing}
      <!-- focusout слушаем только у поля с кнопкой: удаление кнопки-процента тоже даёт это событие -->
      <span class="share-edit" onfocusout={onFocusOut}>
        <input
          type="text"
          inputmode="numeric"
          aria-label={t('editor.share_title')}
          bind:value={draft}
          onkeydown={onKey}
          use:focusAndSelect
        />
        <button type="button" onmousedown={keepFocus} onclick={apply} {disabled}>
          {t('editor.apply')}
        </button>
      </span>
    {:else}
      <button type="button" class="share" title={t('editor.share_title')} onclick={startEdit} {disabled}>
        {t('editor.share_value', { value: offer.share })}
      </button>
    {/if}
  </span>

  {#if offer.active}
    <button
      type="button"
      class:on={offer.pinned}
      onmousedown={editing ? keepFocus : undefined}
      onclick={() => (editing ? apply() : onpin())}
      {disabled}
    >
      {offer.pinned && !editing ? t('editor.unpin') : t('editor.pin')}
    </button>
    <button type="button" onclick={onremove} {disabled}>{t('editor.remove')}</button>
  {:else}
    <em>{t('editor.removed')}</em>
    <button type="button" onclick={onbringback} {disabled}>{t('editor.bring_back')}</button>
  {/if}
</li>

<style>
  li { display: flex; align-items: center; gap: var(--space-2); padding: var(--space-1) 0; list-style: none; }
  .name { overflow-wrap: anywhere; }
  .spacer { flex: 1; }
  /* серыми делаем сам оффер, но не кнопку «Bring back»: она не должна выглядеть выключенной */
  .removed .name, .removed .share, .removed em { color: var(--text-faint); }
  .removed .name { text-decoration: line-through; }
  .changed .share { border-color: var(--yellow); }
  .share-edit { display: flex; gap: var(--space-1); }
  .share-cell { display: flex; justify-content: flex-end; width: 148px; flex: none; }
  input { width: 48px; }
</style>
