// Conversión de ítems viejos y reglas de medidas (mismos casos que Python: tests/datos/medidas.json).
import { convertirBorrador, convertirItem, subtotal } from '../../public/js/items.js';
import { conSugerencia, medidasDe, sinMedidas } from '../../public/js/medidas.js';

const esNode = typeof process !== 'undefined' && process.versions && process.versions.node;
const leer = esNode ? (await import('node:fs')).readFileSync : globalThis.readFile;
const casos = JSON.parse(esNode ? leer('tests/datos/medidas.json', 'utf8') : leer('tests/datos/medidas.json'));
const viejo = (cantidad, valor, detalle = 'Ventana') => convertirItem({ detalle, cantidad, valor });

const pruebas = {
  'sinMedidas: mismos casos que el servidor'() {
    for (const c of casos) { igual(sinMedidas(c.texto), c.limpio); igual(sinMedidas(c.limpio), c.limpio); }
  },
  'medidasDe conserva líneas y fragmentos'() {
    igual(medidasDe('Ventana de 1.20x1.50 ref 744\n2.00x1.00=2\n\n18 unidades'), ['1.20x1.50', '2.00x1.00=2', '18 unidades']);
    igual(medidasDe('Vidrio 3+3 ref 744, 4 mm'), []);
    igual(medidasDe('vent\n2'), ['2']);
  },
  'elegir una sugerencia no borra las medidas escritas'() {
    igual(conSugerencia('vent corred 1.20x1.50\n0.80x1.00=1\n1.8 m²', 'Ventana corrediza ref 744'), 'Ventana corrediza ref 744\n1.20x1.50\n0.80x1.00=1\n1.8 m²');
    igual(conSugerencia('vent', 'Ventana corrediza'), 'Ventana corrediza');
  },
  'cantidad entera y valor divisible'() {
    igual(viejo('4', 1000), { detalle: 'Ventana', cantidad: 4, valor_unitario: 250 });
    igual(viejo(' 1 ', 1000), { detalle: 'Ventana', cantidad: 1, valor_unitario: 1000 });
    igual(viejo('3', 0), { detalle: 'Ventana', cantidad: 3, valor_unitario: 0 });
  },
  'no divisible o con texto: cantidad 1 y el texto al detalle'() {
    igual(viejo('3', 1000), { detalle: 'Ventana\n3', cantidad: 1, valor_unitario: 1000 });
    igual(viejo('2 und\n1x1', 1000), { detalle: 'Ventana\n2 und\n1x1', cantidad: 1, valor_unitario: 1000 });
    igual(viejo('1x1', 5, ''), { detalle: '1x1', cantidad: 1, valor_unitario: 5 });
    for (const raro of ['0', '-2', '2.5', '007', '9999999', '１']) igual(viejo(raro, 10).detalle, 'Ventana\n' + raro);
  },
  'vacío o "1" no agregan nada; null sigue null'() {
    igual(viejo('', 10).detalle, 'Ventana');
    igual(viejo('', null), { detalle: 'Ventana', cantidad: 1, valor_unitario: null });
    igual(viejo('2', null), { detalle: 'Ventana', cantidad: 2, valor_unitario: null });
    igual(viejo('2 und', null), { detalle: 'Ventana\n2 und', cantidad: 1, valor_unitario: null });
  },
  'el total de cada línea no cambia'() {
    for (const c of ['', '1', '2', '3', '7', '2 und', '1.2x1']) for (const v of [0, 1, 7, 100, 999999999999]) igual(subtotal(viejo(c, v)), v);
  },
  'un borrador nuevo queda igual y uno viejo se convierte una sola vez'() {
    const q = convertirBorrador({ cliente: 'X', items: [{ detalle: 'a', cantidad: '2', valor: 10 }], totales_extra: [{ etiqueta: 'T', valor: 1 }] });
    igual(q, { cliente: 'X', items: [{ detalle: 'a', cantidad: 2, valor_unitario: 5 }], totales_extra: [{ etiqueta: 'T', valor: 1, antes_del_total: false }] });
    igual(convertirBorrador(q), q);
  },
};
const texto = v => JSON.stringify(v);
function igual(a, b) { if (texto(a) !== texto(b)) throw new Error(`se esperaba ${texto(b)} y se obtuvo ${texto(a)}`); }
const escribir = globalThis.print || console.log;
let fallas = 0;
for (const [nombre, fn] of Object.entries(pruebas)) {
  try { fn(); escribir('ok   ' + nombre); } catch (e) { fallas++; escribir('FALLA ' + nombre + ': ' + e.message); }
}
escribir(`${Object.keys(pruebas).length - fallas} de ${Object.keys(pruebas).length} pruebas JS pasaron`);
if (fallas) { if (globalThis.quit) globalThis.quit(1); else process.exit(1); }
