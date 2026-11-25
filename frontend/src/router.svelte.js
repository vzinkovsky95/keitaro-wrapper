// Мини-маршрутизатор: адрес страницы — реактивное состояние. Бэкенд на любой прямой путь
// (например /campaigns/3) отдаёт index.html, а какой экран показать, решает фронт.
//
// Экраны: /campaigns — список, /campaigns/new — создаватор, /campaigns/<id> — редактор.
// Любой другой адрес (и «/») ведёт на HOME — главную меняют правкой этой одной строки.
export const HOME = '/campaigns';

const SCREEN = /^\/campaigns(\/(new|\d+))?\/?$/;

function currentPath() {
  const path = window.location.pathname;
  if (SCREEN.test(path)) return path;
  window.history.replaceState({}, '', HOME);
  return HOME;
}

// flash — разовое сообщение следующему экрану (например, «первый Fetch не удался»).
export const route = $state({ path: currentPath(), flash: null });

window.addEventListener('popstate', () => {
  route.flash = null;
  route.path = currentPath();
});

export function navigate(path, flash = null) {
  window.history.pushState({}, '', path);
  route.flash = flash;
  route.path = path;
}

// Обработчик клика для обычных ссылок: переход без перезагрузки страницы.
export function link(event, path) {
  event.preventDefault();
  navigate(path);
}
