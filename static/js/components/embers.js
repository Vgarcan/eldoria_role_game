// Ascuas doradas que flotan sobre el cielo nocturno (<canvas data-embers>).
// Se detiene si el lienzo no está visible y respeta «reducir movimiento».
import { qsa } from '../core/dom.js';
import { prefersReducedMotion } from '../core/motion.js';

const COLORS = ['255, 214, 140', '255, 180, 90', '255, 240, 200'];

function animate(canvas) {
  const ctx = canvas.getContext('2d');
  let width = 0;
  let height = 0;
  let embers = [];
  let running = false;
  let frame = 0;

  const spawn = (anywhere) => ({
    x: Math.random() * width,
    y: anywhere ? Math.random() * height : height + 10,
    r: Math.random() * 1.8 + 0.6,
    vy: Math.random() * 0.45 + 0.15,
    sway: Math.random() * 1.5 + 0.5,
    phase: Math.random() * Math.PI * 2,
    life: Math.random() * 0.6 + 0.4,
    color: COLORS[Math.floor(Math.random() * COLORS.length)],
  });

  const resize = () => {
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    canvas.width = width * ratio;
    canvas.height = height * ratio;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    const count = Math.round(Math.min(70, width / 18));
    embers = Array.from({ length: count }, () => spawn(true));
  };

  const tick = (time) => {
    if (!running) return;
    ctx.clearRect(0, 0, width, height);
    for (const e of embers) {
      e.y -= e.vy;
      const x = e.x + Math.sin(time / 1400 * e.sway + e.phase) * 12;
      const fade = Math.min(1, e.y / (height * 0.35)) * e.life;
      if (e.y < -10) Object.assign(e, spawn(false));
      const glow = ctx.createRadialGradient(x, e.y, 0, x, e.y, e.r * 4);
      glow.addColorStop(0, `rgba(${e.color}, ${0.9 * fade})`);
      glow.addColorStop(1, `rgba(${e.color}, 0)`);
      ctx.fillStyle = glow;
      ctx.beginPath();
      ctx.arc(x, e.y, e.r * 4, 0, Math.PI * 2);
      ctx.fill();
    }
    frame = requestAnimationFrame(tick);
  };

  const setRunning = (value) => {
    if (value === running) return;
    running = value;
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
