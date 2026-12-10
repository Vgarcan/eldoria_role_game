// Formularios del taller: que no se pierda trabajo ni se cree nada dos veces.
//
// - Un solo envío: el segundo clic en «Crear» o «Guardar» no hace nada mientras se envía el primero
//   (antes, un doble clic creaba dos objetos o dos lugares iguales).
// - Cambios sin guardar: si se sale de la página con un formulario cambiado, el navegador pregunta.
//   Se compara con cómo estaba al cargar (también lo que escribe el editor de zonas), y un formulario
//   que volvió con errores cuenta como cambiado: lo escrito aún no se ha guardado.
// Sin JS, los formularios funcionan igual; el servidor valida siempre.
import { qsa } from '../core/dom.js';

const snapshot = (form) => {
  const data = new FormData(form);
  const files = qsa('input[type="file"]', form).map((input) => input.files.length).join(',');
  return `${new URLSearchParams([...data].filter(([, v]) => typeof v === 'string')).toString()}|${files}`;
};

const buttons = (form) => qsa('button[type="submit"], button:not([type])', form);

export function initFormGuards() {
  const forms = qsa('.taller form[method="post"]');
  if (!forms.length) return;
  const initial = new Map(forms.map((form) => [form, snapshot(form)]));
  const withErrors = new Set(forms.filter((form) => form.querySelector('.errorlist, [aria-invalid="true"]')));
  let leaving = null; // el formulario que se está enviando: sus cambios no se pierden

  forms.forEach((form) => {
    form.addEventListener('submit', (event) => {
      if (form.dataset.sending) {
        event.preventDefault();
        return;
      }
      form.dataset.sending = 'true';
      leaving = form;
      buttons(form).forEach((button) => button.setAttribute('aria-disabled', 'true'));
    });
  });

  window.addEventListener('beforeunload', (event) => {
    const dirty = forms.some((form) => form !== leaving
      && (withErrors.has(form) || snapshot(form) !== initial.get(form)));
    if (!dirty) return;
    event.preventDefault();
    event.returnValue = ''; // los navegadores enseñan su propio aviso
  });

  // Al volver con «Atrás», la página puede salir de la caché tal como se dejó: se reactiva.
  window.addEventListener('pageshow', (event) => {
    if (!event.persisted) return;
    leaving = null;
    forms.forEach((form) => {
      delete form.dataset.sending;
      buttons(form).forEach((button) => button.removeAttribute('aria-disabled'));
    });
  });
}
