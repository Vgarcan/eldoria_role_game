// Cuadro de acción: crece con el texto, Intro envía (Mayús+Intro = salto de línea),
// las fichas rellenan ideas y, al enviar, el Maestro de Juego «escribe» mientras responde.
import { qs, qsa } from '../core/dom.js';
import { scrollChatToEnd } from './chat-scroll.js';
import { t } from '../core/i18n.js';
import { sendTurn } from './game-live.js';

const MAX = 500;

function typingBubble() {
  const avatar = qs('.bubble--gm .avatar');
  const bubble = document.createElement('div');
  bubble.className = 'bubble bubble--gm bubble--typing';
  bubble.setAttribute('role', 'status');
  bubble.innerHTML = `
    <img class="avatar" alt="" width="49" height="49">
    <div>
      <p class="bubble__meta"><span class="bubble__who"></span></p>
      <p class="bubble__text"><span class="quill-loader"><svg class="icon" aria-hidden="true"><use href="#i-quill"></use></svg></span>
        <span data-writing></span> <span class="dots"><i></i><i></i><i></i></span></p>
    </div>`;
  bubble.querySelector('.bubble__who').textContent = t('gm');
  bubble.querySelector('[data-writing]').textContent = t('gmWriting');
  const img = bubble.querySelector('img');
  if (avatar) img.src = avatar.src; else img.remove();
  return bubble;
}

function playerBubble(text) {
  const crest = qs('.mini-hero .crest, .bubble--player .crest');
  const bubble = document.createElement('div');
  bubble.className = 'bubble bubble--player';
  bubble.innerHTML = '<span></span><div><p class="bubble__meta"><span class="bubble__who"></span></p><p class="bubble__text"></p></div>';
  bubble.querySelector('.bubble__who').textContent = t('you');
  bubble.firstElementChild.replaceWith(crest ? crest.cloneNode(true) : document.createElement('span'));
  bubble.querySelector('.bubble__text').textContent = text;
  return bubble;
}

export function initTurnComposer() {
  // Cualquier formulario de turno (incluido «Intentar estabilizarse»): sin doble envío.
  qsa('[data-turn-form]').forEach((form) => {
    form.addEventListener('submit', (event) => {
      event.preventDefault();
      if (form.dataset.sending) return;
      form.dataset.sending = '1';
      form.closest('.composer')?.classList.add('is-sending');
      qsa('button[type="submit"]', form).forEach((b) => b.setAttribute('aria-disabled', 'true'));
      const log = qs('[data-chat-log]');
      const input = qs('[data-composer-input]', form);
      if (log) {
        if (input?.value.trim()) log.append(playerBubble(input.value.trim()));
        log.append(typingBubble());
        scrollChatToEnd(true);
      }
      // Sin recargar; si falla (red, sesión…), envío normal del mismo formulario.
      sendTurn(form).catch(() => form.submit());
    });
  });

  const composer = qs('[data-composer]');
  if (!composer) return;
  const form = qs('form', composer);
  const input = qs('[data-composer-input]', composer);
  const counter = qs('[data-composer-count]', composer);

  const autosize = () => {
    input.style.height = 'auto';
    input.style.height = `${Math.min(input.scrollHeight + 2, 152)}px`;
    const left = MAX - input.value.length;
    counter.textContent = left <= 100 ? `${left}` : ''; // solo avisa cuando queda poco
    counter.classList.toggle('is-near', left <= 50);
  };

  input.addEventListener('input', autosize);
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      if (input.value.trim()) form.requestSubmit();
    }
  });

  qsa('[data-fill]', composer).forEach((chip) => {
    chip.addEventListener('click', () => {
      input.value = chip.dataset.fill;
      autosize();
      input.focus();
      input.setSelectionRange(input.value.length, input.value.length);
    });
  });

  autosize();
}

// Al volver con «Atrás» (bfcache) el formulario debe poder enviarse de nuevo.
window.addEventListener('pageshow', (event) => {
  if (!event.persisted) return;
  qsa('[data-turn-form]').forEach((form) => {
    delete form.dataset.sending;
    form.closest('.composer')?.classList.remove('is-sending');
    qsa('button[type="submit"]', form).forEach((b) => b.removeAttribute('aria-disabled'));
  });
  qsa('.bubble--typing').forEach((b) => b.remove());
});
