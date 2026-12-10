// Punto de entrada: solo inicializa módulos; la lógica vive en js/components/.
// Cada módulo comprueba si su marcado existe, así que es seguro llamarlos en todas las páginas.
import { onReady } from './core/dom.js';
import { desktopQuery } from './core/motion.js';
import { initNavToggle } from './components/nav-toggle.js';
import { initEmbers } from './components/embers.js';
import { initReveal } from './components/reveal.js';
import { initGameTabs } from './components/game-tabs.js';
import { initChatScroll, scrollChatToEnd } from './components/chat-scroll.js';
import { initSceneToggle } from './components/scene-toggle.js';
import { initTurnComposer } from './components/turn-composer.js';
import { initNarration } from './components/narration.js';
import { initSkillPoints } from './components/skill-points.js';
import { initRaceChoices } from './components/race-choices.js';
import { initAvatarPreview } from './components/avatar-preview.js';
import { initLocalTimes } from './components/local-times.js';
import { initZoneEditors } from './components/zone-editor.js';
import { initFormGuards } from './components/form-guard.js';
import { initItemForms } from './components/item-form.js';

// Si este módulo se ejecuta es que todos sus imports han cargado: el JS ha arrancado. La página
// quita `js` si no llega esta marca a tiempo (base.html, F5); aquí se vuelve a poner.
document.documentElement.classList.add('js', 'js-ready');

onReady(() => {
  initNavToggle();
  initEmbers();
  initReveal();
  initGameTabs();
  initChatScroll();
  initSceneToggle();
  initTurnComposer();
  initNarration();
  initSkillPoints();
  initRaceChoices();
  initAvatarPreview();
  initLocalTimes();
  initZoneEditors();
  initItemForms();
  initFormGuards(); // después de lo que cambia los formularios al cargar
});

// Tras un turno sin recarga los paneles son nuevos: se vuelven a enlazar.
document.addEventListener('game:updated', (event) => {
  initSceneToggle();
  initTurnComposer();
  initNarration(event.detail);
  initLocalTimes();
  const chat = document.querySelector('[data-tab-panel="chat"]');
  if (desktopQuery.matches || chat?.classList.contains('is-active')) scrollChatToEnd(true);
  if (desktopQuery.matches) document.querySelector('[data-composer-input]')?.focus({ preventScroll: true });
});
