// La entrada (main/gate.html, main/turnstile.py). Carga Turnstile, manda su token al servidor y,
// con el paso dado, abre la página que se pidió. Va aparte de main.js: es lo único que corre antes
// de entrar, y no necesita nada más.
const TURNSTILE_READY = 'eldoriaGateReady'; // función global que Turnstile llama al cargar
const SLOW_MS = 12000;

const root = document.querySelector('[data-gate]');
if (root) start(root);

function start(root) {
  const d = root.dataset;
  const page = document.body;
  const word = root.querySelector('[data-gate-word]');
  const note = root.querySelector('[data-gate-note]');
  const retry = root.querySelector('[data-gate-retry]');
  let widget = null;
  let slowTimer = null;
  let renewed = false;

  const say = (text) => {
    note.textContent = text || '';
    note.hidden = !text;
  };
  const fail = (text) => {
    clearTimeout(slowTimer);
    page.classList.remove('is-interactive');
    page.classList.add('is-failed');
    say(text);
    retry.hidden = false;
  };
  // Si tarda, se dice y se ofrece volver a intentarlo, pero se sigue esperando.
  const watchSlow = () => {
    clearTimeout(slowTimer);
    slowTimer = setTimeout(() => {
      say(d.textSlow);
      retry.hidden = false;
    }, SLOW_MS);
  };

  // Solo a esta web (el servidor ya lo comprueba; esto es por si acaso).
  const nextUrl = () => {
    try {
      const url = new URL(d.next || '/', location.origin);
      if (url.origin !== location.origin) return '/';
      const samePage = url.pathname === location.pathname && url.search === location.search;
      return url.pathname + url.search + (samePage ? location.hash : '');
    } catch {
      return '/';
    }
  };

  async function send(token) {
    clearTimeout(slowTimer);
    let result = { ok: false, problem: 'unavailable' };
    try {
      const response = await fetch(d.verify, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'X-CSRFToken': d.csrf, 'X-Requested-With': 'fetch' },
        body: new URLSearchParams({ token }),
      });
      result = await response.json();
    } catch {
      // Sin red, o una respuesta que no es JSON (p. ej. el CSRF caducado): volver a intentarlo.
    }
    if (result.ok) {
      page.classList.remove('is-failed', 'is-interactive');
      page.classList.add('is-open');
      word.textContent = d.textOpen;
      say('');
      retry.hidden = true;
      location.replace(nextUrl());
      return;
    }
    // Un token caducado o ya usado: Turnstile da otro una vez sin molestar.
    if (result.problem === 'rejected' && !renewed && widget !== null) {
      renewed = true;
      window.turnstile.reset(widget);
      watchSlow();
      return;
    }
    fail({ busy: d.textBusy, unavailable: d.textUnavailable }[result.problem] || d.textFailed);
  }

  function render() {
    widget = window.turnstile.render('#gate-widget', {
      sitekey: d.siteKey,
      action: d.action,
      language: d.language,
      theme: 'dark',
      appearance: 'interaction-only', // invisible salvo que Cloudflare necesite que se confirme
      callback: send,
      'error-callback': () => fail(d.textFailed),
      'expired-callback': () => window.turnstile.reset(widget),
      'timeout-callback': () => fail(d.textFailed),
      'before-interactive-callback': () => {
        clearTimeout(slowTimer);
        page.classList.add('is-interactive');
        say(d.textInteract);
      },
      'after-interactive-callback': () => {
        page.classList.remove('is-interactive');
        say('');
        watchSlow();
      },
    });
  }

  retry.addEventListener('click', () => location.reload());

  // Sin cookies no se puede guardar el paso: la pantalla volvería a salir sin fin.
  if (!navigator.cookieEnabled) {
    fail(d.textCookies);
    return;
  }

  window[TURNSTILE_READY] = render;
  const script = document.createElement('script');
  script.src = `${d.script}&onload=${TURNSTILE_READY}`;
  script.async = true;
  script.onerror = () => fail(d.textBlocked);
  document.head.append(script);
  watchSlow();
}
