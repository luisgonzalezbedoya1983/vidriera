// Punto de entrada del navegador: sesión, carga inicial y conexión de las pestañas.
import { aplicarTema, iniciarAjustes, pintarAjustes } from './ajustes.js';
import { api } from './api.js';
import { cargarCatalogo, iniciarCatalogo } from './catalogo.js';
import { iniciarHoja, limpiarImagenes } from './compartir.js';
import { blank, descartarBorrador, estado, leerBorrador, LS } from './estado.js';
import { iniciarEditor, pintar, pintarAvisosLectura } from './editor.js';
import { cargarConfigLecturas, iniciarLecturas, limpiarLecturas } from './lecturas.js';
import { actualizarContador, cargarLista, iniciarLista } from './lista.js';
import { mostrarCambioObligatorio, mostrarLogin } from './login.js';
import { $, $$, alMostrarVista, toast, vista } from './ui.js';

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

/** Muestra u oculta lo que depende del rol (el servidor igual lo hace cumplir). */
function aplicarRol() {
  const rol = estado.sesion.usuario.rol;
  $$('[data-rol="admin"]').forEach(el => { el.hidden = !(rol === 'admin' || rol === 'superadmin'); });
  $$('[data-rol="superadmin"]').forEach(el => { el.hidden = rol !== 'superadmin'; });
  $('#quien').textContent = `${estado.sesion.empresa.nombre} · ${estado.sesion.usuario.usuario}`;
}

async function entrar(sesion) {
  estado.sesion = sesion;
  if (sesion.debe_cambiar_password) {
    mostrarCambioObligatorio(sesion, { onListo: entrar, onSalir: salir });
    return;
  }
  await cargarDatos();
  if (!iniciado) {
    iniciado = true;
    iniciarEditor({ onGuardar: actualizarContador });
    iniciarLista(); iniciarCatalogo(); iniciarHoja(); iniciarLecturas();
    iniciarAjustes({ onCerrarSesion: salir });
    $('#tEd').addEventListener('click', () => vista('ed'));
    $('#tLi').addEventListener('click', () => vista('li'));
    $('#tCa').addEventListener('click', () => vista('ca'));
    $('#tAj').addEventListener('click', () => vista($('#vAj').hidden ? 'aj' : 'ed'));
    alMostrarVista('li', cargarLista);
    alMostrarVista('ca', () => { cargarCatalogo(); cargarConfigLecturas(); });
    alMostrarVista('aj', pintarAjustes);
  }
  aplicarRol();
  pintar(); actualizarContador(); cargarConfigLecturas();
  $('#app').hidden = false; $('#vLogin').hidden = true; $('#vCambio').hidden = true;
  vista('ed');
}

async function salir() {
  descartarBorrador(); // el borrador puede tener datos del cliente: no se deja en el equipo
  try { await api('POST', '/api/logout'); } catch (e) { /* la sesión ya no era válida */ }
  estado.q = null; estado.sesion = null; estado.cfg = null;
  limpiarImagenes(); limpiarLecturas(); pintarAvisosLectura(null);
  $('#lista').replaceChildren(); $('#listaCat').replaceChildren(); $('#cnt').textContent = '';
  mostrarLogin(entrar);
}

window.addEventListener('sesion-expirada', () => {
  if (!$('#vLogin').hidden) return;
  toast('Su sesión terminó. Entre de nuevo: el borrador se conserva.', 5000);
  mostrarLogin(entrar);
});
window.addEventListener('cambio-requerido', async () => {
  try { await entrar(await api('GET', '/api/sesion')); } catch (e) { mostrarLogin(entrar); }
});

function conexion() { $('#st').hidden = navigator.onLine; }
window.addEventListener('online', conexion);
window.addEventListener('offline', conexion);
conexion();

if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}));
}

(async () => {
  try { await entrar(await api('GET', '/api/sesion')); }
  catch (err) {
    mostrarLogin(entrar);
    if (err.estado !== 401) $('#loginError').textContent = err.message;
  }
})();
