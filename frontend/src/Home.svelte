<!-- Главная: форма создания кампании и список наших кампаний (из нашей таблицы). -->
<script>
  import CreateForm from './CreateForm.svelte';
  import CampaignList from './CampaignList.svelte';

  let version = $state(0); // после создания кампании список перечитывается
</script>

<CreateForm oncreated={() => version++} />
{#key version}
  <CampaignList />
{/key}
