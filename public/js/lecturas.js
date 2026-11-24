// Leer una cotización desde una foto o un PDF: reducir la foto en el navegador, subirla, esperar la
// lectura (consulta cada 2 s) y, según el modo:
//   catalogo: revisar los ítems y llevarlos al catálogo (o a una cotización nueva);
//   borrador: ir directo al editor con un borrador nuevo lleno (factura o cotización manual).
import { api, ErrorApi, subirFormulario } from './api.js';
import { itemDeLectura, lecturaABorrador } from './borrador.js';
import { estado } from './estado.js';
import { abrir } from './editor.js';
import { hoy, leerPesos, miles, money } from './formato.js';
import { cantidadValida } from './items.js';
import { sinMedidas } from './medidas.js';
import { $, $$, arm, h, toast, vista } from './ui.js';

const CALIDAD_JPEG = 0.85;
const MENSAJES = ['Leyendo el documento…', 'Separando detalle y medidas…', 'Revisando los valores…', 'Casi listo…'];
let cfg = null;
let lectura = null;     // { id, resultado }
let sondeo = null;
let modo = 'catalogo';
let enCurso = false;       // hay una lectura subiendo o procesándose
let edicionesAlAbrir = 0;  // para no pisar lo que se escriba mientras se lee

const TEXTOS = {
  catalogo: ['Leer cotización desde foto', 'Tome una foto de una cotización (impresa o a mano) o elija una imagen o un PDF. Los ítems leídos se pueden revisar antes de guardarlos.'],
  borrador: ['Crear desde factura o cotización manual', 'Tome una foto de la factura o cotización (talonario, letra de mano o impresa) o elija una imagen o un PDF. Se crea un borrador en el editor: usted lo revisa y lo guarda.'],
};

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
  $$('[data-leer], [data-leer-borrador]').forEach(b => { b.disabled = !habilitada; b.title = habilitada ? '' : texto; });
  $('#facturaNota').hidden = habilitada || !texto; $('#facturaNota').textContent = texto;
  for (const id of ['#leCamara', '#leArchivo']) $(id).disabled = !habilitada;
}

function mostrar(paso) {
  for (const [id, p] of [['#leElegir', 'elegir'], ['#leProgreso', 'progreso'], ['#leRevision', 'revision']]) $(id).hidden = p !== paso;
}

export function abrirHoja({ modo: nuevo = 'catalogo' } = {}) {
  if (enCurso) { $('#hojaLectura').classList.add('on'); return; } // ya se está leyendo un documento
  if (nuevo !== modo) lectura = null;
  modo = nuevo;
  edicionesAlAbrir = estado.ediciones;
  [$('#leT').textContent, $('#leExplica').textContent] = TEXTOS[modo];
  mostrar(lectura && modo === 'catalogo' ? 'revision' : 'elegir');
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
  if (modo === 'borrador') edicionesAlAbrir = estado.ediciones;
  mostrar('progreso');
  $('#leMensaje').textContent = 'Preparando la imagen…';
  let archivo;
  try { archivo = await prepararArchivo(file); }
  catch (e) { toast('No se pudo abrir esa imagen. Pruebe con otra foto (JPEG o PNG) o un PDF.', 5000); mostrar('elegir'); return; }
  if (archivo.size > maximo) { toast(`El archivo supera ${Math.round(maximo / 1048576)} MB.`, 5000); mostrar('elegir'); return; }
  $('#leMensaje').textContent = 'Subiendo…';
  enCurso = true;
  try {
    const datos = new FormData();
    datos.append('archivo', archivo, archivo.name);
    const r = await subirFormulario('/api/lecturas', datos);
    if (!enCurso) return; // se cerró la sesión mientras subía
    esperar(r.id);
  } catch (err) {
    enCurso = false;
    toast(err instanceof ErrorApi ? err.message : 'No se pudo enviar el archivo.', 6000);
    mostrar('elegir'); cargarConfigLecturas();
  }
}

function esperar(id) {
  let n = 0, consultando = false;
  const inicio = Date.now();
  clearInterval(sondeo);
  const turno = sondeo = setInterval(async () => {
    if (consultando) return; // la consulta anterior aún no responde
    consultando = true;
    $('#leMensaje').textContent = MENSAJES[Math.min(MENSAJES.length - 1, Math.floor(n++ / 4))];
    try {
      const r = await api('GET', `/api/lecturas/${id}`);
      if (turno !== sondeo || !enCurso) { clearInterval(turno); return; } // se cerró la sesión mientras tanto
      const vencida = Date.now() - inicio > 3 * 60 * 1000;
      if (r.estado === 'procesando' && !vencida) return;
      clearInterval(turno);
      enCurso = false;
      cargarConfigLecturas();
      if (r.estado === 'lista') {
        lectura = r;
        if (modo === 'borrador') terminarBorrador(); else pintarRevision();
      } else { toast(r.error || 'La lectura está tardando demasiado. Intente de nuevo.', 6000); mostrar('elegir'); }
    } catch (err) {
      if (err.estado === 401 || err.estado === 404) { clearInterval(turno); enCurso = false; mostrar('elegir'); }
    } finally { consultando = false; }
  }, 2000);
}

/* ------------------------------------------------------------------ borrador */
function abrirBorrador(resultado, idLectura) {
  const { q, avisos } = lecturaABorrador(resultado, estado.cfg, hoy());
  q.lectura_id = idLectura;
  abrir(q, { sucia: true, avisos });
  lectura = null;
  mostrar('elegir'); cerrarHoja(); vista('ed');
  toast('Borrador creado: revíselo y toque Guardar.', 5000);
}

/** Va directo al editor. Si mientras se leía se escribió algo en el editor, pregunta antes de reemplazarlo. */
function terminarBorrador() {
  const { resultado, id } = lectura, usuario = estado.sesion.usuario.id;
  if (estado.ediciones === edicionesAlAbrir) { abrirBorrador(resultado, id); return; }
  lectura = null; mostrar('elegir'); cerrarHoja();
  toast('La factura ya se leyó. ¿Reemplazar lo que está en el editor?', 60000, { texto: 'Abrir borrador', fn: () => { if (estado.sesion && estado.sesion.usuario.id === usuario) abrirBorrador(resultado, id); } });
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
  const { item, notas } = itemDeLectura(it);
  return h('div', { class: 'lec-item' + (baja ? ' baja' : ''), dataset: { i } },
    h('label', { class: 'chk' }, h('input', { type: 'checkbox', dataset: { c: 'agregar' }, checked: !!sinMedidas(it.detalle) && !(c && c.ignorado) }), ` Agregar al catálogo (ítem ${i + 1})`),
    baja ? h('p', { class: 'lec-aviso' }, 'Lectura poco segura' + (it.nota ? `: ${it.nota}` : '') + '. Revise.') : (it.nota ? h('p', { class: 'lec-existe' }, it.nota) : null),
    ...notas.map(n => h('p', { class: 'lec-existe' }, n)),
    h('label', {}, 'Detalle ', h('small', {}, 'con las medidas (al catálogo van sin ellas)'), h('textarea', { dataset: { c: 'detalle' }, rows: 4, maxlength: 6000, value: item.detalle })),
    h('div', { class: 'montos dos' },
      h('label', {}, 'Cantidad', h('input', { dataset: { c: 'cantidad' }, inputmode: 'numeric', autocomplete: 'off', maxlength: 6, value: String(item.cantidad) })),
      h('label', {}, 'Valor unitario ', h('small', {}, '(precio base)'), h('input', { dataset: { c: 'precio' }, inputmode: 'numeric', autocomplete: 'off', value: miles(item.valor_unitario), placeholder: 'sin valor' }))),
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
      cantidad: cantidadValida(Number(campo('cantidad').value.trim() || '1')) ?? 1,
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
      cuenta('sin_texto') && `${cuenta('sin_texto')} sin descripción (solo medidas)`,
      cuenta('ignorado') && `${cuenta('ignorado')} eliminado(s) sin cambios`,
    ].filter(Boolean);
    toast('Catálogo: ' + partes.join(', '), 5000);
    lectura = await api('GET', `/api/lecturas/${lectura.id}`); // refresca "ya existe"
    pintarRevision();
  } catch (err) { toast(err instanceof ErrorApi ? err.message : 'No se pudo agregar al catálogo', 5000); }
  finally { b.disabled = false; }
}

function crearCotizacion(b) {
  // Mismo mapeo que el modo borrador, con los ítems como quedaron en la revisión.
  const editados = leerRevision().map((x, i) => {
    const leido = lectura.resultado.items[i];
    return {
      ...leido, detalle: x.detalle, medidas: '', cantidad: String(x.cantidad), cantidad_numero: x.cantidad, valor_unitario: x.precio, valor: null,
      nota: [leido.nota, ...itemDeLectura(leido).notas].filter(Boolean).join(' '),
    };
  });
  const sigue = () => abrirBorrador({ ...lectura.resultado, items: editados }, lectura.id);
  estado.dirty ? arm(b, sigue, 'Hay cambios sin guardar: toque otra vez para descartarlos') : sigue();
}

/* ------------------------------------------------------------------ eventos */
export function iniciarLecturas() {
  document.addEventListener('click', e => { const b = e.target.closest('[data-leer]'); if (b && !b.disabled) abrirHoja({ modo: 'catalogo' }); });
  $('#leCerrar').addEventListener('click', cerrarHoja);
  $('#hojaLectura').addEventListener('click', e => { if (e.target.id === 'hojaLectura') cerrarHoja(); });
  for (const id of ['#leCamara', '#leArchivo']) {
    $(id).addEventListener('change', e => { const f = e.target.files[0]; e.target.value = ''; leer(f); });
  }
  $('#leCatalogo').addEventListener('click', e => agregarAlCatalogo(e.currentTarget));
  $('#leCotizacion').addEventListener('click', e => crearCotizacion(e.currentTarget));
  // Con cambios sin guardar se confirma ANTES de la cámara, para no gastar una lectura.
  $('#desdeFactura').addEventListener('click', e => {
    const abrirModo = () => abrirHoja({ modo: 'borrador' });
    estado.dirty && !enCurso ? arm(e.currentTarget, abrirModo, '¿Descartar cambios?') : abrirModo();
  });
  $('#leOtra').addEventListener('click', () => { lectura = null; mostrar('elegir'); });
}

/** Al cerrar sesión: no deja la lectura de otra persona en pantalla. */
export function limpiarLecturas() { clearInterval(sondeo); sondeo = null; enCurso = false; lectura = null; mostrar('elegir'); cerrarHoja(); }
