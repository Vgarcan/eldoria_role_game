// Turnos sin recargar la página: se envía el formulario con fetch, se pide al servidor la
// pantalla ya actualizada (la misma que vería tras recargar) y se sustituye el contenido de
// cada panel. Si algo falla, quien llama recurre al envío normal del formulario, que es
// idempotente (mismo request_id), así que nunca se duplica un turno.
//
// También hay peticiones en segundo plano (pedir la narración, consultar si ya llegó). Para
// que una pantalla antigua no pise a una más nueva, cada petición lleva un número de orden y
// solo se aplica si es posterior a la última aplicada. Las de segundo plano, además, no se
// aplican mientras el jugador espera la respuesta de su propia acción, y conservan lo que
// esté escribiendo en el cuadro de acción.
import { qs, qsa } from '../core/dom.js';

let started = 0; // peticiones iniciadas
let applied = 0; // orden de la última pantalla aplicada
let waiting = 0; // acciones del jugador sin respuesta todavía

async function fetchGame(url, init, background) {
  const order = ++started;
  if (!background) waiting += 1;
  try {
    const response = await fetch(url, {
      ...init,
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'fetch' },
    });
    const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
    // Sesión caducada, CSRF caducado, 5xx…: no hay pantalla de partida que pintar.
    if (new URL(response.url).pathname !== location.pathname || !doc.querySelector('[data-game]')) {
      throw new Error('unexpected response');
    }
    if (order < applied || (background && waiting)) return false;
    applied = order;
    applyGame(doc, background);
    return true;
  } finally {
    if (!background) waiting -= 1;
  }
}

// Envía un formulario. Devuelve si la pantalla recibida se ha aplicado.
export function sendTurn(form, { background = false } = {}) {
  return fetchGame(form.action, { method: 'POST', body: new FormData(form) }, background);
}

// Vuelve a pedir la pantalla de la partida (consulta en segundo plano).
export function refreshGame() {
  return fetchGame(location.pathname, { method: 'GET' }, true);
}

function draftOf(input) {
  if (!input) return null;
  return {
    value: input.value,
    focused: document.activeElement === input,
    start: input.selectionStart,
    end: input.selectionEnd,
  };
}

function restoreDraft(draft) {
  const input = qs('[data-composer-input]');
  if (!draft || !input) return;
  input.value = draft.value;
  if (draft.focused) {
    input.focus({ preventScroll: true });
    input.setSelectionRange(draft.start, draft.end);
  }
}

function applyGame(doc, keepDraft) {
  const draft = keepDraft ? draftOf(qs('[data-composer-input]')) : null;
  qsa('[data-tab-panel]').forEach((panel) => {
    const fresh = qs(`[data-tab-panel="${panel.dataset.tabPanel}"]`, doc);
    if (!fresh) return;
    panel.innerHTML = fresh.innerHTML;
    qs('.page-title', panel)?.setAttribute('tabindex', '-1');
  });
  restoreDraft(draft);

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
  document.dispatchEvent(new CustomEvent('game:updated', { detail: { background: keepDraft } }));
}
