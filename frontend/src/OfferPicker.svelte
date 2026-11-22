<!--
  Выбор оффера: поле с автокомплитом. Можно искать по названию/id (список от /api/offers)
  или ввести точный id — тогда он проверяется через /api/offers/{id}: если оффер скрыт от
  роли или не существует, показываем ошибку по коду. Оффер без названия — штатный случай.
  Результат выбора отдаётся наружу через selected: { id, name|null } или null.
-->
<script>
  import { t, errorText } from './i18n.js';
  import { searchOffers, checkOffer } from './api.js';

  let { selected = $bindable(null) } = $props();

  let query = $state('');
  let options = $state([]);
  let problem = $state(null);
  let timer;

  const label = (offer) => offer.name ?? t('create.offer_no_name', { id: offer.id });

  function onInput() {
    selected = null;
    problem = null;
    clearTimeout(timer);
    timer = setTimeout(run, 300);
  }

  async function run() {
    const q = query.trim();
    if (!q) {
      options = [];
      return;
    }
    try {
      options = await searchOffers(q);
      if (/^\d+$/.test(q) && !options.some((o) => String(o.id) === q)) {
        const offer = await checkOffer(Number(q));
        options = [...options, { id: offer.id, name: offer.name }];
      }
    } catch (error) {
      problem = error;
    }
  }

  function pick(offer) {
    selected = offer;
    query = label(offer);
    options = [];
  }
</script>

<div class="picker">
  <input
    type="text"
    bind:value={query}
    oninput={onInput}
    placeholder={t('create.offer_placeholder')}
    autocomplete="off"
  />
  {#if options.length > 0}
    <ul>
      {#each options as offer (offer.id)}
        <li><button type="button" onclick={() => pick(offer)}>{label(offer)}</button></li>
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
  ul { position: absolute; left: 0; right: 0; margin: 0; padding: 0; list-style: none;
       background: #fff; border: 1px solid #ccc; z-index: 1; }
  li button { width: 100%; text-align: left; padding: 6px 8px; border: 0; background: none; cursor: pointer; }
  li button:hover { background: #eef; }
  .error { color: #b00020; margin: 4px 0 0; }
</style>
