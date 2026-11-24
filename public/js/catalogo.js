// Pestaña "Catálogo": buscar, editar, favorito, ocultar, eliminar y agregar productos a mano.
import { api, ErrorApi } from './api.js';
import { esAdmin } from './estado.js';
import { fFecha, leerPesos, miles, money } from './formato.js';
import { $, arm, debounce, h, toast } from './ui.js';

let productos = [];
let editando = null;

export async function cargarCatalogo() {
  const q = $('#buscarCat').value.trim();
  try {
    const r = await api('GET', `/api/catalogo?limit=200&incluir_ocultos=true${q ? '&q=' + encodeURIComponent(q) : ''}`);
    productos = r.items; pintar(q, r.total);
  } catch (err) {
    if (err.estado !== 401) $('#listaCat').replaceChildren(h('p', { class: 'empty' }, err.message));
  }
}

function pintar(q, total) {
  if (!productos.length) {
    $('#listaCat').replaceChildren(h('p', { class: 'empty' }, q ? 'Ningún producto coincide.' : 'El catálogo está vacío.'));
    return;
  }
  $('#listaCat').replaceChildren(...productos.map(p => p.id === editando ? formulario(p) : fila(p)),
    total > productos.length ? h('p', { class: 'empty' }, `Se muestran ${productos.length} de ${total}.`) : null);
}

function fila(p) {
  const meta = [
    p.veces_usado ? `Usado ${p.veces_usado} ${p.veces_usado === 1 ? 'vez' : 'veces'}` : 'Sin usar',
    p.ultimo_uso ? 'último uso ' + fFecha(p.ultimo_uso.slice(0, 10)) : '',
    p.precio_base !== null ? 'precio base unitario ' + money(p.precio_base) : '',
    p.ultimo_valor !== null ? 'último valor unitario ' + money(p.ultimo_valor) : '',
    p.origen === 'lectura' ? 'leído de una foto' : '',
  ].filter(Boolean).join(' · ');
  return h('div', { class: 'q', dataset: { id: p.id } },
    h('div', {}, h('div', { class: 'txt' }, p.favorito ? '★ ' : '', p.texto, p.oculto ? h('span', { class: 'etq' }, 'oculto') : null),
      h('div', { class: 'm' }, meta)),
    h('div', {}),
    h('div', { class: 'a' },
      h('button', { class: 'btn sm', type: 'button', dataset: { a: 'edit' } }, 'Editar'),
      h('button', { class: 'btn sm', type: 'button', dataset: { a: 'fav' }, 'aria-pressed': String(p.favorito) }, p.favorito ? '★ Favorito' : '☆ Favorito'),
      h('button', { class: 'btn sm', type: 'button', dataset: { a: 'hide' } }, p.oculto ? 'Mostrar en sugerencias' : 'Ocultar'),
      esAdmin() ? h('button', { class: 'btn sm danger', type: 'button', dataset: { a: 'rm' } }, 'Eliminar') : null));
}

function formulario(p) {
  return h('form', { class: 'q', dataset: { id: p.id } },
    h('label', { class: 'txt' }, 'Descripción ', h('small', {}, '(sin medidas: se quitan al guardar)'), h('textarea', { name: 'texto', rows: 4, maxlength: 6000, required: true, value: p.texto })),
    h('label', {}, 'Precio base (valor unitario)', h('input', { name: 'valor', inputmode: 'numeric', value: miles(p.precio_base) })),
    h('div', { class: 'a' },
      h('button', { class: 'btn sm pri', type: 'submit' }, 'Guardar'),
      h('button', { class: 'btn sm', type: 'button', dataset: { a: 'cancel' } }, 'Cancelar')));
}

async function actualizar(p, cambios) {
  const cuerpo = { texto: p.texto, ultimo_valor: p.ultimo_valor, precio_base: p.precio_base, favorito: p.favorito, oculto: p.oculto, ...cambios };
  await api('PUT', `/api/catalogo/${p.id}`, cuerpo);
}

export function iniciarCatalogo() {
  $('#buscarCat').addEventListener('input', debounce(cargarCatalogo, 250));
  $('#listaCat').addEventListener('click', async e => {
    const b = e.target.closest('[data-a]'); if (!b) return;
    const p = productos.find(x => x.id === +b.closest('[data-id]').dataset.id); if (!p) return;
    try {
      if (b.dataset.a === 'edit') { editando = p.id; pintar('', productos.length); $(`form[data-id="${p.id}"] textarea`).focus(); return; }
      if (b.dataset.a === 'cancel') { editando = null; pintar('', productos.length); return; }
      if (b.dataset.a === 'fav') await actualizar(p, { favorito: !p.favorito });
      else if (b.dataset.a === 'hide') { await actualizar(p, { oculto: !p.oculto }); toast(p.oculto ? 'Vuelve a aparecer en las sugerencias' : 'Ya no aparece en las sugerencias'); }
      else if (b.dataset.a === 'rm') {
        arm(b, async () => {
          try { await api('DELETE', `/api/catalogo/${p.id}`); toast('Producto eliminado: no volverá a aparecer solo'); cargarCatalogo(); }
          catch (err) { toast(err.message); }
        }, '¿Eliminar?');
        return;
      }
      cargarCatalogo();
    } catch (err) { toast(err instanceof ErrorApi ? err.message : 'No se pudo actualizar'); }
  });
  $('#listaCat').addEventListener('submit', async e => {
    e.preventDefault();
    const f = e.target, p = productos.find(x => x.id === +f.dataset.id);
    try {
      await actualizar(p, { texto: f.texto.value.trim(), precio_base: leerPesos(f.valor.value) });
      editando = null; toast('Producto actualizado'); cargarCatalogo();
    } catch (err) { toast(err instanceof ErrorApi ? err.message : 'No se pudo guardar', 4500); }
  });
  $('#fProd').addEventListener('submit', async e => {
    e.preventDefault();
    try {
      await api('POST', '/api/catalogo', { texto: $('#prodTexto').value.trim(), precio_base: leerPesos($('#prodValor').value) });
      $('#prodTexto').value = ''; $('#prodValor').value = '';
      toast('Producto agregado'); cargarCatalogo();
    } catch (err) { toast(err instanceof ErrorApi ? err.message : 'No se pudo agregar', 4500); }
  });
  $('#prodValor').addEventListener('focusout', e => { e.target.value = miles(leerPesos(e.target.value)); });
}
