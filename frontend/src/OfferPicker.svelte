<!--
  Выбор оффера: поле с автокомплитом. Набор ищет по названию/id (список от /api/offers).
  Точный id проверяется (/api/offers/{id}) только по явному действию: Enter здесь или кнопка
  Add/Create у родителя — для этого введённые цифры сразу считаются выбором, а проверяет их
  сервер при добавлении. Опоздавший ответ на старый ввод отбрасывается, новый поиск и выбор
  из подсказки убирают прежнюю ошибку. taken — офферы, уже активные в потоке: их не выбрать.
  Результат отдаётся наружу через selected: { id, name } (name = null, пока введён только id) или null.
-->
<script>
  import { onDestroy } from 'svelte';
  import { t, errorText } from './i18n.js';
  import { searchOffers, checkOffer } from './api.js';

  const SEARCH_DELAY_MS = 300; // пауза набора, после которой идёт поиск

  let { selected = $bindable(null), taken = new Set(), onactivity = () => {} } = $props();

  let query = $state('');
  let options = $state([]);
  let problem = $state(null);
  let timer;
  let latest = 0; // номер последнего действия: ответы на более ранние не применяются

  const isId = (text) => /^\d+$/.test(text) && Number(text) > 0;

  // Начало нового действия: отменяет отложенный поиск, обесценивает старые ответы и ошибку.
  function begin() {
    clearTimeout(timer);
    problem = null;
    onactivity();
    return ++latest;
  }

  onDestroy(() => clearTimeout(timer));

  function onInput() {
    const mine = begin();
    const q = query.trim();
    selected = isId(q) && !taken.has(Number(q)) ? { id: Number(q), name: null } : null;
    if (!q) {
      options = [];
      return;
    }
    timer = setTimeout(() => search(q, mine), SEARCH_DELAY_MS);
  }

  async function search(q, mine) {
    try {
      const found = await searchOffers(q);
      if (mine === latest) options = found;
    } catch (error) {
      if (mine === latest) problem = error;
    }
  }

  function pick(offer) {
    begin();
    selected = offer;
    query = offer.name;
    options = [];
  }

  async function checkId(id) {
    const mine = begin();
    if (taken.has(id)) {
      selected = null;
      problem = { code: 'offer_already_active', details: {} };
      return;
    }
    try {
      const offer = await checkOffer(id);
      if (mine === latest) pick({ id: offer.id, name: offer.name });
    } catch (error) {
      if (mine !== latest) return;
      selected = null;
      options = [];
      problem = error;
    }
  }

  function onKey(event) {
    if (event.key !== 'Enter') return;
    event.preventDefault(); // Enter в поле оффера не отправляет форму
    const q = query.trim();
    if (!isId(q)) return;
    const exact = options.find((o) => o.id === Number(q) && !taken.has(o.id));
    if (exact) pick(exact);
    else checkId(Number(q));
  }
</script>

<div class="picker">
  <input
    type="text"
    bind:value={query}
    oninput={onInput}
    onkeydown={onKey}
    placeholder={t('create.offer_placeholder')}
    autocomplete="off"
  />
  {#if options.length > 0}
    <ul>
      {#each options as offer (offer.id)}
        <li>
          <button type="button" class="plain" onclick={() => pick(offer)} disabled={taken.has(offer.id)}>
            {offer.name}
            {#if taken.has(offer.id)}<em>{t('editor.already_in_stream')}</em>{/if}
          </button>
        </li>
      {/each}
    </ul>
  {/if}
  {#if problem}
    <p class="error">{errorText(problem)}</p>
  {/if}
</div>

<style>
  .picker { position: relative; }
  input { width: 100%; box-sizing: border-box; }
  ul {
    position: absolute;
    left: 0;
    right: 0;
    max-height: 280px;
    overflow-y: auto;
    margin: 0;
    padding: 0;
    list-style: none;
    background: var(--bg);
    border: 1px solid var(--border);
    z-index: 1;
  }
</style>
