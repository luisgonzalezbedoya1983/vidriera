// Pestaña "Cotización": formulario, ítems, totales, condiciones, formato del PDF y versiones enviadas.
import { api, ErrorApi } from './api.js';
import { mostrarPdf } from './compartir.js';
import { blank, desdeServidor, estado, guardarBorrador, paraEnviar } from './estado.js';
import { MES, hayTotalesFijos, leerPesos, m2, miles, money, numTxt, pad2, subtotalDesactualizado, sumaItems, totalAutomatico, totalMostrado, totalPrincipal } from './formato.js';
import { MAX_CANTIDAD, itemConTexto, itemVacio, subtotal } from './items.js';
import { conSugerencia, medidasDe, sinMedidas } from './medidas.js';
import { PLANTILLAS } from './pdf/index.js';
import { conectarSugerencias } from './sugerencias.js';
import { $, $$, arm, h, toast } from './ui.js';

const pistas = new WeakMap(); // ítem -> { valor, etiqueta } sugerido por el catálogo (no se guarda)
const revisar = new WeakMap(); // ítem leído de una factura -> { confianza, nota } hasta que la persona lo edite
let montosTocados = false;    // se cambiaron cantidades, valores o ítems desde que se abrió
let quitado = null;           // para "Deshacer" al quitar un ítem
let alGuardar = () => {};

const DUDA = { baja: 'poco segura', media: 'con dudas' };
const q = () => estado.q;

function tocar() {
  estado.dirty = true; estado.ediciones++;
  guardarBorrador(); totales(); info();
}

/** Cambió algo que mueve la suma de los ítems. */
function tocarMontos() { montosTocados = true; tocar(); }

export function info() {
  const e = $('#edInfo'); const x = q();
  const partes = [];
  if (x.id) {
    partes.push('Editando la cotización guardada ', h('b', {}, `N° ${numTxt(x.numero)}`));
    if (x.proyecto) partes.push(' · ' + x.proyecto);
    if (estado.dirty) partes.push(' · ', h('span', { class: 'aviso' }, 'cambios sin guardar'));
  } else {
    partes.push('Cotización nueva');
    if (estado.dirty) partes.push(' ', h('span', { class: 'aviso' }, '· sin guardar'));
  }
  e.replaceChildren(...partes);
}

export function totales() {
  const x = q();
  $('#totBig').textContent = money(totalPrincipal(x));
  $('#totBar').textContent = money(totalMostrado(x));
  $('#totBar').classList.toggle('largo', $('#totBar').textContent.length > 12);
  $('#barLbl').textContent = x.numero ? 'Total · N° ' + numTxt(x.numero) : 'Total';
  // Subtotal, descuento, IVA y total de una factura son fijos: no se recalculan al editar los ítems.
  const viejo = subtotalDesactualizado(x);
  $('#avisoTotales').hidden = !(hayTotalesFijos(x) && (viejo || montosTocados));
  $('#avisoTotalesSuma').textContent = `Suma de los ítems: ${money(sumaItems(x.items))}.`;
  $('#totalesRevisados').hidden = viejo;
}

/* ------------------------------------------------------------------ pintar */
export function pintar() {
  const x = q();
  $$('[data-k]').forEach(el => { el.value = x[el.dataset.k] ?? ''; });
  pintarItems(); pintarTotales(); pintarPlantillasCond(); pintarFormato(); pintarTextos();
  totales(); info(); cargarVersiones();
}

const textoSubtotal = it => { const s = subtotal(it); return s === null ? '—' : money(s); };

function pintarItems() {
  $('#items').replaceChildren(...q().items.map((it, i) => {
    const pista = pistas.get(it);
    const duda = revisar.get(it);
    return h('div', { class: 'item' + (duda ? ' revisar' : ''), dataset: { i } },
      h('div', { class: 'ihead' }, h('b', {}, `Ítem ${i + 1}`), h('span', { class: 'tools' },
        h('button', { class: 'btn sm', type: 'button', dataset: { a: 'up' }, 'aria-label': 'Subir' }, '↑'),
        h('button', { class: 'btn sm', type: 'button', dataset: { a: 'down' }, 'aria-label': 'Bajar' }, '↓'),
        h('button', { class: 'btn sm', type: 'button', dataset: { a: 'dup' } }, 'Duplicar'),
        h('button', { class: 'btn sm danger', type: 'button', dataset: { a: 'del' } }, 'Quitar'))),
      duda ? h('p', { class: 'lec-aviso' }, `Lectura ${DUDA[duda.confianza] || 'por revisar'}${duda.nota ? ': ' + duda.nota : ''}`) : null,
      h('label', {}, 'Detalle ', h('small', {}, 'incluya aquí las medidas, una por línea'), h('textarea', { id: `det-${i}`, dataset: { f: 'detalle' }, rows: 6, maxlength: 6000, autocomplete: 'off', placeholder: 'Ventanería en aluminio ref 8025 color negro, vidrio laminado 3+3 incoloro\n2.90x3.40=1', value: it.detalle })),
      h('button', { class: 'link', type: 'button', dataset: { a: 'm2' } }, 'Sumar m² de las medidas del detalle'),
      h('div', { class: 'montos' },
        h('label', {}, 'Cantidad', h('input', { dataset: { f: 'cantidad' }, inputmode: 'numeric', autocomplete: 'off', maxlength: 6, value: String(it.cantidad) })),
        h('label', {}, 'Valor unitario', h('input', { dataset: { f: 'valor_unitario' }, inputmode: 'numeric', autocomplete: 'off', placeholder: '0', value: miles(it.valor_unitario) })),
        h('div', { class: 'subt' }, h('span', {}, 'Subtotal'), h('output', {}, textoSubtotal(it)))),
      pista && pista.valor !== it.valor_unitario
        ? h('div', { class: 'pista' }, `${pista.etiqueta}: ${money(pista.valor)}`, h('button', { class: 'btn sm', type: 'button', dataset: { a: 'pista' } }, 'Usar este valor'))
        : null,
    );
  }));
}

function pintarTotales() {
  const x = q(), manual = x.total_manual !== null && x.total_manual !== undefined;
  $('#manChk').checked = manual; $('#manBox').hidden = !manual; $('#manIn').value = manual ? miles(x.total_manual) : '';
  $('#mostrarTotal').checked = x.mostrar_total !== false;
  pintarTotalesExtra();
}

function pintarTotalesExtra() {
  $('#totalesExtra').replaceChildren(...q().totales_extra.map((t, i) => h('div', { class: 'alt', dataset: { t: i } },
    h('label', {}, 'Etiqueta', h('input', { dataset: { te: 'etiqueta' }, maxlength: 120, placeholder: 'TOTAL CON VIDRIO ESPEJO', value: t.etiqueta })),
    h('label', {}, 'Valor', h('input', { dataset: { te: 'valor' }, inputmode: 'numeric', autocomplete: 'off', placeholder: '0', value: miles(t.valor) })),
    h('button', { class: 'btn sm danger', type: 'button', dataset: { a: 'quitarTotal' } }, 'Quitar'),
    h('label', { class: 'chk' }, h('input', { type: 'checkbox', dataset: { te: 'antes_del_total' }, checked: !!t.antes_del_total }), 'Va antes del TOTAL'),
  )));
}

function pintarPlantillasCond() {
  const plantillas = estado.cfg.plantillas_condiciones || [];
  $('#plantillasCond').replaceChildren(...plantillas.map((p, i) =>
    h('button', { class: 'btn sm', type: 'button', dataset: { p: i } }, 'Aplicar: ' + p.nombre)));
}

function pintarFormato() {
  const x = q(), cfg = estado.cfg;
  const sel = $('#plantillaPdf');
  sel.replaceChildren(
    h('option', { value: '' }, `La de Ajustes (${PLANTILLAS[cfg.plantilla_pdf]?.nombre || cfg.plantilla_pdf})`),
    ...Object.entries(PLANTILLAS).map(([k, p]) => h('option', { value: k }, p.nombre)));
  sel.value = x.plantilla_pdf || '';
  const dias = $('#diasValidez');
  dias.placeholder = String(cfg.dias_validez);
  dias.value = x.dias_validez ?? '';
}

function pintarTextos() {
  const x = q(), cfg = estado.cfg;
  $('#textosCot').replaceChildren(...estado.esquema.map(c => h('label', {},
    c.etiqueta, c.grupo === 'profesional' ? h('small', {}, ' (plantilla profesional)') : null,
    h('input', { dataset: { tx: c.clave }, maxlength: Math.min(c.maximo, 300), placeholder: cfg.textos[c.clave] ?? c.por_defecto, value: x.textos[c.clave] ?? '' }))));
  const n = Object.keys(x.textos).length;
  $('#textosBox summary').textContent = 'Personalizar textos de esta cotización' + (n ? ` (${n} cambiado${n > 1 ? 's' : ''})` : '');
}

/* ------------------------------------------------------------------ versiones */
export async function cargarVersiones() {
  const x = q();
  const card = $('#versionesCard');
  if (!x.id) { card.hidden = true; return; }
  const id = x.id;
  try {
    const vs = await api('GET', `/api/cotizaciones/${id}/versiones`);
    if (q().id !== id) return;
    card.hidden = !vs.length;
    $('#versiones').replaceChildren(...vs.map(v => {
      const f = new Date(v.creada_en); // hora local del celular
      const fecha = `${f.getDate()} ${MES[f.getMonth()]} ${f.getFullYear()}, ${pad2(f.getHours())}:${pad2(f.getMinutes())}`;
      return h('div', { class: 'ver' },
        h('div', {}, h('b', {}, `Versión ${v.numero} · ${money(v.total)}`), `${fecha} · ${PLANTILLAS[v.plantilla]?.nombre || v.plantilla}`),
        h('button', { class: 'btn sm', type: 'button', dataset: { v: v.id } }, 'Descargar'));
    }));
  } catch (e) { card.hidden = true; }
}

/* ------------------------------------------------------------------ guardar y PDF */
export async function guardar({ silencioso = false } = {}) {
  const x = q();
  const incompleto = x.totales_extra.find(t => !t.etiqueta.trim() || t.valor === null);
  if (incompleto) { toast('Complete la etiqueta y el valor de cada total alternativo (o quítelo).', 4000); return false; }
  if (x.mostrar_total === false && x.totales_extra.every(t => t.antes_del_total)) { toast('Si oculta la fila TOTAL, agregue al menos un total alternativo.', 4000); return false; }
  const antes = estado.ediciones;
  try {
    const r = x.id
      ? await api('PUT', `/api/cotizaciones/${x.id}`, { ...paraEnviar(x), version: x.version })
      : await api('POST', '/api/cotizaciones', paraEnviar(x));
    Object.assign(x, { id: r.id, numero: r.numero, version: r.version, envios: r.envios });
    if (estado.ediciones === antes) estado.dirty = false;
    guardarBorrador(); info(); totales();
    if (!silencioso) toast(`Guardada como N° ${numTxt(r.numero)}`);
    alGuardar();
    return true;
  } catch (err) {
    toast(err instanceof ErrorApi ? err.message : 'No se pudo guardar. Revise la conexión e intente de nuevo.', err.estado === 409 ? 8000 : 4500);
    return false;
  }
}

async function generarPdf(b) {
  const x = q();
  if (b.disabled) return;
  if (!x.items.some(itemConTexto)) { toast('Agregue al menos un ítem'); return; }
  b.disabled = true; b.textContent = 'Generando…';
  try {
    if (estado.dirty || !x.id) { if (!(await guardar({ silencioso: true }))) return; }
    const v = await api('POST', `/api/cotizaciones/${x.id}/versiones`);
    x.envios = v.numero; guardarBorrador();
    await mostrarPdf(v);
    cargarVersiones(); alGuardar();
  } catch (err) {
    console.error(err);
    toast(err instanceof ErrorApi ? err.message : 'No se pudo generar el PDF', 4500);
  } finally {
    b.disabled = false; b.textContent = 'Generar PDF';
  }
}

/* ------------------------------------------------------------------ abrir / nueva */
export function abrir(nueva, { sucia = false, avisos = null } = {}) {
  estado.q = nueva; estado.dirty = sucia; estado.ediciones++; montosTocados = false;
  pintarAvisosLectura(avisos);
  guardarBorrador(); pintar(); scrollTo(0, 0);
}

/** Avisos de un borrador creado desde una lectura: se ven arriba y en cada ítem dudoso; no se guardan. */
export function pintarAvisosLectura(avisos) {
  const caja = $('#avisoLectura');
  caja.hidden = !avisos;
  if (!avisos) { $('#avisoLista').replaceChildren(); return; }
  for (const a of avisos.items) { const it = q().items[a.indice]; if (it) revisar.set(it, a); }
  const textos = [
    ...avisos.totales, ...avisos.advertencias,
    ...avisos.items.map(a => `Ítem ${a.indice + 1}: lectura ${DUDA[a.confianza] || 'por revisar'}${a.nota ? ': ' + a.nota : ''}`),
  ];
  $('#avisoLista').replaceChildren(...(textos.length ? textos : ['Compare los datos con el documento original.']).map(t => h('li', {}, t)));
  caja.open = true;
}

function itemRevisado(it, tarjeta) {
  if (!revisar.delete(it) || !tarjeta) return;
  tarjeta.classList.remove('revisar');
  tarjeta.querySelector('.lec-aviso')?.remove();
}

export function abrirDelServidor(c) { abrir(desdeServidor(c)); }

/** Cantidad: solo enteros desde 1. Lo que no sea entero se corrige en el momento (las medidas van en el detalle). */
function leerCantidad(el) {
  const t = el.value.trim();
  if (!t) return 1; // vacío mientras escribe; al salir del campo queda 1
  const n = Math.min(Number((/^[0-9]+/.exec(t) || ['1'])[0]), MAX_CANTIDAD);
  if (!/^[0-9]+$/.test(t) || n < 1) {
    el.value = String(Math.max(1, n));
    toast('La cantidad es un número entero desde 1. Las medidas van en el detalle.', 4000);
  }
  return Math.max(1, n);
}

/* ------------------------------------------------------------------ eventos */
export function iniciarEditor({ onGuardar }) {
  alGuardar = onGuardar || alGuardar;
  const ed = $('#vEd');

  ed.addEventListener('input', e => {
    const el = e.target, x = q();
    if (el.dataset.k) { x[el.dataset.k] = el.value; tocar(); return; }
    if (el.dataset.f) {
      const it = x.items[+el.closest('.item').dataset.i];
      const tarjeta = el.closest('.item');
      itemRevisado(it, tarjeta);
      if (el.dataset.f === 'detalle') { it.detalle = el.value; tocar(); return; }
      if (el.dataset.f === 'cantidad') it.cantidad = leerCantidad(el);
      else it.valor_unitario = leerPesos(el.value);
      tarjeta.querySelector('output').textContent = textoSubtotal(it);
      tocarMontos(); return;
    }
    if (el.dataset.te) {
      const t = x.totales_extra[+el.closest('.alt').dataset.t];
      t[el.dataset.te] = el.dataset.te === 'valor' ? leerPesos(el.value) : el.type === 'checkbox' ? el.checked : el.value;
      tocar(); return;
    }
    if (el.dataset.tx) {
      const clave = el.dataset.tx, v = el.value;
      if (!v || v === estado.cfg.textos[clave]) delete x.textos[clave]; else x.textos[clave] = v;
      tocar(); return;
    }
    if (el.id === 'manIn') { x.total_manual = leerPesos(el.value); tocar(); return; }
    if (el.id === 'diasValidez') { const n = parseInt(el.value, 10); x.dias_validez = n >= 1 && n <= 365 ? n : null; tocar(); }
  });
  ed.addEventListener('focusout', e => {
    const el = e.target;
    if (el.dataset.f === 'cantidad') el.value = String(q().items[+el.closest('.item').dataset.i].cantidad);
    if (el.dataset.f === 'valor_unitario' || el.dataset.te === 'valor' || el.id === 'manIn') el.value = miles(leerPesos(el.value));
    if (el.dataset.tx) pintarTextosResumen();
  });
  ed.addEventListener('change', e => {
    const el = e.target, x = q();
    if (el.id === 'manChk') {
      $('#manBox').hidden = !el.checked;
      x.total_manual = el.checked ? sumaItems(x.items) : null;
      $('#manIn').value = miles(x.total_manual); tocar();
    } else if (el.id === 'mostrarTotal') {
      x.mostrar_total = el.checked; tocar();
      if (!el.checked && x.totales_extra.every(t => t.antes_del_total)) toast('Agregue un total alternativo: el PDF necesita al menos un total.', 4000);
    } else if (el.id === 'plantillaPdf') { x.plantilla_pdf = el.value || null; tocar(); }
  });

  $('#items').addEventListener('click', e => {
    const b = e.target.closest('[data-a]'); if (!b) return;
    const i = +b.closest('.item').dataset.i, a = b.dataset.a, it = q().items;
    if (a === 'up' && i > 0) [it[i - 1], it[i]] = [it[i], it[i - 1]];
    else if (a === 'down' && i < it.length - 1) [it[i + 1], it[i]] = [it[i], it[i + 1]];
    else if (a === 'dup') it.splice(i + 1, 0, structuredClone(it[i]));
    else if (a === 'del') {
      quitado = { i, v: it[i] }; it.splice(i, 1); if (!it.length) it.push(itemVacio());
      toast('Ítem quitado', 5000, { texto: 'Deshacer', fn: () => { if (quitado) { q().items.splice(quitado.i, 0, quitado.v); quitado = null; pintarItems(); tocarMontos(); } } });
    } else if (a === 'm2') {
      const r = m2(medidasDe(it[i].detalle).join('\n')); // solo las medidas: "½ x ½" o "3x1" del perfil no cuentan
      if (!r.n) { toast('No encontré medidas tipo 2.90x3.40 en el detalle'); return; }
      // Solo informativo: no cambia cantidad ni valores. Si ya se había sumado, reemplaza esa línea.
      it[i].detalle = it[i].detalle.trimEnd().replace(/\n[0-9]+[.,][0-9]{2} m²$/, '') + '\n' + r.s.toFixed(2) + ' m²';
      toast(`Suma: ${r.s.toFixed(2)} m² (${r.n} medidas). Revise si alguna está en cm.`, 4000);
    } else if (a === 'pista') { const p = pistas.get(it[i]); if (p) it[i].valor_unitario = p.valor; pistas.delete(it[i]); }
    else return;
    pintarItems();
    if (['dup', 'del', 'pista'].includes(a)) tocarMontos(); else tocar();
  });

  conectarSugerencias($('#items'), (textarea, producto) => {
    const it = q().items[+textarea.closest('.item').dataset.i];
    it.detalle = conSugerencia(it.detalle, sinMedidas(producto.texto) || producto.texto); // conserva las medidas ya escritas
    itemRevisado(it, null);
    // Pista (no se rellena sola): primero el precio base; si no hay, el último valor cotizado.
    if (producto.precio_base !== null) pistas.set(it, { valor: producto.precio_base, etiqueta: 'Precio base unitario' });
    else if (producto.ultimo_valor !== null) pistas.set(it, { valor: producto.ultimo_valor, etiqueta: 'Último valor unitario' });
    else pistas.delete(it);
    pintarItems(); tocar();
    const nuevo = $(`#${textarea.id}`); if (nuevo) { nuevo.focus(); nuevo.setSelectionRange(nuevo.value.length, nuevo.value.length); }
  });

  $('#add').addEventListener('click', () => {
    q().items.push(itemVacio()); pintarItems(); tocar();
    const l = $$('#items .item').pop(); l.scrollIntoView({ behavior: 'smooth', block: 'center' }); l.querySelector('textarea').focus({ preventScroll: true });
  });
  $('#addTotal').addEventListener('click', () => {
    q().totales_extra.push({ etiqueta: '', valor: null, antes_del_total: false }); pintarTotalesExtra(); tocar();
    $$('#totalesExtra .alt').at(-1).querySelector('input').focus();
  });
  $('#totalesExtra').addEventListener('click', e => {
    const b = e.target.closest('[data-a="quitarTotal"]'); if (!b) return;
    q().totales_extra.splice(+b.closest('.alt').dataset.t, 1); pintarTotalesExtra(); tocar();
  });
  $('#totalAuto').addEventListener('click', () => {
    const x = q(), antes = { total_manual: x.total_manual, totales_extra: x.totales_extra, mostrar_total: x.mostrar_total };
    totalAutomatico(x); pintarTotales(); tocar();
    toast('Total automático: suma de los ítems', 6000, { texto: 'Deshacer', fn: () => { if (q() === x) { Object.assign(x, antes); pintarTotales(); tocar(); } } });
  });
  $('#totalesRevisados').addEventListener('click', () => { montosTocados = false; totales(); });
  $('#plantillasCond').addEventListener('click', e => {
    const b = e.target.closest('[data-p]'); if (!b) return;
    const p = estado.cfg.plantillas_condiciones[+b.dataset.p], x = q();
    const antes = { condiciones: x.condiciones, dias: x.dias_validez };
    x.condiciones = p.texto; if (p.dias_validez) x.dias_validez = p.dias_validez;
    $('[data-k="condiciones"]').value = x.condiciones; pintarFormato(); tocar();
    toast(`Condiciones: ${p.nombre}`, 5000, { texto: 'Deshacer', fn: () => { x.condiciones = antes.condiciones; x.dias_validez = antes.dias; $('[data-k="condiciones"]').value = x.condiciones; pintarFormato(); tocar(); } });
  });
  $('#textosReset').addEventListener('click', () => { q().textos = {}; pintarTextos(); tocar(); toast('Se usan los textos estándar'); });
  $('#versiones').addEventListener('click', async e => {
    const b = e.target.closest('[data-v]'); if (!b || b.disabled) return;
    b.disabled = true;
    try { await mostrarPdf(await api('GET', `/api/cotizaciones/${q().id}/versiones/${b.dataset.v}`)); }
    catch (err) { toast(err instanceof ErrorApi ? err.message : 'No se pudo generar el PDF'); }
    finally { b.disabled = false; }
  });
  $('#nueva').addEventListener('click', e => {
    const go = () => { abrir(blank()); toast('Cotización nueva'); };
    estado.dirty ? arm(e.target, go, '¿Descartar cambios?') : go();
  });
  $('#avisoCerrar').addEventListener('click', () => { $('#avisoLectura').hidden = true; });
  $('#guardar').addEventListener('click', () => guardar());
  $('#pdf').addEventListener('click', e => generarPdf(e.currentTarget));
}

function pintarTextosResumen() {
  const n = Object.keys(q().textos).length;
  $('#textosBox summary').textContent = 'Personalizar textos de esta cotización' + (n ? ` (${n} cambiado${n > 1 ? 's' : ''})` : '');
}

