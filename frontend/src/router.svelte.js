// Мини-маршрутизатор: адрес страницы — реактивное состояние. Бэкенд на любой прямой путь
// (например /campaigns/3) отдаёт index.html, а какой экран показать, решает фронт.
export const route = $state({ path: window.location.pathname });

window.addEventListener('popstate', () => {
  route.path = window.location.pathname;
});

export function navigate(path) {
  window.history.pushState({}, '', path);
  route.path = path;
}

// Обработчик клика для обычных ссылок: переход без перезагрузки страницы.
export function link(event, path) {
  event.preventDefault();
  navigate(path);
}
