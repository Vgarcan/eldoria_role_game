// Turnos sin recargar la página: se envía el formulario con fetch, se pide al servidor la
// pantalla ya actualizada (la misma que vería tras recargar) y se sustituye el contenido de
// cada panel. Si algo falla, quien llama recurre al envío normal del formulario, que es
// idempotente (mismo request_id), así que nunca se duplica un turno.
import { qs, qsa } from '../core/dom.js';

export async function sendTurn(form) {
  const response = await fetch(form.action, {
    method: 'POST',
    body: new FormData(form),
    credentials: 'same-origin',
    headers: { 'X-Requested-With': 'fetch' },
  });
  const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
  // Sesión caducada, CSRF caducado, 5xx…: no hay pantalla de partida que pintar.
  if (new URL(response.url).pathname !== location.pathname || !doc.querySelector('[data-game]')) {
    throw new Error('unexpected response');
  }
  applyGame(doc);
}

function applyGame(doc) {
  qsa('[data-tab-panel]').forEach((panel) => {
    const fresh = qs(`[data-tab-panel="${panel.dataset.tabPanel}"]`, doc);
    if (!fresh) return;
    panel.innerHTML = fresh.innerHTML;
    qs('.page-title', panel)?.setAttribute('tabindex', '-1');
  });

  // Barra inferior: se renueva (puntos de aviso) conservando la pestaña actual.
  const nav = qs('[data-game-tabs]');
  const freshNav = qs('[data-game-tabs]', doc);
  if (nav && freshNav) {
    const current = qs('[aria-current="page"]', nav)?.dataset.tabLink;
    nav.innerHTML = freshNav.innerHTML;
    qsa('[data-tab-link]', nav).forEach((a) => {
      if (a.dataset.tabLink === current) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    });
  }
  // Los paneles se sustituyen en bloque y eso no se anuncia: se lee el aviso (si lo hay) o
  // la última entrada del chat.
  const announce = qs('[data-live-announce]');
  const said = qs('[data-tab-panel="chat"] .messages') || qsa('[data-chat-log] .bubble__text').pop();
  if (announce && said) announce.textContent = (said.innerText || said.textContent).replace(/\s+/g, ' ').trim();
  document.dispatchEvent(new CustomEvent('game:updated'));
}
