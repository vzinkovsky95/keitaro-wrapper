<!-- Корень фронта: заголовок и форма создания кампании. Редактор появится с итерации 4. -->
<script>
  import { t } from './i18n.js';
  import CreateForm from './CreateForm.svelte';
</script>

<main>
  <h1>{t('app.title')}</h1>
  <CreateForm />
</main>

<style>
  main { font-family: system-ui, sans-serif; margin: 24px auto; max-width: 720px; padding: 0 16px; }
</style>
