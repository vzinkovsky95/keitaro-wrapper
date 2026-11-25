// Окошко по значку (и страница настроек): статус связи, настройки, последние сигналы, точный
// JSON последней отправки и что расширение видит. Тексты — texts.json.
// Окошко закрывается, как только теряет фокус, поэтому введённое сохраняется черновиком сразу
// при вводе; применяет его кнопка Save.
import { DEFAULT_SETTINGS, isComplete, originOf, permissionOrigins } from './settings.js';
import { STATUS } from './sender.js';

const texts = await (await fetch('texts.json')).json();
const t = (key) => key.split('.').reduce((node, part) => node?.[part], texts) ?? key;
const byId = (id) => document.getElementById(id);
const form = byId('settings');

for (const node of document.querySelectorAll('[data-text]')) node.textContent = t(node.dataset.text);
for (const node of document.querySelectorAll('[data-placeholder]')) {
  node.placeholder = t(node.dataset.placeholder);
}

function say(element, key, kind = '') {
  element.textContent = t(key);
  element.className = kind;
}

async function render() {
  const { settings = DEFAULT_SETTINGS, status, log = [], lastSent } = await chrome.storage.local.get([
    'settings', 'status', 'log', 'lastSent',
  ]);

  if (!isComplete(settings)) say(byId('status'), 'status.not_configured', 'bad');
  else if (!(await chrome.permissions.contains({ origins: permissionOrigins(settings) }))) {
    say(byId('status'), 'status.no_access', 'bad');
  } else if (!status) say(byId('status'), 'status.none');
  else say(byId('status'), `status.${status}`, status === STATUS.OK ? 'ok' : 'bad');

  byId('log-empty').hidden = log.length > 0;
  byId('log').hidden = log.length === 0;
  byId('log').tBodies[0].replaceChildren(
    ...log.map((entry) => {
      const row = document.createElement('tr');
      for (const value of [
        new Date(entry.time).toLocaleTimeString(),
        entry.campaign_id ?? t('log.list'),
        entry.stream_id ?? t('log.none'),
        t(entry.status === STATUS.OK ? 'log.yes' : 'log.no'),
      ]) {
        row.insertCell().textContent = value;
      }
      return row;
    }),
  );
  byId('last-sent').textContent = lastSent ?? t('last_sent.empty');
}

const typed = () => Object.fromEntries(new FormData(form));

form.addEventListener('input', () => {
  chrome.storage.local.set({ draft: typed() });
});

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const settings = typed();
  settings.token = settings.token.trim();
  if (!originOf(settings.tracker) || !originOf(settings.wrapper)) {
    say(byId('message'), 'settings.bad_address', 'bad');
    return;
  }
  // До первого await: запрос доступа браузер разрешает только прямо из клика. Сохраняем тоже
  // сразу — Firefox может закрыть окошко, пока показывает вопрос о доступе.
  const saved = chrome.storage.local.set({ settings });
  chrome.storage.local.remove('draft');
  const asked = chrome.permissions.request({ origins: permissionOrigins(settings) });
  await saved;
  const granted = await asked;
  say(byId('message'), granted ? 'settings.saved' : 'settings.denied', granted ? 'ok' : 'bad');
  render();
});

const { settings = DEFAULT_SETTINGS, draft } = await chrome.storage.local.get(['settings', 'draft']);
for (const [name, value] of Object.entries(draft ?? settings)) form.elements[name].value = value;

// Ссылка нужна только в окошке: во вкладке getCurrent() возвращает саму вкладку.
const openInTab = byId('open-in-tab');
openInTab.hidden = Boolean(await chrome.tabs.getCurrent());
openInTab.addEventListener('click', (event) => {
  event.preventDefault();
  chrome.runtime.openOptionsPage();
});
chrome.storage.onChanged.addListener(render);
render();
