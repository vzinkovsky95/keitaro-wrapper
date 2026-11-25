// Поток событий обёртки (SSE, /api/events): «пришёл сигнал расширения». Экран по событию
// перечитывает своё состояние из нашей базы. Обработчик получает событие, а при каждом
// (пере)подключении — null: пока связи не было, сигналы могли пройти мимо.
// Возвращает функцию отписки.
const REOPEN_MS = 3000;

export function onSignal(handler) {
  let source;
  let timer;

  function open() {
    source = new EventSource('/api/events');
    source.onopen = () => handler(null);
    source.onmessage = (message) => handler(JSON.parse(message.data));
    source.onerror = () => {
      // обрыв связи браузер чинит сам; а после ответа с ошибкой закрывает поток насовсем
      if (source.readyState === EventSource.CLOSED) timer = setTimeout(open, REOPEN_MS);
    };
  }

  open();
  return () => {
    clearTimeout(timer);
    source.close();
  };
}
