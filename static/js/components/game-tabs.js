// Pestañas de la partida (barra inferior). En móvil/tableta se ve un panel cada vez y el
// hash de la URL (#chat, #heroe…) recuerda cuál. En escritorio el CSS muestra todos.
import { qs, qsa } from '../core/dom.js';
import { desktopQuery } from '../core/motion.js';

export function initGameTabs() {
  const nav = qs('[data-game-tabs]');
  const panels = qsa('[data-tab-panel]');
  if (!nav || !panels.length) return;

  const names = panels.map((p) => p.dataset.tabPanel);
  const navLinks = qsa('[data-tab-link]', nav);

  const show = (name, { focus = false } = {}) => {
    if (!names.includes(name)) name = names[0];
    panels.forEach((p) => p.classList.toggle('is-active', p.dataset.tabPanel === name));
    navLinks.forEach((a) => {
      if (a.dataset.tabLink === name) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    });
    if (!desktopQuery.matches) {
      window.scrollTo({ top: 0, behavior: 'instant' });
      if (focus) qs(`[data-tab-panel="${name}"] .page-title`)?.focus({ preventScroll: true });
    }
    document.dispatchEvent(new CustomEvent('game:tab', { detail: { name } }));
  };

  // Cualquier enlace a una pestaña (barra inferior, salud del mini héroe…)
  document.addEventListener('click', (event) => {
    const link = event.target.closest('[data-tab-link]');
    if (!link || desktopQuery.matches) return;
    event.preventDefault();
    const name = link.dataset.tabLink;
    history.replaceState(null, '', `#${name}`);
    show(name, { focus: true });
  });

  qsa('[data-tab-panel] .page-title').forEach((t) => t.setAttribute('tabindex', '-1'));
  window.addEventListener('hashchange', () => show(location.hash.slice(1)));
  show(location.hash.slice(1) || names[0]);
}
