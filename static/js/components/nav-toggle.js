// Menú de navegación desplegable en móvil.
import { qs } from '../core/dom.js';

export function initNavToggle() {
  const button = qs('[data-nav-toggle]');
  const menu = qs('[data-nav-menu]');
  if (!button || !menu) return;

  const setOpen = (open) => {
    menu.classList.toggle('is-open', open);
    button.setAttribute('aria-expanded', String(open));
    const use = button.querySelector('use');
    if (use) use.setAttribute('href', open ? '#i-close' : '#i-menu');
  };

  button.addEventListener('click', () => setOpen(button.getAttribute('aria-expanded') !== 'true'));

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') setOpen(false);
  });
  document.addEventListener('click', (event) => {
    if (!menu.contains(event.target) && !button.contains(event.target)) setOpen(false);
  });
}
