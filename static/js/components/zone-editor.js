// Editor de zonas del taller: arrastrar sobre el mapa del lugar de fuera marca la zona del lugar.
// La zona vive en los cuatro campos de medidas (fracciones de 0 a 1), que son los que se envían:
// sin JS se escriben a mano y con JS se pueden ajustar igual. El servidor valida siempre.
import { qs, qsa } from '../core/dom.js';

const FIELDS = ['area_x', 'area_y', 'area_w', 'area_h'];
const MIN_SIDE = 0.01; // un clic sin arrastrar no borra la zona que había
const clamp = (value) => Math.min(1, Math.max(0, value));
// Hacia abajo: así x + ancho nunca pasa de 1 por el redondeo.
const down = (value) => Math.floor(value * 10000) / 10000;

export function initZoneEditors(root = document) {
  qsa('[data-zone-editor]', root).forEach(setup);
}

function setup(editor) {
  if (editor.dataset.ready) return;
  editor.dataset.ready = '1';
  const form = editor.closest('form');
  const inputs = FIELDS.map((name) => qs(`[name="${name}"]`, form));
  if (inputs.some((input) => !input)) return;
  const svg = qs('svg', editor);
  const rect = qs('[data-zone-rect]', editor);
  const status = qs('[data-zone-status]', editor);
  const width = Number(editor.dataset.width);
  const height = Number(editor.dataset.height);
  const exact = qs('[data-zone-exact]', form);
  if (exact && !qs('.errorlist', exact.parentElement)) exact.open = false; // con JS, plegadas

  const read = () => {
    const values = inputs.map((input) => Number.parseFloat(input.value));
    return values.every(Number.isFinite) && values[2] > 0 && values[3] > 0 ? values : null;
  };
  const paint = (box) => {
    if (!box) {
      rect.setAttribute('display', 'none');
      return;
    }
    const [x, y, w, h] = box;
    rect.removeAttribute('display');
    rect.setAttribute('x', x * width);
    rect.setAttribute('y', y * height);
    rect.setAttribute('width', w * width);
    rect.setAttribute('height', h * height);
  };
  const point = (event) => {
    const p = svg.createSVGPoint();
    p.x = event.clientX;
    p.y = event.clientY;
    const local = p.matrixTransform(svg.getScreenCTM().inverse());
    return [clamp(local.x / width), clamp(local.y / height)];
  };
  const between = ([x1, y1], [x2, y2]) => {
    const x = down(Math.min(x1, x2));
    const y = down(Math.min(y1, y2));
    return [x, y, down(Math.max(x1, x2) - x), down(Math.max(y1, y2) - y)];
  };
  const write = (box, message) => {
    inputs.forEach((input, i) => { input.value = box ? box[i].toFixed(4) : ''; });
    paint(box);
    status.textContent = message;
  };

  let start = null;
  svg.addEventListener('pointerdown', (event) => {
    if (event.button !== 0) return;
    start = point(event);
    svg.setPointerCapture(event.pointerId);
    event.preventDefault();
  });
  svg.addEventListener('pointermove', (event) => {
    if (start) paint(between(start, point(event)));
  });
  svg.addEventListener('pointerup', (event) => {
    if (!start) return;
    const box = between(start, point(event));
    start = null;
    if (box[2] < MIN_SIDE || box[3] < MIN_SIDE) {
      paint(read());
      return;
    }
    write(box, editor.dataset.msgMarked);
  });
  svg.addEventListener('pointercancel', () => {
    start = null;
    paint(read());
  });
  inputs.forEach((input) => input.addEventListener('input', () => paint(read())));
  qs('[data-zone-clear]', editor)?.addEventListener('click', () => write(null, editor.dataset.msgCleared));
  paint(read());
}
