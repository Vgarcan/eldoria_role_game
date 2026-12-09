// Plegar/desplegar la escena del chat. La preferencia se guarda en el navegador y se
// aplica antes de pintar (script en línea de base.html), así que no hay salto al cargar.
import { qs } from '../core/dom.js';
import { scrollChatToEnd } from './chat-scroll.js';
import { t } from '../core/i18n.js';

const KEY = 'eldoria:scene';
const root = document.documentElement;

function remember(folded) {
  try {
    if (folded) localStorage.setItem(KEY, 'folded'); else localStorage.removeItem(KEY);
  } catch { /* modo privado: sin memoria, sin problema */ }
}

export function initSceneToggle() {
  const button = qs('[data-scene-toggle]');
  if (!button) return;

  const sync = () => {
    const folded = root.classList.contains('scene-folded');
    button.setAttribute('aria-expanded', String(!folded));
    button.setAttribute('aria-label', t(folded ? 'unfoldScene' : 'foldScene'));
  };

  button.addEventListener('click', () => {
    const folded = root.classList.toggle('scene-folded');
    remember(folded);
    sync();
    // El chat cambia de alto: que el último mensaje siga a la vista.
    window.setTimeout(() => scrollChatToEnd(true), 300);
  });
  sync();
}
