// Aparición suave de bloques .reveal al entrar en pantalla.
import { qsa } from '../core/dom.js';

export function initReveal() {
  const items = qsa('.reveal');
  if (!items.length) return;
  if (!('IntersectionObserver' in window)) {
    items.forEach((el) => el.classList.add('is-visible'));
    return;
  }
  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      entry.target.classList.add('is-visible');
      observer.unobserve(entry.target);
    });
  }, { rootMargin: '0px 0px -10% 0px' });
  items.forEach((el, i) => {
    el.style.transitionDelay = `${(i % 3) * 120}ms`;
    observer.observe(el);
  });
}
