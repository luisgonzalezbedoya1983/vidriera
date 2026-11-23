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

/** Un ítem cuenta si tiene detalle, cantidad o valor (igual que el prototipo). */
export const itemConContenido = it => (it.detalle || '').trim() || (it.cantidad || '').trim() || it.valor !== null && it.valor !== undefined;
