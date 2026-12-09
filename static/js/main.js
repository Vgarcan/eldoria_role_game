// Punto de entrada: solo inicializa módulos; la lógica vive en js/components/.
// Cada módulo comprueba si su marcado existe, así que es seguro llamarlos en todas las páginas.
import { onReady } from './core/dom.js';
import { initNavToggle } from './components/nav-toggle.js';
import { initEmbers } from './components/embers.js';
import { initReveal } from './components/reveal.js';
import { initGameTabs } from './components/game-tabs.js';
import { initChatScroll } from './components/chat-scroll.js';
import { initSceneToggle } from './components/scene-toggle.js';
import { initTurnComposer } from './components/turn-composer.js';
import { initSkillPoints } from './components/skill-points.js';
import { initRaceChoices } from './components/race-choices.js';

onReady(() => {
  initNavToggle();
  initEmbers();
  initReveal();
  initGameTabs();
  initChatScroll();
  initSceneToggle();
  initTurnComposer();
  initSkillPoints();
  initRaceChoices();
});
