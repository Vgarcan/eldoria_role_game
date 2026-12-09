// Preferencias de movimiento y tamaño de pantalla compartidas.
export const prefersReducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

// Mismo punto de corte que css/layout/game-shell.css (75rem): tres columnas en escritorio.
export const desktopQuery = window.matchMedia('(min-width: 75rem)');
