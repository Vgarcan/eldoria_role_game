// Horas en la zona horaria del jugador (F8). El servidor las pinta en UTC, con «UTC» detrás por si
// no hay JS; aquí se cambian por la hora local, en el idioma de la página.
const FORMATS = {
  time: { hour: '2-digit', minute: '2-digit' },
  datetime: { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' },
};

export function initLocalTimes(root = document) {
  const lang = document.documentElement.lang || undefined;
  root.querySelectorAll('time[data-local-time]').forEach((element) => {
    const when = new Date(element.getAttribute('datetime'));
    if (Number.isNaN(when.getTime())) return;
    const format = FORMATS[element.dataset.localTime] || FORMATS.time;
    element.textContent = new Intl.DateTimeFormat(lang, format).format(when);
  });
}
