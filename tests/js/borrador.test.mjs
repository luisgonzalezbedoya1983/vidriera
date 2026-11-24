// Pruebas del mapeo lectura -> borrador. Se ejecutan con JavaScriptCore (macOS) o Node: `make test-js`.
import { hayAvisos, lecturaABorrador } from '../../public/js/borrador.js';
import { hayTotalesFijos, subtotalDesactualizado, sumaItems, totalAutomatico, totalMostrado, totalPrincipal } from '../../public/js/formato.js';

const CONFIG = { ciudad: 'Pereira', intro: 'A Continuación…', condiciones: '*Condiciones de la configuración' };
const HOY = '2026-11-24';
const item = (o = {}) => ({ detalle: 'Vidrio templado 6 mm', medidas: '', cantidad: '', cantidad_numero: null, valor_unitario: null, valor: 100000, confianza: 'alta', nota: '', ...o });
const lectura = (o = {}) => ({
  tipo_documento: 'factura', numero_documento: '', cliente: 'Ana Ejemplo', empresa: '', cedula_nit: '', ciudad: '', proyecto: '',
  fecha: '12/11/26', fecha_iso: '2026-11-12', emisor: '', moneda: 'COP', items: [item()],
  subtotal: null, iva: null, descuento: null, total: 100000, totales: [], condiciones: [], advertencias: [], ...o,
});
const mapear = o => lecturaABorrador(lectura(o), CONFIG, HOY);
const uno = o => { const { q, avisos } = mapear({ items: [item(o)], total: null }); return [q.items[0], avisos.items[0]?.nota ?? '']; };
const antes = (etiqueta, valor) => ({ etiqueta, valor, antes_del_total: true });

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
  'detalle + medidas en líneas nuevas, cantidad entera y unitario'() {
    const { q, avisos } = mapear({ items: [
      item({ cantidad: '2 und', cantidad_numero: 2, medidas: '1.20x1.50=2\n0.80x1.00=1', valor_unitario: 50000 }),
      item({ medidas: '2x2' }), item({ cantidad: '4', cantidad_numero: 4, valor: 1000 }),
    ], total: 201000 });
    igual(q.items, [
      { detalle: 'Vidrio templado 6 mm\n1.20x1.50=2\n0.80x1.00=1', cantidad: 2, valor_unitario: 50000 },
      { detalle: 'Vidrio templado 6 mm\n2x2', cantidad: 1, valor_unitario: 100000 },
      { detalle: 'Vidrio templado 6 mm', cantidad: 4, valor_unitario: 250 },
    ]);
    igual(hayAvisos(avisos), false); igual(q.total_manual, null);
  },
  'cantidad con más texto o con unidad de medida: entera, y el texto no se pierde'() {
    igual(uno({ cantidad: '2 ventanas', cantidad_numero: 2 }), [{ detalle: 'Vidrio templado 6 mm\nCantidad: 2 ventanas', cantidad: 2, valor_unitario: 50000 }, '']);
    igual(uno({ cantidad: '5 m²', cantidad_numero: 5, medidas: '5 m²' })[0], { detalle: 'Vidrio templado 6 mm\n5 m²', cantidad: 5, valor_unitario: 20000 });
  },
  'cantidad no entera: 1 con el total de la línea, la cantidad al detalle y aviso'() {
    const [it, nota] = uno({ cantidad: '78,68 m²', cantidad_numero: 78.68, valor_unitario: 297954, valor: 23443000 });
    igual(it, { detalle: 'Vidrio templado 6 mm\nCantidad: 78,68 m²', cantidad: 1, valor_unitario: 23443000 });
    tiene(nota, '78,68 m²'); tiene(nota, 'cantidad 1');
    igual(uno({ cantidad: '', cantidad_numero: 2.5 })[0].detalle, 'Vidrio templado 6 mm\nCantidad: 2,5');
    for (const malo of [0, -3, 200000]) igual(uno({ cantidad: '', cantidad_numero: malo })[0].cantidad, 1);
    const [sin, n2] = uno({ cantidad: '1.5', cantidad_numero: 1.5, valor_unitario: 7, valor: null });
    igual([sin.cantidad, sin.valor_unitario], [1, null]); tiene(n2, 'unitario leído: $7');
  },
  'total de la línea no divisible: cantidad 1, conserva el total y avisa'() {
    const [it, nota] = uno({ cantidad: '3', cantidad_numero: 3 });
    igual(it, { detalle: 'Vidrio templado 6 mm\nCantidad: 3', cantidad: 1, valor_unitario: 100000 });
    tiene(nota, 'no es divisible por 3');
  },
  'unitario × cantidad no coincide: se conserva el total leído y avisa'() {
    const [a, na] = uno({ cantidad: '2', cantidad_numero: 2, valor_unitario: 30000, valor: 100000 });
    igual(a, { detalle: 'Vidrio templado 6 mm', cantidad: 2, valor_unitario: 50000 }); tiene(na, 'se conservó el total');
    const [b, nb] = uno({ cantidad: '3', cantidad_numero: 3, valor_unitario: 30000, valor: 100000 });
    igual(b, { detalle: 'Vidrio templado 6 mm\nCantidad: 3', cantidad: 1, valor_unitario: 100000 }); tiene(nb, 'quedó cantidad 1');
  },
  'solo unitario leído, o sin ningún valor'() {
    igual(uno({ cantidad: '2', cantidad_numero: 2, valor_unitario: 30000, valor: null })[0], { detalle: 'Vidrio templado 6 mm', cantidad: 2, valor_unitario: 30000 });
    igual(uno({ cantidad: '2', cantidad_numero: 2, valor: null })[0], { detalle: 'Vidrio templado 6 mm', cantidad: 2, valor_unitario: null });
    tiene(uno({ cantidad: '90000', cantidad_numero: 90000, valor_unitario: 99999999, valor: null })[1], 'demasiado grande');
  },
  'el total de cada línea leída no cambia nunca'() {
    for (const n of [null, 1, 2, 3, 7, 2.5, 0]) for (const u of [null, 5000, 33333]) for (const t of [0, 1, 99999, 100000, 23443000]) {
      const [it] = uno({ cantidad: n === null ? '' : String(n), cantidad_numero: n, valor_unitario: u, valor: t });
      igual(it.cantidad * it.valor_unitario, t);
    }
  },
  'nota calculada por el servidor: se muestra'() {
    const { q, avisos } = mapear({ items: [item({ cantidad: '2 und', cantidad_numero: 2, valor_unitario: 50000, valor: 100000, nota: 'Valor calculado: $50.000 × 2.' })] });
    igual(q.items[0].valor_unitario, 50000);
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
  'IVA 19 %: el TOTAL es el total final; SUBTOTAL e IVA van antes'() {
    const { q, avisos } = mapear({ items: [item({ valor: 2000000 })], subtotal: 2000000, iva: { valor: 380000, porcentaje: 19 }, total: 2380000 });
    igual([q.total_manual, q.mostrar_total, q.textos], [2380000, true, {}]);
    igual(q.totales_extra, [antes('SUBTOTAL', 2000000), antes('IVA 19%', 380000)]);
    igual(avisos.totales, []);
    igual([totalPrincipal(q), totalMostrado(q)], [2380000, 2380000]);
  },
  'descuento sin IVA'() {
    const { q, avisos } = mapear({ subtotal: 100000, descuento: 10000, total: 90000 });
    igual(q.total_manual, 90000);
    igual(q.totales_extra, [antes('SUBTOTAL', 100000), antes('DESCUENTO', 10000)]);
    igual(avisos.totales, []);
  },
  'sin total impreso: subtotal − descuento + IVA, con aviso'() {
    const { q, avisos } = mapear({ subtotal: 100000, descuento: 10000, iva: { valor: 17100, porcentaje: 19 }, total: null });
    igual(q.total_manual, 107100);
    igual(q.totales_extra.map(t => t.etiqueta), ['SUBTOTAL', 'DESCUENTO', 'IVA 19%']);
    contiene(avisos.totales, 'se calculó subtotal − descuento + IVA = $107.100');
  },
  'sin subtotal: la suma de los ítems, con aviso'() {
    const { q, avisos } = mapear({ subtotal: null, iva: { valor: 19000, porcentaje: 19 }, total: 119000 });
    igual(q.totales_extra, [antes('SUBTOTAL', 100000), antes('IVA 19%', 19000)]); igual(q.total_manual, 119000);
    contiene(avisos.totales, 'No se leyó el subtotal');
  },
  'la aritmética no cuadra: manda el total impreso, con la diferencia'() {
    const { q, avisos } = mapear({ subtotal: 110000, descuento: 10000, iva: { valor: 5500, porcentaje: 5.5 }, total: 999999 });
    igual(q.total_manual, 999999);
    igual(q.totales_extra, [antes('SUBTOTAL', 110000), antes('DESCUENTO', 10000), antes('IVA 5,5%', 5500)]);
    contiene(avisos.totales, 'El subtotal impreso ($110.000)');
    contiene(avisos.totales, 'no coincide'); contiene(avisos.totales, 'diferencia $894.499');
  },
  'valor del IVA no leído: no se inventa'() {
    const { q, avisos } = mapear({ subtotal: 100000, iva: { valor: null, porcentaje: 19 }, total: 119000 });
    igual(q.totales_extra, [antes('SUBTOTAL', 100000)]); igual(q.total_manual, 119000);
    contiene(avisos.totales, 'No se leyó el valor del IVA 19%');
    const b = mapear({ subtotal: 100000, descuento: 5, iva: { valor: null, porcentaje: 19 }, total: null });
    igual([b.q.total_manual, b.q.totales_extra], [null, []]);
    contiene(b.avisos.totales, 'ni se puede calcular'); contiene(b.avisos.totales, 'SUBTOTAL $100.000, DESCUENTO $5');
  },
  'IVA 0 leído y documento sin valores por ítem'() {
    igual(mapear({ subtotal: 100000, iva: { valor: 0, porcentaje: null }, total: 100000 }).q.totales_extra, [antes('SUBTOTAL', 100000), antes('IVA', 0)]);
    const { q } = mapear({ items: [item({ valor: null })], subtotal: null, iva: { valor: 19, porcentaje: 19 }, total: 119 });
    igual([q.total_manual, q.totales_extra], [119, [antes('IVA 19%', 19)]]);
    igual(mapear({ items: [item({ valor: null })], iva: { valor: 19, porcentaje: 19 }, total: null }).q.totales_extra, []);
  },
  'edición posterior: los totales no se recalculan, se avisa y se puede volver al automático'() {
    const { q } = mapear({ subtotal: 100000, iva: { valor: 19000, porcentaje: 19 }, total: 119000, totales: [{ etiqueta: 'TOTAL CON ESPEJO', valor: 150000 }] });
    igual([hayTotalesFijos(q), subtotalDesactualizado(q)], [true, false]);
    q.items[0].cantidad = 2;
    igual([totalPrincipal(q), sumaItems(q.items), subtotalDesactualizado(q)], [119000, 200000, true]);
    q.items[0].cantidad = 1; igual(subtotalDesactualizado(q), false);
    q.items.push({ detalle: 'x', cantidad: 1, valor_unitario: 5 }); igual(subtotalDesactualizado(q), true);
    totalAutomatico(q);
    igual([q.total_manual, q.totales_extra.map(t => t.etiqueta), totalPrincipal(q)], [null, ['TOTAL CON ESPEJO'], 100005]);
    igual([hayTotalesFijos(q), subtotalDesactualizado(q)], [false, false]);
    const oculto = { items: [], total_manual: 1, mostrar_total: false, totales_extra: [antes('SUBTOTAL', 1)] };
    totalAutomatico(oculto); igual(oculto.mostrar_total, true);
  },
  'si no se muestra el TOTAL, la lista usa el primer alternativo de verdad'() {
    const q = { items: [], total_manual: 119, mostrar_total: false, totales_extra: [antes('SUBTOTAL', 100), { etiqueta: 'B', valor: 7, antes_del_total: false }] };
    igual(totalMostrado(q), 7);
    igual(totalMostrado({ ...q, totales_extra: [antes('SUBTOTAL', 100)] }), 119);
  },
  'totales alternativos tal cual, sin repetir los explícitos'() {
    const { q, avisos } = mapear({ totales: [
      { etiqueta: 'TOTAL CON VIDRIO ESPEJO', valor: 150000 }, { etiqueta: 'Total', valor: 100000 }, { etiqueta: 'IVA 19%', valor: 1 },
      { etiqueta: 'Subtotal:', valor: 100000 }, { etiqueta: 'TOTAL CON TEMPLADO', valor: null },
    ] });
    igual(q.totales_extra, [{ etiqueta: 'TOTAL CON VIDRIO ESPEJO', valor: 150000, antes_del_total: false }]);
    contiene(avisos.totales, 'TOTAL CON TEMPLADO');
  },
  'solo totales con etiqueta: se conservan todos y se oculta la fila TOTAL'() {
    const item = { detalle: 'a', medidas: '', cantidad: '1', cantidad_numero: 1, valor_unitario: null, valor: 100000, confianza: 'alta', nota: '' };
    const totales = [{ etiqueta: 'TOTAL VIDRIO TRANSPARENTE', valor: 100000 }, { etiqueta: 'TOTAL CON VIDRIO ESPEJO', valor: 150000 }];
    const { q, avisos } = mapear({ items: [item], total: null, subtotal: null, totales });
    igual([q.mostrar_total, q.total_manual, q.totales_extra.map(t => t.etiqueta), totalMostrado(q)],
      [false, null, ['TOTAL VIDRIO TRANSPARENTE', 'TOTAL CON VIDRIO ESPEJO'], 100000]);
    contiene(avisos.totales, 'oculta');
    igual(avisos.totales.some(a => a.startsWith('No se leyó el total')), false);
    igual(mapear({ items: [item], total: null, subtotal: null, totales: [totales[1]] }).q.mostrar_total, true);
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
    igual(q.items, [{ detalle: '', cantidad: 1, valor_unitario: null }]); contiene(avisos.advertencias, 'No se encontraron ítems');
  },
  'lectura vieja (sin campos nuevos)'() {
    const { q } = lecturaABorrador({ cliente: 'X', empresa: '', fecha: '', items: [item()], totales: [], advertencias: [] }, CONFIG, HOY);
    igual([q.cliente, q.cedula, q.condiciones, q.fecha, q.total_manual], ['X', '', CONFIG.condiciones, HOY, null]);
    const vieja = o => lecturaABorrador({ items: [{ detalle: 'Espejo', medidas: '', valor: 100000, confianza: 'alta', nota: '', ...o }] }, CONFIG, HOY).q.items[0];
    igual(vieja({ cantidad: '4 und' }), { detalle: 'Espejo', cantidad: 4, valor_unitario: 25000 });
    igual(vieja({ cantidad: '4 cuerpos' }), { detalle: 'Espejo\nCantidad: 4 cuerpos', cantidad: 1, valor_unitario: 100000 });
    igual(vieja({ medidas: '1x1=2' }), { detalle: 'Espejo\n1x1=2', cantidad: 1, valor_unitario: 100000 });
  },
};

/* ---------------------------------------------------------------- mini-corredor (sin dependencias) */
const texto = v => JSON.stringify(v);
function igual(a, b) { if (texto(a) !== texto(b)) throw new Error(`se esperaba ${texto(b)} y se obtuvo ${texto(a)}`); }
function tiene(s, trozo) { if (!s.includes(trozo)) throw new Error(`"${s}" no contiene "${trozo}"`); }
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
