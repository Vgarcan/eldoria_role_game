// Ascuas doradas que flotan sobre el cielo nocturno (<canvas data-embers>).
// Se detiene si el lienzo no está visible y respeta «reducir movimiento».
//
// Pensado para que no pese en el móvil: el brillo de cada color se dibuja una sola vez en un lienzo
// aparte y luego solo se copia (crear un degradado por ascua y fotograma era lo caro), el
// movimiento va por tiempo y no por fotograma, y en pantallas táctiles hay menos ascuas y se pinta
// a 30 fotogramas por segundo.
import { qsa } from '../core/dom.js';
import { prefersReducedMotion } from '../core/motion.js';

const COLORS = ['255, 214, 140', '255, 180, 90', '255, 240, 200'];
const SPRITE = 32; // lado del brillo pre-dibujado, en píxeles
const touch = () => window.matchMedia('(hover: none)').matches;

function glowSprite(color) {
  const sprite = document.createElement('canvas');
  sprite.width = SPRITE;
  sprite.height = SPRITE;
  const ctx = sprite.getContext('2d');
  const half = SPRITE / 2;
  const glow = ctx.createRadialGradient(half, half, 0, half, half, half);
  glow.addColorStop(0, `rgba(${color}, 0.9)`);
  glow.addColorStop(1, `rgba(${color}, 0)`);
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, SPRITE, SPRITE);
  return sprite;
}

function animate(canvas) {
  const ctx = canvas.getContext('2d');
  const sprites = COLORS.map(glowSprite);
  const lite = touch();
  const frameGap = lite ? 1000 / 30 : 0;
  let width = 0;
  let height = 0;
  let embers = [];
  let running = false;
  let frame = 0;
  let last = 0;

  const spawn = (anywhere) => ({
    x: Math.random() * width,
    y: anywhere ? Math.random() * height : height + 10,
    r: Math.random() * 1.8 + 0.6,
    vy: Math.random() * 0.45 + 0.15, // píxeles por cada 1/60 s
    sway: Math.random() * 1.5 + 0.5,
    phase: Math.random() * Math.PI * 2,
    life: Math.random() * 0.6 + 0.4,
    sprite: sprites[Math.floor(Math.random() * sprites.length)],
  });

  const resize = () => {
    const ratio = Math.min(window.devicePixelRatio || 1, lite ? 1.5 : 2);
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    canvas.width = width * ratio;
    canvas.height = height * ratio;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    const count = Math.round(Math.min(lite ? 24 : 70, width / (lite ? 28 : 18)));
    // En el móvil, la barra del navegador cambia el alto al hacer scroll: no se vuelven a sembrar.
    if (embers.length !== count) embers = Array.from({ length: count }, () => spawn(true));
  };

  const tick = (time) => {
    if (!running) return;
    frame = requestAnimationFrame(tick);
    if (time - last < frameGap) return;
    const steps = last ? Math.min((time - last) / (1000 / 60), 4) : 1;
    last = time;
    ctx.clearRect(0, 0, width, height);
    for (const e of embers) {
      e.y -= e.vy * steps;
      if (e.y < -10) Object.assign(e, spawn(false));
      const x = e.x + Math.sin(time / 1400 * e.sway + e.phase) * 12;
      ctx.globalAlpha = Math.max(0, Math.min(1, e.y / (height * 0.35)) * e.life);
      const size = e.r * 8;
      ctx.drawImage(e.sprite, x - size / 2, e.y - size / 2, size, size);
    }
    ctx.globalAlpha = 1;
  };

  const setRunning = (value) => {
    if (value === running) return;
    running = value;
    last = 0;
    if (running) frame = requestAnimationFrame(tick);
    else cancelAnimationFrame(frame);
  };

  resize();
  window.addEventListener('resize', resize);
  new IntersectionObserver(([entry]) => setRunning(entry.isIntersecting)).observe(canvas);
}

export function initEmbers() {
  if (prefersReducedMotion()) return;
  qsa('[data-embers]').forEach(animate);
}
