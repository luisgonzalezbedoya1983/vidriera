// Pruebas del mapeo lectura -> borrador. Se ejecutan con JavaScriptCore (macOS) o Node: `make test-js`.
import { hayAvisos, lecturaABorrador } from '../../public/js/borrador.js';

const CONFIG = { ciudad: 'Pereira', intro: 'A Continuación…', condiciones: '*Condiciones de la configuración' };
const HOY = '2026-11-24';
const item = (o = {}) => ({ detalle: 'Vidrio templado 6 mm', medidas: '', cantidad: '', cantidad_numero: null, valor_unitario: null, valor: 100000, confianza: 'alta', nota: '', ...o });
const lectura = (o = {}) => ({
  tipo_documento: 'factura', numero_documento: '', cliente: 'Ana Ejemplo', empresa: '', cedula_nit: '', ciudad: '', proyecto: '',
  fecha: '12/11/26', fecha_iso: '2026-11-12', emisor: '', moneda: 'COP', items: [item()],
  subtotal: null, iva: null, descuento: null, total: 100000, totales: [], condiciones: [], advertencias: [], ...o,
});
const mapear = o => lecturaABorrador(lectura(o), CONFIG, HOY);

const pruebas = {
  'datos del cliente y cabecera'() {
    const { q } = mapear({ empresa: 'Obra S.A.S.', cedula_nit: '123', ciudad: 'Manizales', proyecto: 'Local 12' });
    igual([q.cliente, q.empresa, q.cedula, q.ciudad, q.proyecto, q.fecha], ['Ana Ejemplo', 'Obra S.A.S.', '123', 'Manizales', 'Local 12', '2026-11-12']);
    igual([q.id, q.numero, q.version, q.lectura_id], [null, null, null, null]);
    igual(q.intro, CONFIG.intro);
  },
  'ciudad de la configuración si no se leyó'() { igual(mapear().q.ciudad, 'Pereira'); },
  'fecha 12/11/26 ya normalizada por el modelo'() { igual(mapear({ fecha: '12/11/26', fecha_iso: '2026-11-12' }).q.fecha, '2026-11-12'); },
  'sin fecha: hoy con aviso'() {
    const a = mapear({ fecha: '', fecha_iso: null });
    igual(a.q.fecha, HOY); contiene(a.avisos.advertencias, 'No se leyó la fecha');
    const b = mapear({ fecha: '12 nov', fecha_iso: null });
    contiene(b.avisos.advertencias, 'sin año claro');
  },
  'condiciones leídas, una por línea; si no hay, las de la configuración'() {
    igual(mapear({ condiciones: ['Válida 8 días', ' 50% anticipo '] }).q.condiciones, 'Válida 8 días\n50% anticipo');
    igual(mapear().q.condiciones, CONFIG.condiciones);
  },
  'cantidad = cantidad leída + medidas, sin repetir'() {
    const q = mapear({ items: [
      item({ cantidad: '2 und', medidas: '1.20x1.50=2\n0.80x1.00=1' }), item({ cantidad: '1', medidas: '1' }), item({ medidas: '2x2' }), item({ cantidad: '3 pzas' }),
    ], total: 400000 }).q;
    igual(q.items.map(i => i.cantidad), ['2 und\n1.20x1.50=2\n0.80x1.00=1', '1', '2x2', '3 pzas']);
  },
  'unitario × cantidad lo calcula el servidor: llega el valor y la nota'() {
    const { q, avisos } = mapear({ items: [item({ cantidad: '2 und', cantidad_numero: 2, valor_unitario: 50000, valor: 100000, nota: 'Valor calculado: $50.000 × 2.' })] });
    igual(q.items[0].valor, 100000);
    igual(avisos.items, [{ indice: 0, confianza: 'alta', nota: 'Valor calculado: $50.000 × 2.' }]);
  },
  'total igual a la suma: automático y sin avisos'() {
    const { q, avisos } = mapear({ items: [item(), item({ valor: 200000 })], total: 300000 });
    igual([q.total_manual, q.mostrar_total, q.totales_extra, q.textos], [null, true, [], {}]);
    igual(hayAvisos(avisos), false);
  },
  'total distinto de la suma: manual con aviso de la diferencia'() {
    const { q, avisos } = mapear({ total: 120000 });
    igual(q.total_manual, 120000);
    contiene(avisos.totales, 'diferencia $20.000');
    contiene(avisos.totales, 'El total impreso ($120.000)');
  },
  'total no leído: suma automática con aviso'() {
    const { q, avisos } = mapear({ total: null });
    igual(q.total_manual, null); contiene(avisos.totales, 'No se leyó el total');
  },
  'IVA 19%: SUBTOTAL, IVA 19% y TOTAL CON IVA'() {
    const { q, avisos } = mapear({ items: [item({ valor: 2000000 })], subtotal: 2000000, iva: { valor: 380000, porcentaje: 19 }, total: 2380000 });
    igual(q.textos, { total: 'SUBTOTAL' });
    igual([q.total_manual, q.mostrar_total], [null, true]);
    igual(q.totales_extra, [{ etiqueta: 'IVA 19%', valor: 380000 }, { etiqueta: 'TOTAL CON IVA', valor: 2380000 }]);
    igual(avisos.totales, []);
  },
  'IVA sin valor ni total: se calculan y se avisa'() {
    const { q, avisos } = mapear({ items: [item({ valor: 1000000 })], subtotal: null, iva: { valor: null, porcentaje: 19 }, total: null });
    igual(q.totales_extra, [{ etiqueta: 'IVA 19%', valor: 190000 }, { etiqueta: 'TOTAL CON IVA', valor: 1190000 }]);
    contiene(avisos.totales, 'se calculó IVA 19%'); contiene(avisos.totales, 'No se leyó el total');
  },
  'descuento sin IVA'() {
    const { q } = mapear({ subtotal: 100000, descuento: 10000, total: 90000 });
    igual(q.textos, { total: 'SUBTOTAL' });
    igual(q.totales_extra, [{ etiqueta: 'DESCUENTO', valor: 10000 }, { etiqueta: 'TOTAL', valor: 90000 }]);
  },
  'descuento, IVA 5,5% y total que no cuadra'() {
    const { q, avisos } = mapear({ items: [item({ valor: 100000 })], subtotal: 110000, descuento: 10000, iva: { valor: 5500, porcentaje: 5.5 }, total: 999999 });
    igual(q.total_manual, 110000);
    igual(q.totales_extra.map(t => t.etiqueta), ['DESCUENTO', 'IVA 5,5%', 'TOTAL CON IVA']);
    igual(q.totales_extra[2].valor, 999999);
    contiene(avisos.totales, 'El subtotal impreso ($110.000)'); contiene(avisos.totales, 'no coincide');
  },
  'totales alternativos tal cual, sin repetir los explícitos'() {
    const { q, avisos } = mapear({ totales: [
      { etiqueta: 'TOTAL CON VIDRIO ESPEJO', valor: 150000 }, { etiqueta: 'Total', valor: 100000 }, { etiqueta: 'IVA 19%', valor: 1 },
      { etiqueta: 'Subtotal:', valor: 100000 }, { etiqueta: 'TOTAL CON TEMPLADO', valor: null },
    ] });
    igual(q.totales_extra, [{ etiqueta: 'TOTAL CON VIDRIO ESPEJO', valor: 150000 }]);
    contiene(avisos.totales, 'TOTAL CON TEMPLADO');
  },
  'máximo 6 totales alternativos'() {
    const { q, avisos } = mapear({ totales: Array.from({ length: 8 }, (_, i) => ({ etiqueta: `OPCIÓN ${i}`, valor: i })) });
    igual(q.totales_extra.length, 6); contiene(avisos.totales, 'más de 6');
  },
  'ítems ilegibles: sin valor, resaltados y avisados; los renglones vacíos se ignoran'() {
    const { q, avisos } = mapear({ items: [
      item(), { ...item(), detalle: '', medidas: '', cantidad: '', valor: null, nota: '' }, item({ detalle: 'Espejo', valor: null, confianza: 'baja', nota: 'valor ilegible' }), item({ confianza: 'media' }),
    ], total: 200000 });
    igual(q.items.length, 3);
    igual(avisos.items, [{ indice: 1, confianza: 'baja', nota: 'valor ilegible' }, { indice: 2, confianza: 'media', nota: '' }]);
    contiene(avisos.advertencias, '1 ítem sin valor');
  },
  'documento sin ítems: un ítem vacío y aviso'() {
    const { q, avisos } = mapear({ items: [], total: null });
    igual(q.items, [{ detalle: '', cantidad: '', valor: null }]); contiene(avisos.advertencias, 'No se encontraron ítems');
  },
  'lectura vieja (sin campos nuevos)'() {
    const { q } = lecturaABorrador({ cliente: 'X', empresa: '', fecha: '', items: [item()], totales: [], advertencias: [] }, CONFIG, HOY);
    igual([q.cliente, q.cedula, q.condiciones, q.fecha, q.total_manual], ['X', '', CONFIG.condiciones, HOY, null]);
  },
};

/* ---------------------------------------------------------------- mini-corredor (sin dependencias) */
const texto = v => JSON.stringify(v);
function igual(a, b) { if (texto(a) !== texto(b)) throw new Error(`se esperaba ${texto(b)} y se obtuvo ${texto(a)}`); }
function contiene(lista, trozo) { if (!lista.some(x => x.includes(trozo))) throw new Error(`ningún aviso contiene "${trozo}": ${texto(lista)}`); }
const escribir = globalThis.print || console.log;
let fallas = 0;
for (const [nombre, fn] of Object.entries(pruebas)) {
  try { fn(); escribir('ok   ' + nombre); } catch (e) { fallas++; escribir('FALLA ' + nombre + ': ' + e.message); }
}
escribir(`${Object.keys(pruebas).length - fallas} de ${Object.keys(pruebas).length} pruebas JS pasaron`);
if (fallas) {
  if (globalThis.quit) globalThis.quit(1);
  else process.exit(1);
}
