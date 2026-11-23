// Punto de entrada del navegador: sesión, carga inicial y conexión de las pestañas.
import { aplicarTema, iniciarAjustes, pintarAjustes } from './ajustes.js';
import { api } from './api.js';
import { cargarCatalogo, iniciarCatalogo } from './catalogo.js';
import { iniciarHoja } from './compartir.js';
import { blank, descartarBorrador, estado, leerBorrador, LS } from './estado.js';
import { iniciarEditor, pintar } from './editor.js';
import { actualizarContador, cargarLista, iniciarLista } from './lista.js';
import { mostrarLogin } from './login.js';
import { $, alMostrarVista, toast, vista } from './ui.js';

aplicarTema(LS.get('av_tema', ''));
let iniciado = false;

async function cargarDatos() {
  const [cfg, esquema, ver] = await Promise.all([
    api('GET', '/api/config'), api('GET', '/api/config/esquema'), api('GET', '/api/version'),
  ]);
  estado.cfg = cfg; estado.esquema = esquema;
  $('#versionApp').textContent = `Versión ${ver.version}`;
  const b = leerBorrador();
  if (b && b.q && Array.isArray(b.q.items)) { estado.q = { ...blank(), ...b.q }; estado.dirty = !!b.dirty; }
  else { estado.q = blank(); estado.dirty = false; }
}

async function entrar() {
  await cargarDatos();
  if (!iniciado) {
    iniciado = true;
    iniciarEditor({ onGuardar: actualizarContador });
    iniciarLista(); iniciarCatalogo(); iniciarHoja();
    iniciarAjustes({ onCerrarSesion: salir });
    $('#tEd').addEventListener('click', () => vista('ed'));
    $('#tLi').addEventListener('click', () => vista('li'));
    $('#tCa').addEventListener('click', () => vista('ca'));
    $('#tAj').addEventListener('click', () => vista($('#vAj').hidden ? 'aj' : 'ed'));
    alMostrarVista('li', cargarLista);
    alMostrarVista('ca', cargarCatalogo);
    alMostrarVista('aj', pintarAjustes);
  }
  pintar(); actualizarContador();
  $('#app').hidden = false; $('#vLogin').hidden = true;
  vista('ed');
}

function salir() {
  descartarBorrador(); // el borrador puede tener datos del cliente: no se deja en el equipo
  estado.q = null;
  mostrarLogin(entrar);
}

window.addEventListener('sesion-expirada', () => {
  if (!$('#vLogin').hidden) return;
  toast('Su sesión terminó. Entre de nuevo: el borrador se conserva.', 5000);
  mostrarLogin(entrar);
});

function conexion() { $('#st').hidden = navigator.onLine; }
window.addEventListener('online', conexion);
window.addEventListener('offline', conexion);
conexion();

if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}));
}

(async () => {
  try { await api('GET', '/api/sesion'); await entrar(); }
  catch (err) {
    mostrarLogin(entrar);
    if (err.estado !== 401) $('#loginError').textContent = err.message;
  }
})();
