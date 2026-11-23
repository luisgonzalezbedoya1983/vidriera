// Generación del PDF en el navegador y hoja "PDF listo" (compartir por WhatsApp o descargar).
import { money, nombreArchivo, numTxt } from './formato.js';
import { makePdf } from './pdf/index.js';
import { $, toast } from './ui.js';

let promesaLib = null;
let ultimo = null;

/** pdf-lib (525 KB) se carga solo cuando se va a generar el primer PDF. */
function cargarPdfLib() {
  if (globalThis.PDFLib) return Promise.resolve();
  if (!promesaLib) {
    promesaLib = new Promise((ok, falla) => {
      const s = document.createElement('script');
      s.src = '/vendor/pdf-lib.min.js';
      s.onload = () => ok();
      s.onerror = () => { promesaLib = null; falla(new Error('No se pudo cargar pdf-lib')); };
      document.head.append(s);
    });
  }
  return promesaLib;
}

const imagenes = new Map(); // sha256 -> Uint8Array (las imágenes por huella nunca cambian)

/** Logo y firma que usó ESA versión (por su sha256), de la empresa del usuario. */
async function cargarImagen(ref) {
  if (!ref) return null;
  if (!imagenes.has(ref.sha256)) {
    const r = await fetch(`/api/empresa/archivos/${encodeURIComponent(ref.sha256)}`, { credentials: 'same-origin' });
    if (!r.ok) throw new Error('No se pudo cargar el logo o la firma');
    imagenes.set(ref.sha256, new Uint8Array(await r.arrayBuffer()));
  }
  return imagenes.get(ref.sha256);
}

async function cargarAssets(doc) {
  const [logo, firma] = await Promise.all([cargarImagen(doc.logo), cargarImagen(doc.firma)]);
  return { logo, firma };
}

/** Dibuja el documento (snapshot de una versión) y abre la hoja para enviarlo. */
export async function mostrarPdf(version) {
  await cargarPdfLib();
  const doc = version.snapshot.documento;
  const bytes = await makePdf(doc, await cargarAssets(doc));
  const nombre = nombreArchivo(doc);
  ultimo = { nombre, blob: new Blob([bytes], { type: 'application/pdf' }) };
  $('#shT').textContent = 'PDF listo';
  $('#shP').textContent = `${nombre} · ${money(version.total)} · N° ${numTxt(doc.numero)} · versión ${version.numero}`;
  const file = new File([ultimo.blob], nombre, { type: 'application/pdf' });
  const puedeCompartir = !!(navigator.canShare && navigator.canShare({ files: [file] }));
  $('#enviar').hidden = !puedeCompartir;
  $('#shAyuda').hidden = !puedeCompartir;
  $('#sheet').classList.add('on');
  (puedeCompartir ? $('#enviar') : $('#descargar')).focus();
}

function descargar() {
  if (!ultimo) return;
  const a = document.createElement('a');
  a.href = URL.createObjectURL(ultimo.blob); a.download = ultimo.nombre;
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 60000);
  toast('PDF descargado');
}

async function compartir() {
  if (!ultimo) return;
  const file = new File([ultimo.blob], ultimo.nombre, { type: 'application/pdf' });
  if (navigator.canShare && navigator.canShare({ files: [file] })) {
    try { await navigator.share({ files: [file], title: ultimo.nombre }); $('#sheet').classList.remove('on'); }
    catch (err) { if (err.name !== 'AbortError') toast('No se pudo compartir. Use "Descargar PDF".'); }
    return;
  }
  descargar();
}

export function iniciarHoja() {
  $('#enviar').addEventListener('click', compartir);
  $('#descargar').addEventListener('click', descargar);
  $('#cerrar').addEventListener('click', () => $('#sheet').classList.remove('on'));
  $('#sheet').addEventListener('click', e => { if (e.target.id === 'sheet') e.target.classList.remove('on'); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') $('#sheet').classList.remove('on'); });
}

/** Al cerrar sesión: no deja en memoria imágenes de la empresa anterior. */
export function limpiarImagenes() { imagenes.clear(); }
