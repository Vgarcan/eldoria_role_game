// Creación del héroe: muestra solo las elecciones de atributo que pide la raza elegida.
// Las reglas reales están en engine/character.py (apply_race); el servidor valida siempre.
import { qs, qsa } from '../core/dom.js';
import { t } from '../core/i18n.js';

// La ayuda de cada raza llega traducida (main/js_strings.py).
const RULES = {
  humano: { count: 2, allowed: ['fue', 'des', 'men'], help: 'raceHumano' },
  elfo: { count: 1, allowed: ['des', 'men'], help: 'raceElfo' },
  semielfo: { count: 1, allowed: ['fue', 'men'], help: 'raceSemielfo' },
};

export function initRaceChoices() {
  const form = qs('[data-race-form]');
  if (!form) return;
  const extra = qs('[data-race-extra]', form);
  const help = qs('[data-race-help]', form);
  const slots = qsa('[data-race-choice]', form);

  const update = () => {
    const race = qs('input[name="race"]:checked', form)?.value;
    const rule = RULES[race];
    extra.hidden = !rule;
    slots.forEach((slot, index) => {
      const select = qs('select', slot);
      const active = Boolean(rule) && index < rule.count;
      slot.hidden = !active;
      if (!active) select.value = '';
      qsa('option', select).forEach((option) => {
        option.hidden = Boolean(option.value) && Boolean(rule) && !rule.allowed.includes(option.value);
        if (option.hidden && option.selected) select.value = '';
      });
    });
    if (rule && help) help.textContent = t(rule.help);
  };

  form.addEventListener('change', (event) => {
    if (event.target.name === 'race') update();
  });
  update();
}
