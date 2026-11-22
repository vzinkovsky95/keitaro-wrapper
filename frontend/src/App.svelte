<!-- Корень фронта: выбирает экран по адресу — главная (создание + список) или редактор кампании. -->
<script>
  import { t } from './i18n.js';
  import { route } from './router.svelte.js';
  import Home from './Home.svelte';
  import Editor from './Editor.svelte';

  const editorMatch = $derived(route.path.match(/^\/campaigns\/(\d+)\/?$/));
</script>

<main>
  <h1>{t('app.title')}</h1>
  {#if editorMatch}
    {#key editorMatch[1]}
      <Editor campaignId={Number(editorMatch[1])} />
    {/key}
  {:else}
    <Home />
  {/if}
</main>

<style>
  main { font-family: system-ui, sans-serif; margin: 24px auto; max-width: 760px; padding: 0 16px; }
</style>
