// Ficha de objeto del taller: la «mecánica del manual» solo ofrece las entradas del tipo elegido.
// Cada opción lleva su tipo en data-kind (taller/forms.py, MechanicsSelect). Al cambiar de tipo:
// un arma, armadura o escudo pasa a la primera entrada de su tipo si la que tenía no vale; los demás
// tipos no tienen mecánica y el desplegable se queda en «Ninguna», desactivado.
// Sin JS se ven todas y el servidor rechaza la que no encaja. Un objeto bloqueado (E1) no se toca.
import { qsa } from '../core/dom.js';

function filter(base, kind, { choose }) {
  const options = qsa('option[data-kind]', base);
  const fits = options.filter((option) => option.dataset.kind === kind);
  options.forEach((option) => { option.hidden = option.dataset.kind !== kind; });
  qsa('optgroup', base).forEach((group) => {
    group.hidden = !qsa('option', group).some((option) => !option.hidden);
  });
  base.disabled = !fits.length;
  if (!fits.length) {
    base.value = '';
  } else if (choose && !fits.some((option) => option.selected)) {
    base.value = fits[0].value;
  }
}

export function initItemForms() {
  qsa('select[data-mechanics]').forEach((base) => {
    const kind = base.form?.elements.namedItem('kind');
    if (!kind || kind.disabled || base.disabled) return;
    filter(base, kind.value, { choose: false });
    kind.addEventListener('change', () => filter(base, kind.value, { choose: true }));
  });
}
