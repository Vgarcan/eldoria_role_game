// Reparto de puntos de habilidad con botones +/− y contador de puntos restantes.
// El servidor valida igualmente (SkillPointsForm); esto solo guía al jugador.
import { qs, qsa } from '../core/dom.js';

export function initSkillPoints() {
  const form = qs('[data-skill-form]');
  if (!form) return;
  const total = Number(form.dataset.points) || 0;
  const counter = qs('[data-points-left]', form);
  const inputs = qsa('[data-skill-input]', form);

  const spent = () => inputs.reduce((sum, i) => sum + (Math.max(0, parseInt(i.value, 10)) || 0), 0);

  const refresh = () => {
    const left = total - spent();
    counter.textContent = String(left);
    counter.classList.toggle('is-empty', left <= 0);
    counter.classList.remove('bump');
    void counter.offsetWidth; // reinicia la animación
    counter.classList.add('bump');
    inputs.forEach((input) => {
      const value = parseInt(input.value, 10) || 0;
      const row = input.closest('[data-skill-row]');
      row.classList.toggle('is-raised', value > 0);
      qs('[data-step="-1"]', row).disabled = value <= 0;
      qs('[data-step="1"]', row).disabled = left <= 0;
    });
  };

  form.addEventListener('click', (event) => {
    const button = event.target.closest('[data-step]');
    if (!button) return;
    const input = qs('[data-skill-input]', button.closest('[data-skill-row]'));
    const next = (parseInt(input.value, 10) || 0) + Number(button.dataset.step);
    if (next < 0 || (Number(button.dataset.step) > 0 && total - spent() <= 0)) return;
    input.value = String(next);
    refresh();
  });
  inputs.forEach((input) => input.addEventListener('input', refresh));
  refresh();
  counter.classList.remove('bump');
}
