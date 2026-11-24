// Plantilla "clásica" de 3 columnas: CONGELADA. Dibuja los documentos de esquema 1 y 2 (versiones enviadas antes
// de la 0.5.0), que deben salir siempre idénticos. Es el diseño del prototipo: sin empresa ni totales
// alternativos produce exactamente el mismo PDF que su makePdf. No cambiar: lo nuevo va en clasica.js.
import { money } from '../formato.js';
import { encajar, fFechaPdf as fFecha, incrustar, itemConContenidoV2, ok, pdfLib, wrap } from './comun.js';

export async function clasicaV2(x, assets) {
  const { PDFDocument, StandardFonts, rgb } = pdfLib();
  const t = x.textos;
  const doc = await PDFDocument.create();
  doc.setTitle('Cotización ' + (x.proyecto || x.cliente || '')); doc.setAuthor((x.negocio && x.negocio.nombre) || 'Aluvidrios del Eje');
  const F = await doc.embedFont(StandardFonts.Helvetica), B = await doc.embedFont(StandardFonts.HelveticaBold);
  // Sin logo o sin firma en la empresa, el PDF sale igual pero sin esa imagen.
  const logo = x.logo ? await incrustar(doc, assets.logo) : null, firma = x.firma ? await incrustar(doc, assets.firma) : null;
  const W = 612, H = 792, L = 56, C1 = 208, C2 = 379, R = 526, TOP = 50, BOT = 748, LH = 13.5, PAD = 6, K = rgb(0, 0, 0);
  let page, y;
  const np = () => { page = doc.addPage([W, H]); y = TOP; };
  const T = (s, x0, base, size, f = F) => s && page.drawText(s, { x: x0, y: H - base, size, font: f, color: K });
  const C = (s, a, b, base, size, f = F) => T(s, (a + b) / 2 - f.widthOfTextAtSize(s, size) / 2, base, size, f);
  const ln = (x1, t1, x2, t2) => page.drawLine({ start: { x: x1, y: H - t1 }, end: { x: x2, y: H - t2 }, thickness: .8, color: K });
  const box = (top, h) => { ln(L, top, R, top); ln(L, top + h, R, top + h); for (const v of [L, C1, C2, R]) ln(v, top, v, top + h); };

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
  box(y, 40); C(ok(B, t.col_detalle), L, C1, y + 24, 10.5, B); C(ok(B, t.col_cantidad), C1, C2, y + 24, 10.5, B); C(ok(B, t.col_total), C2, R, y + 24, 10.5, B); y += 40;

  for (const it of x.items) {
    if (!itemConContenidoV2(it)) continue;
    const tieneValor = it.valor !== null && it.valor !== undefined;
    const cols = [wrap(it.detalle || '', F, 10.5, C1 - L - 10), wrap(it.cantidad || '', F, 11, C2 - C1 - 10), tieneValor ? [money(it.valor)] : []];
    const n = Math.max(1, ...cols.map(c => c.length)); let i = 0;
    while (i < n) {
      const avail = Math.floor((BOT - y - 2 * PAD) / LH);
      if (avail < 1) { np(); continue; }
      const k = Math.min(avail, n - i), h = 2 * PAD + k * LH;
      box(y, h);
      for (let j = 0; j < k; j++) {
        const b = y + PAD + LH * (j + 1) - 3.5;
        if (cols[0][i + j]) T(cols[0][i + j], L + 5, b, 10.5);
        if (cols[1][i + j]) C(cols[1][i + j], C1, C2, b, 11);
        if (cols[2][i + j]) C(cols[2][i + j], C2, R, b, 11);
      }
      y += h; i += k; if (i < n) np();
    }
  }
  if (x.mostrar_total !== false) {
    if (y + 24 > BOT) np();
    box(y, 24); C(ok(B, t.total), C1, C2, y + 17, 12, B); C(money(x.total), C2, R, y + 16, 10.5, B); y += 24;
  }
  // Totales alternativos: mismo estilo que la fila TOTAL; la etiqueta se parte en varias líneas si no cabe.
  for (const te of x.totales_extra || []) {
    const ls = wrap(te.etiqueta || '', B, 12, C2 - C1 - 10);
    const h = 24 + Math.max(0, ls.length - 1) * 14;
    if (y + h > BOT) np();
    box(y, h);
    ls.forEach((l, j) => C(l, C1, C2, y + 17 + j * 14, 12, B));
    C(money(te.valor), C2, R, y + 16, 10.5, B);
    y += h;
  }

  y += 20;
  for (const l of wrap(x.condiciones || '', F, 10.5, 300)) { if (y > BOT) { np(); y += 10; } T(l, L, y, 10.5); y += 13; }
  if (y + 130 > BOT) np(); // firma, cargo, nombre y teléfono siempre juntos
  y += 12;
  if (firma) { const t = encajar(firma, 72, 72); page.drawImage(firma, { x: L + 6, y: H - y - t.height, width: t.width, height: t.height }); y += 84; } else y += 40;
  for (const l of [t.cargo, t.nombre, t.telefono ? (t.tel ? t.tel + ' ' : '') + t.telefono : '']) if (l) { T(ok(B, l), L, y, 10.5, B); y += 13; }
  return doc.save();
}
