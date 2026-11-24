// Utilidades de dibujo compartidas por las plantillas de PDF (pdf-lib, fuentes estándar).
import { MES } from '../formato.js';

export const pdfLib = () => {
  const lib = globalThis.PDFLib;
  if (!lib) throw new Error('pdf-lib no está cargado');
  return lib;
};

/** Reemplaza por "?" los caracteres que la fuente estándar (WinAnsi) no puede dibujar. */
export const ok = (f, s) => [...String(s ?? '')].map(ch => {
  if (ch === '\n') return ch;
  try { f.encodeText(ch); return ch; } catch (e) { return '?'; }
}).join('');

/** Parte el texto en líneas que caben en `w` puntos (idéntico al prototipo). */
export const wrap = (s, f, size, w) => {
  const out = [];
  for (const para of ok(f, s).replace(/\t/g, ' ').split('\n')) {
    if (!para.trim()) { out.push(''); continue; }
    let line = '';
    for (let wd of para.trim().split(/ +/)) {
      while (wd && f.widthOfTextAtSize(wd, size) > w) {
        let k = wd.length;
        while (k > 1 && f.widthOfTextAtSize(wd.slice(0, k), size) > w) k--;
        if (line) { out.push(line); line = ''; }
        out.push(wd.slice(0, k)); wd = wd.slice(k);
      }
      if (!wd) continue;
      const t = line ? line + ' ' + wd : wd;
      if (f.widthOfTextAtSize(t, size) <= w) line = t; else { out.push(line); line = wd; }
    }
    if (line) out.push(line);
  }
  while (out.length && !out[out.length - 1]) out.pop();
  return out;
};

export const fFechaPdf = s => { if (!s) return ''; const [y, m, d] = s.split('-'); return `${+d} ${MES[+m - 1]} ${y}`; };

export const tieneValor = v => v !== null && v !== undefined;

/** Un ítem cuenta si tiene detalle o valor unitario (documentos de esquema 3 en adelante). */
export const itemConContenido = it => !!(it.detalle || '').trim() || tieneValor(it.valor_unitario);

/** Mayor tamaño (hasta `size`) en que `s` cabe en `w` puntos: los valores grandes se achican, no se montan. */
export const cabe = (s, f, size, w) => {
  const ancho = f.widthOfTextAtSize(s, size);
  return ancho <= w ? size : size * w / ancho;
};

/** Esquemas 1 y 2: un ítem cuenta si tiene detalle, cantidad (texto) o valor (igual que el prototipo). */
export const itemConContenidoV2 = it => (it.detalle || '').trim() || (it.cantidad || '').trim() || it.valor !== null && it.valor !== undefined;

/** Inserta una imagen PNG o JPEG (detecta el tipo por sus primeros bytes). Sin bytes, devuelve null. */
export async function incrustar(doc, bytes) {
  if (!bytes || !bytes.length) return null;
  return bytes[0] === 0x89 && bytes[1] === 0x50 ? doc.embedPng(bytes) : doc.embedJpg(bytes);
}

/** Tamaño para que la imagen quepa en la caja sin deformarse. Si ya tiene la proporción de la caja
 * (±1 %), usa la caja exacta: así el logo y la firma originales dan el mismo PDF que el prototipo. */
export function encajar(img, w, h) {
  const r = img.width / img.height, rc = w / h;
  if (Math.abs(r - rc) / rc < 0.01) return { width: w, height: h };
  const k = Math.min(w / img.width, h / img.height);
  return { width: img.width * k, height: img.height * k };
}
