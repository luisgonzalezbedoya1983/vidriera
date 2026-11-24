// Plantilla "profesional": encabezado con datos del negocio, bloque de número y vigencia,
// tabla de 4 columnas (Detalle | Cantidad | Valor unitario | Total) con #, encabezado repetido en cada página y pie "Página X de Y".
// Solo fuentes estándar (Helvetica). Colores sobrios en el azul del logo; se lee bien en blanco y negro.
import { money, numTxt } from '../formato.js';
import { cabe, encajar, fFechaPdf as fFecha, incrustar, itemConContenido, ok, pdfLib, tieneValor, wrap } from './comun.js';

export async function profesional(x, assets) {
  const { PDFDocument, StandardFonts, rgb } = pdfLib();
  const t = x.textos, neg = x.negocio || {};
  const doc = await PDFDocument.create();
  doc.setTitle('Cotización ' + (x.proyecto || x.cliente || '')); doc.setAuthor(neg.nombre || 'Aluvidrios del Eje');
  const F = await doc.embedFont(StandardFonts.Helvetica), B = await doc.embedFont(StandardFonts.HelveticaBold);
  const logo = x.logo ? await incrustar(doc, assets.logo) : null, firma = x.firma ? await incrustar(doc, assets.firma) : null;

  const W = 612, H = 792, M = 48, R = W - M, BOT = 728;
  const AZUL = rgb(27 / 255, 77 / 255, 155 / 255), TINTA = rgb(.1, .12, .16), GRIS = rgb(.36, .4, .47);
  const LINEA = rgb(.72, .76, .82), SUAVE = rgb(.945, .955, .975), BLANCO = rgb(1, 1, 1);
  // Columnas de la tabla
  const X0 = M, X1 = M + 26, X2 = 316, X3 = 372, XU = 468, X4 = R;
  const LH = 12.5, PAD = 6, FS = 9.5;

  let page, y;
  const T = (s, x0, base, size, f = F, color = TINTA) => { if (s) page.drawText(s, { x: x0, y: H - base, size, font: f, color }); };
  const TR = (s, xr, base, size, f = F, color = TINTA) => T(s, xr - f.widthOfTextAtSize(s, size), base, size, f, color);
  const TC = (s, a, b, base, size, f = F, color = TINTA) => T(s, (a + b) / 2 - f.widthOfTextAtSize(s, size) / 2, base, size, f, color);
  /** Monto a la derecha de su columna: si no cabe, se achica. */
  const monto = (s, xr, base, size, f, ancho, color = TINTA) => TR(s, xr - 8, base, cabe(s, f, size, ancho), f, color);
  const ln = (x1, t1, x2, t2, grosor = .6, color = LINEA) => page.drawLine({ start: { x: x1, y: H - t1 }, end: { x: x2, y: H - t2 }, thickness: grosor, color });
  const rect = (x0, top, w, h, color) => page.drawRectangle({ x: x0, y: H - top - h, width: w, height: h, color });

  const titulo = ok(B, t.titulo || 'COTIZACIÓN');
  const numero = ok(B, [t.numero, numTxt(x.numero)].filter(Boolean).join(' '));
  const encabezadoTabla = () => {
    const cols = [[t.col_item, X0, X1, 'c'], [t.col_detalle, X1, X2, 'i'], [t.col_cantidad, X2, X3, 'c'], [t.col_unitario, X3, XU, 'd'], [t.col_total, XU, X4, 'd']]
      .map(([s, a, b, al]) => [wrap(s || '', B, 9, b - a - (al === 'c' ? 2 : 14)), a, b, al]);
    const alto = Math.max(22, ...cols.map(([ls]) => 10 + ls.length * 11.5));
    rect(X0, y, X4 - X0, alto, AZUL);
    for (const [ls, a, b, al] of cols) {
      ls.forEach((l, j) => {
        const base = y + alto / 2 + 3.5 + (j - (ls.length - 1) / 2) * 11.5;
        if (al === 'c') TC(l, a, b, base, 9, B, BLANCO);
        else if (al === 'i') T(l, a + 6, base, 9, B, BLANCO);
        else TR(l, b - 8, base, 9, B, BLANCO);
      });
    }
    y += alto;
  };
  const nuevaPagina = () => {
    page = doc.addPage([W, H]);
    // Encabezado corto de continuación
    T(titulo + '  ' + numero, M, 44, 10, B, AZUL);
    TR(ok(F, x.cliente || ''), R, 44, 9, F, GRIS);
    ln(M, 52, R, 52, 1, AZUL);
    y = 72;
  };

  // ---------------------------------------------------------------- página 1: encabezado
  page = doc.addPage([W, H]);
  const LW = 118, LHh = LW * 105 / 166;
  if (logo) { const t = encajar(logo, LW, LHh); page.drawImage(logo, { x: M - 4, y: H - 30 - t.height, width: t.width, height: t.height }); }
  let yn = 50;
  const XN = logo ? M + LW + 10 : M;
  if (neg.nombre) { T(ok(B, neg.nombre), XN, yn, 13, B, AZUL); yn += 15; }
  for (const l of [neg.nit ? `${t.nit_negocio ? t.nit_negocio + ' ' : ''}${neg.nit}` : '', neg.direccion, neg.telefono, neg.correo]) {
    if (!l) continue;
    for (const p of wrap(l, F, 8.5, 420 - XN)) { T(p, XN, yn, 8.5, F, GRIS); yn += 11; }
  }
  TR(titulo, R, 58, 20, B, AZUL);
  TR(numero, R, 78, 12, B, TINTA);
  const fechaTxt = [x.ciudad, fFecha(x.fecha)].filter(Boolean).join(', ');
  let yr = 96;
  if (fechaTxt) { TR(ok(F, [t.fecha, fechaTxt].filter(Boolean).join(' ')), R, yr, 9, F, GRIS); yr += 12; }
  if (x.valida_hasta) { TR(ok(F, [t.valida_hasta, fFecha(x.valida_hasta)].filter(Boolean).join(' ')), R, yr, 9, F, GRIS); yr += 12; }
  y = Math.max(logo ? 30 + LHh : 0, yn, yr) + 10;
  ln(M, y, R, y, 1.5, AZUL);
  y += 14;

  // ---------------------------------------------------------------- bloque del cliente
  const filas = [
    [t.senor, x.cliente || ''],
    x.empresa ? [t.empresa, x.empresa] : null,
    x.cedula ? [t.cc_nit, x.cedula] : null,
    x.proyecto ? [t.proyecto, x.proyecto] : null,
  ].filter(Boolean);
  const anchoEtiqueta = Math.max(...filas.map(([e]) => B.widthOfTextAtSize(ok(B, e || ''), 8.5))) + 10;
  const lineas = filas.map(([e, v]) => [ok(B, e || ''), wrap(v, F, 10.5, R - M - 24 - anchoEtiqueta)]);
  const alto = 14 + lineas.reduce((a, [, ls]) => a + Math.max(1, ls.length) * 14, 0);
  rect(M, y, R - M, alto, SUAVE);
  page.drawRectangle({ x: M, y: H - y - alto, width: 3, height: alto, color: AZUL });
  let yc = y + 17;
  for (const [e, ls] of lineas) {
    T(e, M + 14, yc, 8.5, B, GRIS);
    (ls.length ? ls : ['']).forEach((l, j) => T(l, M + 14 + anchoEtiqueta, yc + j * 14, 10.5, j === 0 && e === lineas[0][0] ? B : F));
    yc += Math.max(1, ls.length) * 14;
  }
  y += alto + 18;

  for (const l of wrap(x.intro || '', F, 10, R - M)) { T(l, M, y, 10); y += 13; }
  y += 6;

  // ---------------------------------------------------------------- tabla
  encabezadoTabla();
  let n = 0;
  for (const it of x.items) {
    if (!itemConContenido(it)) continue;
    n++;
    const detalle = wrap(it.detalle || '', F, FS, X2 - X1 - 12);
    const total = Math.max(1, detalle.length);
    let i = 0;
    while (i < total) {
      const avail = Math.floor((BOT - y - 2 * PAD) / LH);
      if (avail < 1 || (i === 0 && avail < Math.min(total, 3))) { nuevaPagina(); encabezadoTabla(); continue; }
      const k = Math.min(avail, total - i), h = 2 * PAD + k * LH;
      if (n % 2 === 0) rect(X0, y, X4 - X0, h, SUAVE);
      TC(String(n), X0, X1, y + PAD + LH - 3, FS, B, i === 0 ? AZUL : LINEA); // continuación: número tenue
      for (let j = 0; j < k; j++) {
        const b = y + PAD + LH * (j + 1) - 3;
        if (detalle[i + j]) T(detalle[i + j], X1 + 6, b, FS);
        if (i + j) continue;
        const cant = String(it.cantidad ?? 1);
        TC(cant, X2, X3, b, cabe(cant, F, FS, X3 - X2 - 8));
        if (tieneValor(it.valor_unitario)) monto(money(it.valor_unitario), XU, b, FS, F, XU - X3 - 12);
        if (tieneValor(it.subtotal)) monto(money(it.subtotal), X4, b, FS, B, X4 - XU - 12);
      }
      y += h; i += k;
      ln(X0, y, X4, y);
      if (i < total) { nuevaPagina(); encabezadoTabla(); }
    }
  }

  // ---------------------------------------------------------------- totales (a la derecha)
  // SUBTOTAL, DESCUENTO e IVA antes de la fila TOTAL; los alternativos, después.
  y += 8;
  const filaTotal = (etiqueta, valor, principal, compacta = false) => {
    const ls = wrap(etiqueta || '', B, 10, XU - X2 - 16);
    const b0 = compacta ? 14 : 16, h = Math.max(compacta ? 20 : 24, b0 - 6 + ls.length * 12.5);
    if (y + h > BOT) { nuevaPagina(); }
    if (principal) rect(X2, y, X4 - X2, h, AZUL);
    else { rect(X2, y, X4 - X2, h, SUAVE); ln(X2, y + h, X4, y + h, .8, AZUL); }
    const color = principal ? BLANCO : TINTA;
    ls.forEach((l, j) => TR(l, XU - 8, y + b0 + j * 12.5, 10, B, principal ? BLANCO : AZUL));
    monto(money(valor), X4, y + b0, 11, B, X4 - XU - 12, color);
    y += h + (compacta ? 2 : 4);
  };
  const extras = x.totales_extra || [];
  for (const te of extras) if (te.antes_del_total) filaTotal(te.etiqueta, te.valor, false, true);
  if (x.mostrar_total !== false) filaTotal(t.total, x.total, true);
  for (const te of extras) if (!te.antes_del_total) filaTotal(te.etiqueta, te.valor, false);

  // ---------------------------------------------------------------- condiciones
  const cond = wrap(x.condiciones || '', F, 9.5, R - M);
  if (cond.length) {
    y += 14;
    if (y + 30 > BOT) nuevaPagina();
    T(ok(B, t.condiciones), M, y, 10, B, AZUL); y += 6;
    ln(M, y, M + 160, y, .8, AZUL); y += 14;
    for (const l of cond) { if (y > BOT) nuevaPagina(); T(l, M, y, 9.5); y += 12.5; }
  }

  // ---------------------------------------------------------------- firma (bloque indivisible)
  const altoFirma = (firma ? 74 : 34) + 12 + 3 * 12.5;
  y += 18;
  if (y + altoFirma > BOT) nuevaPagina();
  if (firma) { const t = encajar(firma, 64, 64); page.drawImage(firma, { x: M + 8, y: H - y - t.height, width: t.width, height: t.height }); y += 68; } else y += 28;
  ln(M, y, M + 190, y, .8, TINTA); y += 14;
  if (t.cargo) { T(ok(B, t.cargo), M, y, 9, B, GRIS); y += 12.5; }
  if (t.nombre) { T(ok(B, t.nombre), M, y, 10.5, B); y += 12.5; }
  if (t.telefono) { T(ok(F, (t.tel ? t.tel + ' ' : '') + t.telefono), M, y, 9.5); y += 12.5; }

  // ---------------------------------------------------------------- pie en todas las páginas
  const paginas = doc.getPages(), total = paginas.length;
  const pie = ok(F, [neg.nombre, neg.telefono, neg.correo].filter(Boolean).join('  ·  '));
  paginas.forEach((p, i) => {
    page = p;
    ln(M, 752, R, 752, .5);
    T(pie, M, 766, 8, F, GRIS);
    TR(ok(F, (t.pagina || '').replace('{n}', i + 1).replace('{t}', total)), R, 766, 8, F, GRIS);
  });
  return doc.save();
}
