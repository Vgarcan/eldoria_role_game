// Lleva el chat al último mensaje al cargar y al volver a la pestaña Chat.
import { qs } from '../core/dom.js';
import { desktopQuery } from '../core/motion.js';

export function scrollChatToEnd(smooth = false) {
  const log = qs('[data-chat-log]');
  if (!log) return;
  const behavior = smooth ? 'smooth' : 'instant';
  if (desktopQuery.matches) {
    log.scrollTo({ top: log.scrollHeight, behavior });
  } else {
    const last = log.lastElementChild;
    if (!last) return;
    const composer = qs('[data-composer], .composer');
    const offset = (composer?.offsetHeight || 0) + 90; // cuadro de acción + barra inferior
    const top = last.getBoundingClientRect().bottom + window.scrollY - window.innerHeight + offset;
    window.scrollTo({ top: Math.max(0, top), behavior });
  }
}

export function initChatScroll() {
  if (!qs('[data-chat-log]')) return;
  const isChat = () => !location.hash || location.hash === '#chat';
  if (isChat()) requestAnimationFrame(() => scrollChatToEnd());
  document.addEventListener('game:tab', (event) => {
    if (event.detail.name === 'chat') requestAnimationFrame(() => scrollChatToEnd());
  });
}
