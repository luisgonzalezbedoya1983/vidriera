// Leer una cotización desde una foto o un PDF: reducir la foto en el navegador, subirla, esperar la
// lectura (consulta cada 2 s), revisar los ítems y llevarlos al catálogo o a una cotización nueva.
import { api, ErrorApi, subirFormulario } from './api.js';
import { blank, estado, itemVacio } from './estado.js';
import { abrir } from './editor.js';
import { leerPesos, miles, money } from './formato.js';
import { $, $$, h, toast, vista } from './ui.js';

const CALIDAD_JPEG = 0.85;
const MENSAJES = ['Leyendo la cotización…', 'Separando detalle y medidas…', 'Revisando los valores…', 'Casi listo…'];
let cfg = null;
let lectura = null;     // { id, resultado }
let sondeo = null;

/* ------------------------------------------------------------------ cupo y botones */
export async function cargarConfigLecturas() {
  try { cfg = await api('GET', '/api/lecturas/config'); }
  catch (e) { cfg = null; }
  const habilitada = !!(cfg && cfg.habilitada && cfg.restantes > 0);
  let texto = '';
  if (!cfg) texto = '';
  else if (!cfg.habilitada) texto = cfg.motivo || 'La lectura de fotos no está configurada.';
  else if (cfg.restantes <= 0) texto = `Ya usó las ${cfg.limite_mensual} lecturas de este mes. El cupo se renueva el próximo mes.`;
  else texto = `Te quedan ${cfg.restantes} lectura${cfg.restantes === 1 ? '' : 's'} este mes.`;
  $$('[data-cupo]').forEach(el => { el.textContent = texto; });
  $$('[data-leer]').forEach(b => { b.disabled = !habilitada; b.title = habilitada ? '' : texto; });
  for (const id of ['#leCamara', '#leArchivo']) $(id).disabled = !habilitada;
}

function mostrar(paso) {
  for (const [id, p] of [['#leElegir', 'elegir'], ['#leProgreso', 'progreso'], ['#leRevision', 'revision']]) $(id).hidden = p !== paso;
}

function abrirHoja() {
  if (!lectura) mostrar('elegir');
  $('#hojaLectura').classList.add('on');
  cargarConfigLecturas();
}

function cerrarHoja() { $('#hojaLectura').classList.remove('on'); }

/* ------------------------------------------------------------------ reducir la foto */
async function cargarImagen(file) {
  if ('createImageBitmap' in window) {
    try { return await createImageBitmap(file); } catch (e) { /* p. ej. HEIC en algunos navegadores: se intenta con <img> */ }
  }
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    return img;
  } finally { setTimeout(() => URL.revokeObjectURL(url), 0); }
}

/** Lado largo ≤ max_lado y JPEG 0,85: menos peso y costo; convierte también el HEIC del iPhone. PDF tal cual. */
async function prepararArchivo(file) {
  if (file.type === 'application/pdf') return file;
  const img = await cargarImagen(file);
  const ancho = img.width, alto = img.height, max = (cfg && cfg.max_lado) || 1568;
  const k = Math.min(1, max / Math.max(ancho, alto));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(ancho * k); canvas.height = Math.round(alto * k);
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, canvas.width, canvas.height); // PNG con transparencia
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
  if (img.close) img.close();
  const blob = await new Promise((ok, falla) => canvas.toBlob(b => (b ? ok(b) : falla(new Error('canvas'))), 'image/jpeg', CALIDAD_JPEG));
  return new File([blob], 'cotizacion.jpg', { type: 'image/jpeg' });
}

/* ------------------------------------------------------------------ subir y esperar */
async function leer(file) {
  if (!file) return;
  const maximo = (cfg && cfg.max_bytes) || 8 * 1024 * 1024;
  mostrar('progreso');
  $('#leMensaje').textContent = 'Preparando la imagen…';
  let archivo;
  try { archivo = await prepararArchivo(file); }
  catch (e) { toast('No se pudo abrir esa imagen. Pruebe con otra foto (JPEG o PNG) o un PDF.', 5000); mostrar('elegir'); return; }
  if (archivo.size > maximo) { toast(`El archivo supera ${Math.round(maximo / 1048576)} MB.`, 5000); mostrar('elegir'); return; }
  $('#leMensaje').textContent = 'Subiendo…';
  try {
    const datos = new FormData();
    datos.append('archivo', archivo, archivo.name);
    const r = await subirFormulario('/api/lecturas', datos);
    esperar(r.id);
  } catch (err) {
    toast(err instanceof ErrorApi ? err.message : 'No se pudo enviar el archivo.', 6000);
    mostrar('elegir'); cargarConfigLecturas();
  }
}

function esperar(id) {
  let n = 0;
  const inicio = Date.now();
  clearInterval(sondeo);
  sondeo = setInterval(async () => {
    $('#leMensaje').textContent = MENSAJES[Math.min(MENSAJES.length - 1, Math.floor(n++ / 4))];
    try {
      const r = await api('GET', `/api/lecturas/${id}`);
      if (r.estado === 'procesando' && Date.now() - inicio < 3 * 60 * 1000) return;
      clearInterval(sondeo);
      cargarConfigLecturas();
      if (r.estado === 'lista') { lectura = r; pintarRevision(); }
      else { toast(r.error || 'No se pudo leer el archivo. Intente de nuevo.', 6000); mostrar('elegir'); }
    } catch (err) {
      if (err.estado === 401) clearInterval(sondeo);
    }
  }, 2000);
}

/* ------------------------------------------------------------------ revisión */
function pintarRevision() {
  const r = lectura.resultado;
  mostrar('revision');
  $('#leEncabezado').textContent = [
    r.cliente && `Cliente: ${r.cliente}`, r.empresa && `Empresa: ${r.empresa}`, r.fecha && `Fecha: ${r.fecha}`, r.emisor && `Emisor: ${r.emisor}`,
  ].filter(Boolean).join(' · ') || 'No se leyeron datos del cliente.';
  $('#leAdvertencias').replaceChildren(...r.advertencias.map(a => h('p', { class: 'lec-aviso' }, '⚠ ' + a)));
  $('#leItems').replaceChildren(...(r.items.length ? r.items.map(itemRevision) : [h('p', { class: 'empty' }, 'No se encontraron ítems.')]));
  $('#leTotales').replaceChildren(...(r.totales.length
    ? [h('p', { class: 'nota' }, 'Totales leídos: ' + r.totales.map(t => `${t.etiqueta} ${t.valor !== null ? money(t.valor) : '(ilegible)'}`).join(' · '))]
    : []));
}

function itemRevision(it, i) {
  const c = it.catalogo;
  const baja = it.confianza === 'baja';
  return h('div', { class: 'lec-item' + (baja ? ' baja' : ''), dataset: { i } },
    h('label', { class: 'chk' }, h('input', { type: 'checkbox', dataset: { c: 'agregar' }, checked: !!it.detalle.trim() && !(c && c.ignorado) }), ` Agregar al catálogo (ítem ${i + 1})`),
    baja ? h('p', { class: 'lec-aviso' }, 'Lectura poco segura' + (it.nota ? `: ${it.nota}` : '') + '. Revise.') : (it.nota ? h('p', { class: 'lec-existe' }, it.nota) : null),
    h('label', {}, 'Detalle', h('textarea', { dataset: { c: 'detalle' }, rows: 3, maxlength: 2000, value: it.detalle })),
    h('label', {}, 'Medidas / cantidad', h('textarea', { dataset: { c: 'medidas' }, rows: 2, maxlength: 3000, value: [it.medidas, it.cantidad && !it.medidas.includes(it.cantidad) ? `Cant. ${it.cantidad}` : ''].filter(Boolean).join('\n') })),
    h('label', {}, 'Precio base', h('input', { dataset: { c: 'precio' }, inputmode: 'numeric', autocomplete: 'off', value: miles(it.valor), placeholder: 'sin valor' })),
    c && !c.ignorado ? h('p', { class: 'lec-existe' }, `Ya existe en el catálogo (precio base actual ${c.precio_base !== null ? money(c.precio_base) : 'sin definir'}).`) : null,
    c && !c.ignorado ? h('label', { class: 'chk' }, h('input', { type: 'checkbox', dataset: { c: 'actualizar' } }), ' Actualizar su precio base') : null,
    c && c.ignorado ? h('p', { class: 'lec-aviso' }, 'Este producto fue eliminado del catálogo.') : null,
    c && c.ignorado ? h('label', { class: 'chk' }, h('input', { type: 'checkbox', dataset: { c: 'reactivar' } }), ' Volver a agregarlo') : null,
  );
}

function leerRevision() {
  return $$('#leItems .lec-item').map(el => {
    const campo = n => el.querySelector(`[data-c="${n}"]`);
    return {
      agregar: campo('agregar').checked,
      detalle: campo('detalle').value.trim(),
      medidas: campo('medidas').value,
      precio: leerPesos(campo('precio').value),
      actualizar: !!(campo('actualizar') && campo('actualizar').checked),
      reactivar: !!(campo('reactivar') && campo('reactivar').checked),
    };
  });
}

async function agregarAlCatalogo(b) {
  const items = leerRevision().filter(x => x.agregar && x.detalle.length >= 3)
    .map(x => ({ detalle: x.detalle, precio_base: x.precio, actualizar_precio: x.actualizar, reactivar: x.reactivar }));
  if (!items.length) { toast('Marque al menos un ítem con detalle.'); return; }
  b.disabled = true;
  try {
    const res = await api('POST', `/api/lecturas/${lectura.id}/catalogo`, { items });
    const cuenta = t => res.filter(x => x.resultado === t).length;
    const partes = [
      cuenta('creado') && `${cuenta('creado')} agregado(s)`,
      cuenta('precio_actualizado') && `${cuenta('precio_actualizado')} con precio actualizado`,
      cuenta('reactivado') && `${cuenta('reactivado')} recuperado(s)`,
      cuenta('ya_existe') && `${cuenta('ya_existe')} ya estaban`,
      cuenta('ignorado') && `${cuenta('ignorado')} eliminado(s) sin cambios`,
    ].filter(Boolean);
    toast('Catálogo: ' + partes.join(', '), 5000);
    lectura = await api('GET', `/api/lecturas/${lectura.id}`); // refresca "ya existe"
    pintarRevision();
  } catch (err) { toast(err instanceof ErrorApi ? err.message : 'No se pudo agregar al catálogo', 5000); }
  finally { b.disabled = false; }
}

function crearCotizacion() {
  const r = lectura.resultado;
  const items = leerRevision().filter(x => x.detalle || x.medidas || x.precio !== null)
    .map(x => ({ detalle: x.detalle, cantidad: x.medidas, valor: x.precio }));
  const nueva = blank();
  Object.assign(nueva, { cliente: r.cliente || '', empresa: r.empresa || '', items: items.length ? items : [itemVacio()] });
  const sigue = () => { abrir(nueva, { sucia: true }); cerrarHoja(); vista('ed'); toast('Borrador nuevo con los ítems leídos: revíselo y toque Guardar.', 5000); };
  if (estado.dirty) {
    const b = $('#leCotizacion');
    if (b.dataset.confirmar) { delete b.dataset.confirmar; b.textContent = 'Crear cotización con estos ítems'; sigue(); return; }
    b.dataset.confirmar = '1'; b.textContent = 'Hay cambios sin guardar: toque otra vez para descartarlos';
    setTimeout(() => { delete b.dataset.confirmar; b.textContent = 'Crear cotización con estos ítems'; }, 4000);
    return;
  }
  sigue();
}

/* ------------------------------------------------------------------ eventos */
export function iniciarLecturas() {
  document.addEventListener('click', e => { const b = e.target.closest('[data-leer]'); if (b && !b.disabled) abrirHoja(); });
  $('#leCerrar').addEventListener('click', cerrarHoja);
  $('#hojaLectura').addEventListener('click', e => { if (e.target.id === 'hojaLectura') cerrarHoja(); });
  for (const id of ['#leCamara', '#leArchivo']) {
    $(id).addEventListener('change', e => { const f = e.target.files[0]; e.target.value = ''; leer(f); });
  }
  $('#leCatalogo').addEventListener('click', e => agregarAlCatalogo(e.currentTarget));
  $('#leCotizacion').addEventListener('click', crearCotizacion);
  $('#leOtra').addEventListener('click', () => { lectura = null; mostrar('elegir'); });
}

/** Al cerrar sesión: no deja la lectura de otra persona en pantalla. */
export function limpiarLecturas() { clearInterval(sondeo); lectura = null; mostrar('elegir'); cerrarHoja(); }
