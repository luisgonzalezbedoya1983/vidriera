// Pestaña "Guardadas": búsqueda en el servidor, abrir, usar como base y eliminar (borrado lógico).
import { api, ErrorApi } from './api.js';
import { blank, desdeServidor, estado, guardarBorrador } from './estado.js';
import { abrir, info, totales } from './editor.js';
import { fFecha, hoy, money } from './formato.js';
import { $, arm, debounce, h, toast, vista } from './ui.js';

let filas = [];

export async function cargarLista() {
  const q = $('#buscar').value.trim();
  try {
    const r = await api('GET', `/api/cotizaciones?limit=200${q ? '&q=' + encodeURIComponent(q) : ''}`);
    filas = r.items;
    if (!q) $('#cnt').textContent = r.total ? `(${r.total})` : '';
    pintar(q, r.total);
  } catch (err) {
    if (err.estado !== 401) $('#lista').replaceChildren(h('p', { class: 'empty' }, err.message));
  }
}

export async function actualizarContador() {
  try { const r = await api('GET', '/api/cotizaciones?limit=1'); $('#cnt').textContent = r.total ? `(${r.total})` : ''; }
  catch (e) { /* sin conexión: se deja como estaba */ }
}

function pintar(q, total) {
  if (!filas.length) {
    $('#lista').replaceChildren(h('p', { class: 'empty' }, q
      ? 'Ninguna cotización coincide con la búsqueda.'
      : 'Aún no hay cotizaciones guardadas. Al tocar “Guardar” o “Generar PDF” aparecen aquí.'));
    return;
  }
  const meta = x => [
    x.cedula ? 'C.C./NIT ' + x.cedula : '', x.empresa, x.proyecto, fFecha(x.fecha),
    x.envios ? `enviada ${x.envios} ${x.envios > 1 ? 'veces' : 'vez'}` : '',
  ].filter(Boolean).join(' · ');
  $('#lista').replaceChildren(...filas.map(x => h('div', { class: 'q', dataset: { id: x.id } },
    h('div', {}, h('div', { class: 'n' }, `N° ${x.numero_texto} · ${x.cliente || 'Sin nombre'}`), h('div', { class: 'm' }, meta(x))),
    h('div', { class: 'v' }, money(x.total_mostrado)),
    h('div', { class: 'a' },
      h('button', { class: 'btn sm pri', type: 'button', dataset: { a: 'open' } }, 'Abrir y editar'),
      h('button', { class: 'btn sm', type: 'button', dataset: { a: 'copy' } }, 'Usar como base'),
      h('button', { class: 'btn sm danger', type: 'button', dataset: { a: 'rm' } }, 'Eliminar')))),
  total > filas.length ? h('p', { class: 'empty' }, `Se muestran ${filas.length} de ${total}. Use la búsqueda para encontrar las demás.`) : null);
}

async function traer(id) { return desdeServidor(await api('GET', `/api/cotizaciones/${id}`)); }

export function iniciarLista() {
  $('#buscar').addEventListener('input', debounce(cargarLista, 250));
  $('#lista').addEventListener('click', async e => {
    const b = e.target.closest('[data-a]'); if (!b) return;
    const id = +b.closest('.q').dataset.id;
    const x = filas.find(f => f.id === id); if (!x) return;
    const descartar = estado.dirty && estado.q.id !== id;
    try {
      if (b.dataset.a === 'open') {
        const go = async () => { abrir(await traer(id)); vista('ed'); toast(`Editando N° ${x.numero_texto}: los cambios quedan en la misma cotización`, 3500); };
        descartar ? arm(b, () => go().catch(err => toast(err.message)), '¿Descartar la actual?') : await go();
      } else if (b.dataset.a === 'copy') {
        const go = async () => {
          const base = await traer(id), nueva = blank();
          Object.assign(nueva, {
            ...base, id: null, numero: null, version: null, envios: 0, lectura_id: null, fecha: hoy(), cliente: '', empresa: '', cedula: '',
            items: structuredClone(base.items), totales_extra: structuredClone(base.totales_extra), textos: { ...base.textos },
          });
          abrir(nueva, { sucia: true }); vista('ed'); toast('Copia lista: cambie el cliente y los ítems', 3500);
        };
        estado.dirty ? arm(b, () => go().catch(err => toast(err.message)), '¿Descartar la actual?') : await go();
      } else if (b.dataset.a === 'rm') {
        arm(b, async () => {
          try {
            await api('DELETE', `/api/cotizaciones/${id}`);
            if (estado.q.id === id) { Object.assign(estado.q, { id: null, numero: null, version: null, envios: 0 }); estado.dirty = true; guardarBorrador(); info(); totales(); }
            toast('Cotización eliminada'); cargarLista();
          } catch (err) { toast(err instanceof ErrorApi ? err.message : 'No se pudo eliminar'); }
        }, '¿Eliminar?');
      }
    } catch (err) { toast(err instanceof ErrorApi ? err.message : 'No se pudo abrir la cotización'); }
  });
}
