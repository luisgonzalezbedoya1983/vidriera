// Plantilla "clásica": el diseño del prototipo con 4 columnas (Detalle | Cantidad | Valor unitario | Total).
// Las versiones enviadas antes de la 0.5.0 se dibujan con clasica_v2.js (3 columnas, idéntica al prototipo).
import { money } from '../formato.js';
import { cabe, encajar, fFechaPdf as fFecha, incrustar, itemConContenido, ok, pdfLib, tieneValor, wrap } from './comun.js';

export async function clasica(x, assets) {
  const { PDFDocument, StandardFonts, rgb } = pdfLib();
  const t = x.textos;
  const doc = await PDFDocument.create();
  doc.setTitle('Cotización ' + (x.proyecto || x.cliente || '')); doc.setAuthor((x.negocio && x.negocio.nombre) || 'Aluvidrios del Eje');
  const F = await doc.embedFont(StandardFonts.Helvetica), B = await doc.embedFont(StandardFonts.HelveticaBold);
  // Sin logo o sin firma en la empresa, el PDF sale igual pero sin esa imagen.
  const logo = x.logo ? await incrustar(doc, assets.logo) : null, firma = x.firma ? await incrustar(doc, assets.firma) : null;
  const W = 612, H = 792, L = 56, C1 = 290, C2 = 350, C3 = 453, R = 556, TOP = 50, BOT = 748, LH = 13.5, PAD = 6, K = rgb(0, 0, 0);
  let page, y;
  const np = () => { page = doc.addPage([W, H]); y = TOP; };
  const T = (s, x0, base, size, f = F) => s && page.drawText(s, { x: x0, y: H - base, size, font: f, color: K });
  const C = (s, a, b, base, size, f = F) => T(s, (a + b) / 2 - f.widthOfTextAtSize(s, size) / 2, base, size, f);
  const ln = (x1, t1, x2, t2) => page.drawLine({ start: { x: x1, y: H - t1 }, end: { x: x2, y: H - t2 }, thickness: .8, color: K });
  const box = (top, h, verticales) => { ln(L, top, R, top); ln(L, top + h, R, top + h); for (const v of verticales) ln(v, top, v, top + h); };
  const FILA = [L, C1, C2, C3, R], FILA_TOTAL = [L, C1, C3, R];
  /** Monto centrado en su columna: si no cabe, se achica. */
  const M = (s, a, b, base, size, f = F) => C(s, a, b, base, cabe(s, f, size, b - a - 8), f);

  np();
  if (logo) { const t = encajar(logo, 166, 105); page.drawImage(logo, { x: 544 - t.width, y: H - 28 - t.height, width: t.width, height: t.height }); }
  T(ok(F, `${x.ciudad || ''} ${fFecha(x.fecha)}`.trim()), L, 128, 11);
  T(ok(F, (t.senor ? t.senor + ' ' : '') + (x.cliente || '')), L, 156, 11);
  y = 156;
  if (x.empresa) { y += 16; T(ok(F, x.empresa), L, y, 11); }
  if (x.cedula) { y += 16; T(ok(F, (t.cc_nit ? t.cc_nit + ' ' : '') + x.cedula), L, y, 11); }
  y += 28;
  for (const l of wrap(x.intro || '', F, 11, R - L)) { T(l, L, y, 11); y += 14; }
  y += 8;
  const encabezados = [[t.col_detalle, L, C1], [t.col_cantidad, C1, C2], [t.col_unitario, C2, C3], [t.col_total, C3, R]]
    .map(([s, a, b]) => [wrap(s || '', B, 10.5, b - a - 6), a, b]);
  const altoEnc = Math.max(40, ...encabezados.map(([ls]) => 16 + ls.length * 13));
  box(y, altoEnc, FILA);
  for (const [ls, a, b] of encabezados) ls.forEach((l, j) => C(l, a, b, y + altoEnc / 2 + 4 + (j - (ls.length - 1) / 2) * 13, 10.5, B));
  y += altoEnc;

  for (const it of x.items) {
    if (!itemConContenido(it)) continue;
    const detalle = wrap(it.detalle || '', F, 10.5, C1 - L - 10);
    const n = Math.max(1, detalle.length); let i = 0;
    while (i < n) {
      const avail = Math.floor((BOT - y - 2 * PAD) / LH);
      if (avail < 1 || (i === 0 && avail < Math.min(n, 2))) { np(); continue; }
      const k = Math.min(avail, n - i), h = 2 * PAD + k * LH;
      box(y, h, FILA);
      for (let j = 0; j < k; j++) {
        const b = y + PAD + LH * (j + 1) - 3.5;
        if (detalle[i + j]) T(detalle[i + j], L + 5, b, 10.5);
        if (i + j) continue;
        M(String(it.cantidad ?? 1), C1, C2, b, 11);
        if (tieneValor(it.valor_unitario)) M(money(it.valor_unitario), C2, C3, b, 11);
        if (tieneValor(it.subtotal)) M(money(it.subtotal), C3, R, b, 11);
      }
      y += h; i += k; if (i < n) np();
    }
  }
  // Totales: SUBTOTAL, DESCUENTO e IVA antes de la fila TOTAL; los alternativos, después. La etiqueta ocupa
  // Cantidad y Valor unitario, y se parte en varias líneas si no cabe. Una fila nunca se parte entre páginas.
  const extras = x.totales_extra || [];
  const filaTotal = (etiqueta, valor) => {
    const ls = wrap(etiqueta || '', B, 12, C3 - C1 - 10);
    const h = 24 + Math.max(0, ls.length - 1) * 14;
    if (y + h > BOT) np();
    box(y, h, FILA_TOTAL);
    ls.forEach((l, j) => C(l, C1, C3, y + 17 + j * 14, 12, B));
    M(money(valor), C3, R, y + 16, 10.5, B);
    y += h;
  };
  for (const te of extras) if (te.antes_del_total) filaTotal(te.etiqueta, te.valor);
  if (x.mostrar_total !== false) filaTotal(t.total, x.total);
  for (const te of extras) if (!te.antes_del_total) filaTotal(te.etiqueta, te.valor);

  y += 20;
  for (const l of wrap(x.condiciones || '', F, 10.5, 300)) { if (y > BOT) { np(); y += 10; } T(l, L, y, 10.5); y += 13; }
  if (y + 130 > BOT) np(); // firma, cargo, nombre y teléfono siempre juntos
  y += 12;
  if (firma) { const t = encajar(firma, 72, 72); page.drawImage(firma, { x: L + 6, y: H - y - t.height, width: t.width, height: t.height }); y += 84; } else y += 40;
  for (const l of [t.cargo, t.nombre, t.telefono ? (t.tel ? t.tel + ' ' : '') + t.telefono : '']) if (l) { T(ok(B, l), L, y, 10.5, B); y += 13; }
  return doc.save();
}
