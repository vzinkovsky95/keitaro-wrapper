<!-- Корень фронта: навигация и выбор экрана по адресу (список, создаватор, редактор). -->
<script>
  import { t } from './i18n.js';
  import { route, link } from './router.svelte.js';
  import CampaignList from './CampaignList.svelte';
  import CreateForm from './CreateForm.svelte';
  import Editor from './Editor.svelte';

  const NAV = [
    { path: '/campaigns', text: 'nav.campaigns' },
    { path: '/campaigns/new', text: 'nav.new_campaign' },
  ];

  const path = $derived(route.path.replace(/\/$/, ''));
  const editorMatch = $derived(path.match(/^\/campaigns\/(\d+)$/));
</script>

<main>
  <h1>{t('app.title')}</h1>
  <nav>
    {#each NAV as item, index (item.path)}
      {#if index > 0}<span class="muted">·</span>{/if}
      <a
        href={item.path}
        aria-current={path === item.path ? 'page' : undefined}
        onclick={(e) => link(e, item.path)}
      >
        {t(item.text)}
      </a>
    {/each}
  </nav>

  {#if editorMatch}
    {#key editorMatch[1]}
      <Editor campaignId={Number(editorMatch[1])} />
    {/key}
  {:else if path === '/campaigns/new'}
    <CreateForm />
  {:else}
    <CampaignList />
  {/if}
</main>

<style>
  main { margin: var(--space-5) auto; max-width: 760px; padding: 0 var(--space-4); }
  nav { display: flex; gap: var(--space-2); }
  [aria-current] { font-weight: 600; text-decoration: none; }
</style>
