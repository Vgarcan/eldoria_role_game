// Narración en segundo plano: el turno vuelve en cuanto las reglas lo resuelven y la página
// pide su narración aparte (así ninguna petición espera dos llamadas al modelo). Si otra
// petición ya la está pidiendo (otra pestaña, una recarga), consulta cada pocos segundos
// hasta que llega. Si la narración falla, el propio turno ofrece «Reintentar narración».
import { qs } from '../core/dom.js';
import { refreshGame, sendTurn } from './game-live.js';

const POLL_MS = 2500;
const MAX_TRIES = 40; // unos 100 s: más que lo que puede durar una narración
const inflight = new Set();
let tries = 0;
let timer = null;

function pollLater() {
  clearTimeout(timer);
  timer = setTimeout(() => refreshGame().catch(retryLater), POLL_MS);
}

// Sin red, sesión caducada, error del servidor…: cada fallo cuenta como un intento, para no
// insistir para siempre. Al recargar la página se vuelve a empezar.
function retryLater() {
  if (tries >= MAX_TRIES) return;
  tries += 1;
  pollLater();
}

// `background`: la pantalla llega de una consulta, no de una acción del jugador (que reinicia
// la cuenta de intentos).
export function initNarration({ background = false } = {}) {
  clearTimeout(timer);
  if (!background) tries = 0;
  const queued = qs('[data-auto-narrate]');
  const running = qs('[data-narration-running]');
  if (!queued && !running) {
    tries = 0;
    return;
  }
  if (tries >= MAX_TRIES) return; // se deja de insistir; al recargar se vuelve a empezar
  tries += 1;
  if (!queued) {
    pollLater();
    return;
  }
  const url = queued.action;
  if (inflight.has(url)) return; // ya pedida: su respuesta (o la siguiente consulta) la mostrará
  inflight.add(url);
  // Si su pantalla no se aplica (había otra más nueva), esa otra ya ha vuelto a llamar aquí.
  sendTurn(queued, { background: true })
    .catch(pollLater)
    .finally(() => inflight.delete(url));
}
