// La versión sale de package.json (ver vite.config.js). Fuera de Vite queda como «dev».
export const VERSION = typeof __APP_VERSION__ === 'string' ? __APP_VERSION__ : 'dev';
export const TEXTO_PIE = `© 2026 UrbanCloud AI · Proyecto académico · v${VERSION}`;
