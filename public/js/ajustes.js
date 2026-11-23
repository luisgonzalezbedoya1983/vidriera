// Ajustes según el rol:
//   todos: mi cuenta (cambiar contraseña), apariencia y cerrar sesión;
//   admin: datos del negocio, logo y firma, valores por defecto, textos, plantillas, usuarios y respaldo;
//   superadmin: además, empresas de la plataforma.
import { api, ErrorApi, subirArchivo } from './api.js';
import { esAdmin, esSuperadmin, estado, LS } from './estado.js';
import { pintar as pintarEditor } from './editor.js';
import { PLANTILLAS } from './pdf/index.js';
import { $, $$, arm, h, toast } from './ui.js';

const MAX_ARCHIVO = 512 * 1024;
const ROLES = { superadmin: 'Superadministrador', admin: 'Administrador', vendedor: 'Vendedor' };
let plantillas = [];

export function aplicarTema(valor) {
  if (valor) document.documentElement.dataset.theme = valor; else delete document.documentElement.dataset.theme;
}

const mensaje = (err, defecto) => (err instanceof ErrorApi ? err.message : defecto);

/* ------------------------------------------------------------------ pintar */
export function pintarAjustes() {
  const s = estado.sesion;
  $('#miCuenta').textContent = `${s.usuario.nombre} (${s.usuario.usuario}) · ${ROLES[s.usuario.rol] || s.usuario.rol} · ${s.empresa.nombre}`;
  $('#tema').value = LS.get('av_tema', '');
  if (esAdmin()) {
    pintarConfig(); pintarArchivos(); cargarUsuarios();
  }
  if (esSuperadmin()) cargarEmpresas();
}

function pintarConfig() {
  const c = estado.cfg;
  $$('[data-n]').forEach(el => { el.value = c.negocio[el.dataset.n] ?? ''; });
  const sel = $('[data-c="plantilla_pdf"]');
  sel.replaceChildren(...Object.entries(PLANTILLAS).map(([k, p]) => h('option', { value: k }, p.nombre)));
  $$('[data-c]').forEach(el => { if (el.type === 'checkbox') el.checked = !!c[el.dataset.c]; else el.value = c[el.dataset.c] ?? ''; });
  $('#cfgTextos').replaceChildren(...estado.esquema.map(campo => h('label', {},
    campo.etiqueta, campo.grupo === 'profesional' ? h('small', {}, ' (plantilla profesional)') : null,
    h('input', { dataset: { ct: campo.clave }, maxlength: campo.maximo, placeholder: campo.por_defecto, value: c.textos[campo.clave] ?? '' }))));
  plantillas = structuredClone(c.plantillas_condiciones);
  pintarPlantillas();
}

function pintarPlantillas() {
  $('#cfgPlantillas').replaceChildren(...plantillas.map((p, i) => h('div', { class: 'plantilla', dataset: { i } },
    h('div', { class: 'row' },
      h('label', {}, 'Nombre', h('input', { dataset: { pc: 'nombre' }, maxlength: 60, value: p.nombre })),
      h('label', {}, 'Días hábiles de validez', h('input', { dataset: { pc: 'dias_validez' }, type: 'number', min: 1, max: 365, value: p.dias_validez ?? '' }))),
    h('label', {}, 'Condiciones (una por línea)', h('textarea', { dataset: { pc: 'texto' }, rows: 4, maxlength: 3000, value: p.texto })),
    h('button', { class: 'btn sm danger', type: 'button', dataset: { a: 'quitar' } }, 'Quitar plantilla'))));
}

async function pintarArchivos() {
  let vigentes = [];
  try { vigentes = await api('GET', '/api/empresa/archivos'); } catch (e) { /* se muestra vacío */ }
  for (const caja of $$('.archivo')) {
    const a = vigentes.find(x => x.tipo === caja.dataset.tipo);
    const img = caja.querySelector('img');
    img.hidden = !a;
    caja.querySelector('.vista .nota').hidden = !!a;
    caja.querySelector('[data-a="quitar"]').hidden = !a;
    if (a) img.src = `/api/empresa/archivos/${a.sha256}`; else img.removeAttribute('src');
  }
}

async function cargarUsuarios() {
  try {
    const usuarios = await api('GET', '/api/usuarios');
    const yo = estado.sesion.usuario.id;
    $('#listaUsuarios').replaceChildren(...usuarios.map(u => h('div', { class: 'q' + (u.activo ? '' : ' inactivo'), dataset: { id: u.id } },
      h('div', {}, h('div', { class: 'n' }, u.nombre, ' ', h('span', { class: 'etq' }, ROLES[u.rol] || u.rol), u.activo ? null : h('span', { class: 'etq' }, 'inactivo')),
        h('div', { class: 'm' }, [u.usuario, u.debe_cambiar_password ? 'debe cambiar su contraseña' : '', u.id === yo ? 'usted' : ''].filter(Boolean).join(' · '))),
      h('div', {}),
      u.rol === 'superadmin' && !esSuperadmin() ? null : h('div', { class: 'a' },
        u.rol === 'superadmin' ? null : h('button', { class: 'btn sm', type: 'button', dataset: { a: 'rol' } }, u.rol === 'admin' ? 'Pasar a vendedor' : 'Pasar a administrador'),
        h('button', { class: 'btn sm', type: 'button', dataset: { a: 'restablecer' } }, 'Restablecer contraseña'),
        u.id === yo || u.rol === 'superadmin' ? null : h('button', { class: 'btn sm danger', type: 'button', dataset: { a: 'activo' } }, u.activo ? 'Desactivar' : 'Activar')))));
    $('#listaUsuarios').usuarios = usuarios;
  } catch (err) { if (err.estado !== 401) toast(mensaje(err, 'No se pudieron cargar los usuarios')); }
}

async function cargarEmpresas() {
  try {
    const empresas = await api('GET', '/api/admin/empresas');
    const propia = estado.sesion.empresa.id;
    $('#listaEmpresas').replaceChildren(...empresas.map(e => h('div', { class: 'q' + (e.activa ? '' : ' inactivo'), dataset: { id: e.id } },
      h('div', {}, h('div', { class: 'n' }, e.nombre, e.activa ? null : h('span', { class: 'etq' }, 'inactiva')),
        h('div', { class: 'm' }, `${e.slug} · ${e.usuarios} usuario${e.usuarios === 1 ? '' : 's'}${e.id === propia ? ' · su empresa' : ''}`)),
      h('div', {}),
      h('div', { class: 'a' },
        h('label', { class: 'limite' }, 'Lecturas de fotos al mes',
          h('input', { type: 'number', min: 0, max: 10000, inputmode: 'numeric', dataset: { limite: '1' }, placeholder: 'por defecto', value: e.lecturas_limite_mensual ?? '' })),
        h('button', { class: 'btn sm', type: 'button', dataset: { a: 'limite' } }, 'Guardar límite'),
        e.id === propia ? null : h('button', { class: 'btn sm' + (e.activa ? ' danger' : ''), type: 'button', dataset: { a: 'activa' } }, e.activa ? 'Desactivar' : 'Activar')))));
    $('#listaEmpresas').empresas = empresas;
  } catch (err) { if (err.estado !== 401) toast(mensaje(err, 'No se pudieron cargar las empresas')); }
}

/** Hoja con una contraseña temporal: se muestra una sola vez, con botón para copiarla. */
function mostrarClave(texto, clave) {
  $('#hcP').textContent = texto;
  $('#hcClave').textContent = clave;
  $('#hojaClave').classList.add('on');
  $('#hcCopiar').focus();
}

/* ------------------------------------------------------------------ configuración */
function leerFormulario() {
  const c = structuredClone(estado.cfg);
  $$('[data-n]').forEach(el => { c.negocio[el.dataset.n] = el.value.trim(); });
  $$('[data-c]').forEach(el => {
    const k = el.dataset.c;
    c[k] = el.type === 'checkbox' ? el.checked : k === 'dias_validez' ? (parseInt(el.value, 10) || 15) : el.value;
  });
  $$('[data-ct]').forEach(el => {
    const defecto = estado.esquema.find(x => x.clave === el.dataset.ct)?.por_defecto ?? '';
    c.textos[el.dataset.ct] = el.value === '' ? defecto : el.value;
  });
  c.plantillas_condiciones = plantillas
    .filter(p => p.nombre.trim() || p.texto.trim())
    .map(p => ({ nombre: p.nombre.trim() || 'Sin nombre', texto: p.texto, dias_validez: p.dias_validez || null }));
  return c;
}

export function iniciarAjustes({ onCerrarSesion }) {
  // ---------- mi cuenta
  $('#fMiPassword').addEventListener('submit', async e => {
    e.preventDefault();
    const f = e.target;
    if (f.nueva.value !== f.repite.value) { toast('Las dos contraseñas nuevas no coinciden.'); return; }
    try {
      await api('POST', '/api/cuenta/password', { actual: f.actual.value, nueva: f.nueva.value });
      f.reset(); f.closest('details').open = false;
      toast('Contraseña cambiada. Sus otras sesiones se cerraron.', 4000);
    } catch (err) { toast(mensaje(err, 'No se pudo cambiar la contraseña'), 5000); }
  });

  // ---------- configuración del negocio
  $('#cfgPlantillas').addEventListener('input', e => {
    const el = e.target;
    if (!el.dataset.pc) return;
    const p = plantillas[+el.closest('.plantilla').dataset.i];
    p[el.dataset.pc] = el.dataset.pc === 'dias_validez' ? (parseInt(el.value, 10) || null) : el.value;
  });
  $('#cfgPlantillas').addEventListener('click', e => {
    if (!e.target.matches('[data-a="quitar"]')) return;
    plantillas.splice(+e.target.closest('.plantilla').dataset.i, 1); pintarPlantillas();
  });
  $('#addPlantilla').addEventListener('click', () => {
    plantillas.push({ nombre: '', texto: '', dias_validez: null }); pintarPlantillas();
    $$('#cfgPlantillas [data-pc="nombre"]').at(-1).focus();
  });
  $('#cfgSave').addEventListener('click', async e => {
    const b = e.currentTarget; b.disabled = true;
    try {
      estado.cfg = await api('PUT', '/api/config', leerFormulario());
      estado.sesion.empresa.nombre = estado.cfg.negocio.nombre;
      $('#quien').textContent = `${estado.sesion.empresa.nombre} · ${estado.sesion.usuario.usuario}`;
      pintarConfig(); pintarEditor();
      toast('Ajustes guardados');
    } catch (err) { toast(mensaje(err, 'No se pudieron guardar los ajustes'), 5000); }
    finally { b.disabled = false; }
  });

  // ---------- logo y firma
  for (const caja of $$('.archivo')) {
    const tipo = caja.dataset.tipo;
    caja.querySelector('input[type=file]').addEventListener('change', async e => {
      const archivo = e.target.files[0]; e.target.value = '';
      if (!archivo) return;
      if (!['image/png', 'image/jpeg'].includes(archivo.type)) { toast('Suba una imagen PNG o JPEG.'); return; }
      if (archivo.size > MAX_ARCHIVO) { toast('La imagen supera 512 KB. Redúzcala e intente de nuevo.', 4500); return; }
      try { await subirArchivo(`/api/empresa/${tipo}`, archivo); toast(tipo === 'logo' ? 'Logo actualizado' : 'Firma actualizada'); pintarArchivos(); }
      catch (err) { toast(mensaje(err, 'No se pudo subir la imagen'), 5000); }
    });
    caja.querySelector('[data-a="quitar"]').addEventListener('click', e => arm(e.currentTarget, async () => {
      try { await api('DELETE', `/api/empresa/${tipo}`); toast('Quitado: los PDF nuevos saldrán sin esta imagen'); pintarArchivos(); }
      catch (err) { toast(mensaje(err, 'No se pudo quitar')); }
    }, '¿Quitar?'));
  }

  // ---------- usuarios
  $('#fUsuario').addEventListener('submit', async e => {
    e.preventDefault();
    const f = e.target;
    try {
      const r = await api('POST', '/api/usuarios', { usuario: f.usuario.value.trim(), nombre: f.nombre.value.trim(), rol: f.rol.value });
      f.reset(); f.closest('details').open = false;
      mostrarClave(`Usuario "${r.usuario.usuario}" creado.`, r.password_temporal);
      cargarUsuarios();
    } catch (err) { toast(mensaje(err, 'No se pudo crear el usuario'), 5000); }
  });
  $('#listaUsuarios').addEventListener('click', e => {
    const b = e.target.closest('[data-a]'); if (!b) return;
    const u = ($('#listaUsuarios').usuarios || []).find(x => x.id === +b.closest('[data-id]').dataset.id); if (!u) return;
    const accion = async () => {
      try {
        if (b.dataset.a === 'restablecer') {
          const r = await api('POST', `/api/usuarios/${u.id}/restablecer`);
          mostrarClave(`Nueva contraseña temporal para "${u.usuario}". Sus sesiones abiertas se cerraron.`, r.password_temporal);
        } else {
          const cambio = b.dataset.a === 'rol' ? { rol: u.rol === 'admin' ? 'vendedor' : 'admin' } : { activo: !u.activo };
          await api('PUT', `/api/usuarios/${u.id}`, { nombre: u.nombre, rol: u.rol, activo: u.activo, ...cambio });
          toast('Usuario actualizado');
        }
        cargarUsuarios();
      } catch (err) { toast(mensaje(err, 'No se pudo actualizar'), 5000); }
    };
    arm(b, accion, b.dataset.a === 'restablecer' ? '¿Restablecer?' : '¿Confirmar?');
  });

  // ---------- empresas (superadmin)
  $('#fEmpresa').addEventListener('submit', async e => {
    e.preventDefault();
    const f = e.target;
    try {
      const r = await api('POST', '/api/admin/empresas', {
        nombre: f.nombre.value.trim(), slug: f.slug.value.trim().toLowerCase(),
        admin: { usuario: f.admin_usuario.value.trim(), nombre: f.admin_nombre.value.trim() },
      });
      f.reset(); f.closest('details').open = false;
      mostrarClave(`Empresa "${r.empresa.nombre}" creada. Administrador: "${r.admin.usuario}".`, r.password_temporal);
      cargarEmpresas();
    } catch (err) { toast(mensaje(err, 'No se pudo crear la empresa'), 5000); }
  });
  $('#listaEmpresas').addEventListener('click', async e => {
    const lim = e.target.closest('[data-a="limite"]');
    if (lim) {
      const fila = lim.closest('[data-id]');
      const em = ($('#listaEmpresas').empresas || []).find(x => x.id === +fila.dataset.id); if (!em) return;
      const v = fila.querySelector('[data-limite]').value.trim();
      try {
        await api('PUT', `/api/admin/empresas/${em.id}`, { nombre: em.nombre, slug: em.slug, activa: em.activa, lecturas_limite_mensual: v === '' ? null : parseInt(v, 10) });
        toast('Límite de lecturas guardado'); cargarEmpresas();
      } catch (err) { toast(mensaje(err, 'No se pudo guardar el límite'), 5000); }
      return;
    }
    const b = e.target.closest('[data-a="activa"]'); if (!b) return;
    const em = ($('#listaEmpresas').empresas || []).find(x => x.id === +b.closest('[data-id]').dataset.id); if (!em) return;
    arm(b, async () => {
      try {
        await api('PUT', `/api/admin/empresas/${em.id}`, { nombre: em.nombre, slug: em.slug, activa: !em.activa });
        toast(em.activa ? 'Empresa desactivada: sus usuarios ya no pueden entrar' : 'Empresa activada');
        cargarEmpresas();
      } catch (err) { toast(mensaje(err, 'No se pudo actualizar la empresa'), 5000); }
    }, '¿Confirmar?');
  });

  // ---------- hoja de contraseña temporal
  $('#hcCopiar').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText($('#hcClave').textContent); toast('Contraseña copiada'); }
    catch (e) { toast('No se pudo copiar: selecciónela y cópiela a mano.'); }
  });
  $('#hcCerrar').addEventListener('click', () => { $('#hojaClave').classList.remove('on'); $('#hcClave').textContent = ''; });

  // ---------- apariencia y sesión
  $('#tema').addEventListener('change', e => { LS.set('av_tema', e.target.value); aplicarTema(e.target.value); });
  $('#logout').addEventListener('click', () => onCerrarSesion());
}
