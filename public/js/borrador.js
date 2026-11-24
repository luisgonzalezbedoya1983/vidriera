// Convierte una lectura (factura o cotización leída de una foto o PDF) en un BORRADOR de cotización.
// Función pura (sin DOM, sin red): se prueba con `make test-js` (JavaScriptCore o Node).
//
// Regla de ítems y de totales: docs/ARQUITECTURA.md, ADR-025. En corto:
//  Ítems: el total de la línea leído manda. Si es divisible por la cantidad entera, unitario = total / cantidad;
//  si no, o si la cantidad no es entera (78,68 m²), cantidad 1 con el total de la línea y lo leído al detalle.
//  Totales:
//  a) Sin IVA ni descuento: si el total impreso es igual a la suma de los ítems, total automático; si es
//     distinto, total manual con el valor impreso y un aviso con la diferencia.
//  b) Con IVA o descuento: el TOTAL es lo que paga el cliente (total final impreso, como total manual) y
//     SUBTOTAL, DESCUENTO e IVA son filas que se dibujan antes. Si el total no se leyó, se calcula; un IVA cuyo
//     valor no se leyó no se inventa.
//  c) Los demás totales leídos con su etiqueta van como alternativos, después del TOTAL.
import { money, sumaItems } from './formato.js';
import { MAX_CANTIDAD, MAX_PESOS, itemVacio } from './items.js';

const MAX_FILAS = 6;        // filas de total: límite de la API
const UNIDAD = /^(\d{1,6})\s*(?:unidad(?:es)?|unds?|uds?|un|u|piezas?|pzas?|pzs?)?\.?$/i; // "2", "2 und": no dicen nada más
const SIN_TOTAL = 'No se leyó el total: se usa la suma de los ítems.';
const TOLERANCIA = 1;       // pesos (redondeos)
const ETIQUETAS_YA_USADAS = new Set(['subtotal', 'sub total', 'total', 'iva', 'descuento', 'total con iva', 'total a pagar', 'neto a pagar']);

const limpio = s => String(s ?? '').trim();
const clave = s => limpio(s).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9%]+/g, ' ').trim();
const numero = v => (typeof v === 'number' && Number.isFinite(v) && v >= 0 ? Math.round(v) : null);
const porcentaje = p => (Number.isInteger(p) ? String(p) : String(p).replace('.', ','));

const cantidadEntera = v => (Number.isInteger(v) && v >= 1 && v <= MAX_CANTIDAD ? v : null);

/** { n: entero o null si no sirve como cantidad, texto: lo leído, sobra: el texto dice más que el número }. */
function leerCantidad(it) {
  const texto = limpio(it.cantidad), unidad = UNIDAD.exec(texto);
  const num = typeof it.cantidad_numero === 'number' ? it.cantidad_numero : null;
  if (!texto && num === null) return { n: 1, texto: '', sobra: false };
  // Las lecturas de antes de la 0.4.0 no traen cantidad_numero: se saca del texto si es solo un número.
  const n = num !== null ? cantidadEntera(num) : unidad ? cantidadEntera(Number(unidad[1])) : null;
  return { n, texto: texto || String(num).replace('.', ','), sobra: !!texto && !(unidad && Number(unidad[1]) === n) };
}

/** Ítem de la cotización a partir de un ítem leído: { item, notas: avisos para la persona }. */
export function itemDeLectura(it) {
  const { n, texto, sobra } = leerCantidad(it);
  const total = numero(it.valor), unitario = numero(it.valor_unitario), notas = [];
  const medidas = limpio(it.medidas);
  let cantidad = n ?? 1, valor = null, conTexto = sobra;
  const uno = () => { cantidad = 1; valor = total; conTexto = !!texto && !(n === 1 && !sobra); };
  if (n === null) {
    uno();
    if (total !== null) notas.push(`Cantidad leída "${texto}": no es un número entero, quedó cantidad 1 con el total de la línea.`);
    else notas.push(`Cantidad leída "${texto}": no es un número entero, quedó cantidad 1${unitario !== null ? ` sin valor (unitario leído: ${money(unitario)})` : ''}.`);
  } else if (total === null) {
    if (unitario !== null && unitario * n <= MAX_PESOS) valor = unitario;
    else if (unitario !== null) notas.push(`El valor unitario leído (${money(unitario)}) por la cantidad es demasiado grande: escríbalo.`);
  } else {
    const coincide = unitario !== null && unitario * n === total;
    if (total % n === 0) valor = total / n; else uno();
    if (unitario !== null && !coincide) {
      const como = cantidad === n ? `quedó unitario ${money(valor)}` : 'quedó cantidad 1 con ese total';
      notas.push(`Unitario leído ${money(unitario)} × ${n} no da el total leído ${money(total)}: se conservó el total (${como}).`);
    } else if (cantidad !== n) {
      notas.push(`El total de la línea (${money(total)}) no es divisible por ${n}: quedó cantidad 1 con ese total.`);
    }
  }
  const repetida = conTexto && medidas.split('\n').some(l => clave(l) === clave(texto));
  const detalle = [limpio(it.detalle), medidas, conTexto && !repetida ? `Cantidad: ${texto}` : ''].filter(Boolean).join('\n');
  return { item: { detalle, cantidad, valor_unitario: valor }, notas };
}

/**
 * @param {object} r       resultado de la lectura (GET /api/lecturas/{id})
 * @param {object} config  configuración del negocio (ciudad, intro, condiciones por defecto)
 * @param {string} hoy     fecha de hoy AAAA-MM-DD
 * @returns {{q: object, avisos: {advertencias: string[], items: {indice: number, confianza: string, nota: string}[], totales: string[]}}}
 */
export function lecturaABorrador(r, config, hoy) {
  const avisos = { advertencias: [...(r.advertencias || [])], items: [], totales: [] };

  const items = [];
  for (const o of r.items || []) {
    if (!limpio(o.detalle) && !limpio(o.medidas) && !limpio(o.cantidad) && numero(o.valor) === null && numero(o.valor_unitario) === null) continue; // renglón vacío del talonario
    const { item, notas } = itemDeLectura(o);
    const nota = [limpio(o.nota), ...notas].filter(Boolean).join(' ');
    if (o.confianza !== 'alta' || nota) avisos.items.push({ indice: items.length, confianza: o.confianza || 'alta', nota });
    items.push(item);
  }
  if (!items.length) {
    items.push(itemVacio());
    avisos.advertencias.push('No se encontraron ítems en el documento.');
  }
  const sinValor = items.filter(i => i.valor_unitario === null && i.detalle).length;
  if (sinValor) avisos.advertencias.push(`${sinValor} ítem${sinValor > 1 ? 's' : ''} sin valor: complételo${sinValor > 1 ? 's' : ''} antes de guardar.`);

  let fecha = r.fecha_iso || null;
  if (!fecha) {
    fecha = hoy;
    avisos.advertencias.push(limpio(r.fecha) ? `Fecha leída "${limpio(r.fecha)}" sin año claro: se puso la de hoy.` : 'No se leyó la fecha: se puso la de hoy.');
  }

  const condiciones = (r.condiciones || []).map(limpio).filter(Boolean);

  const q = {
    id: null, numero: null,
    cliente: limpio(r.cliente), empresa: limpio(r.empresa), cedula: limpio(r.cedula_nit), proyecto: limpio(r.proyecto),
    ciudad: limpio(r.ciudad) || config.ciudad, fecha, intro: config.intro,
    condiciones: condiciones.length ? condiciones.join('\n') : config.condiciones,
    items, total_manual: null, mostrar_total: true, totales_extra: [],
    plantilla_pdf: null, dias_validez: null, textos: {}, version: null, envios: 0, lectura_id: null,
  };

  /* -------------------------------------------------------------- totales */
  const suma = sumaItems(items);
  const iva = r.iva ? numero(r.iva.valor) : null;
  const descuento = numero(r.descuento);
  const hayIva = !!r.iva && (iva !== null || r.iva.porcentaje !== null && r.iva.porcentaje !== undefined);
  const subtotal = numero(r.subtotal), total = numero(r.total);
  const conIvaODescuento = hayIva || (descuento !== null && descuento > 0);

  const distinto = (impreso, nombre, uso) => {
    if (impreso === null || Math.abs(impreso - suma) <= TOLERANCIA) return false;
    avisos.totales.push(`El ${nombre} impreso (${money(impreso)}) es distinto de la suma de los ítems (${money(suma)}): diferencia ${money(Math.abs(impreso - suma))}. ${uso}`);
    return true;
  };

  if (!conIvaODescuento) {
    const impreso = total ?? subtotal;
    if (distinto(impreso, 'total', 'Se usó el valor impreso.')) q.total_manual = impreso;
    if (impreso === null) avisos.totales.push(SIN_TOTAL);
  } else {
    const porc = hayIva && typeof r.iva.porcentaje === 'number' ? r.iva.porcentaje : null;
    const etiquetaIva = porc !== null ? `IVA ${porcentaje(porc)}%` : 'IVA';
    const base = subtotal ?? (suma > 0 ? suma : null);
    const ivaCompleto = !hayIva || iva !== null;
    if (subtotal !== null) distinto(subtotal, 'subtotal', 'Se dejó el valor impreso.');
    const filas = [['SUBTOTAL', base], ['DESCUENTO', descuento || null], [etiquetaIva, hayIva ? iva : null]]
      .filter(([, valor]) => valor !== null)
      .map(([etiqueta, valor]) => ({ etiqueta, valor, antes_del_total: true }));
    if (!ivaCompleto) avisos.totales.push(`No se leyó el valor del ${etiquetaIva}: no se agregó esa fila. Complétela si la necesita.`);
    if (total === null && (base === null || !ivaCompleto)) {
      const leido = filas.filter(f => f.etiqueta !== 'SUBTOTAL' || subtotal !== null).map(f => `${f.etiqueta} ${money(f.valor)}`);
      avisos.totales.push(`No se leyó el total ni se puede calcular: se usa la suma de los ítems.${leido.length ? ` Leído: ${leido.join(', ')}.` : ''}`);
    } else {
      if (subtotal === null && base !== null) avisos.totales.push(`No se leyó el subtotal: se puso la suma de los ítems (${money(base)}).`);
      const calculado = base !== null && ivaCompleto ? Math.max(0, base - (descuento || 0) + (iva || 0)) : null;
      if (total === null) {
        avisos.totales.push(`No se leyó el total: se calculó subtotal − descuento + IVA = ${money(calculado)}.`);
      } else if (calculado !== null && Math.abs(total - calculado) > TOLERANCIA) {
        avisos.totales.push(`El total impreso (${money(total)}) no coincide con subtotal, descuento e IVA (${money(calculado)}): diferencia ${money(Math.abs(total - calculado))}. Se dejó el valor impreso.`);
      }
      q.total_manual = total ?? calculado;
      q.totales_extra.push(...filas);
    }
  }

  for (const t of r.totales || []) {
    const etiqueta = limpio(t.etiqueta), valor = numero(t.valor);
    if (!etiqueta) continue;
    const k = clave(etiqueta);
    if (ETIQUETAS_YA_USADAS.has(k) || /^iva\b/.test(k) || q.totales_extra.some(x => clave(x.etiqueta) === k)) continue;
    if (valor === null) { avisos.totales.push(`Total "${etiqueta}" ilegible: no se agregó.`); continue; }
    if (q.totales_extra.length >= MAX_FILAS) { avisos.totales.push(`Hay más de ${MAX_FILAS} filas de total: no se agregó "${etiqueta}".`); continue; }
    q.totales_extra.push({ etiqueta: etiqueta.slice(0, 120), valor, antes_del_total: false });
  }
  // Sin TOTAL a secas, y con una opción con etiqueta igual a la suma: esa fila ya es el total; no se repite.
  if (!conIvaODescuento && total === null && subtotal === null
      && q.totales_extra.some(x => !x.antes_del_total && Math.abs(x.valor - suma) <= TOLERANCIA)) {
    q.mostrar_total = false;
    avisos.totales = avisos.totales.filter(a => a !== SIN_TOTAL);
    avisos.totales.push('La fila TOTAL quedó oculta porque el documento solo trae totales con etiqueta. Si cambia los ítems, actualícelos a mano.');
  }
  return { q, avisos };
}

/** ¿Hay algo que avisar al abrir el borrador? */
export const hayAvisos = a => !!a && (a.advertencias.length + a.items.length + a.totales.length) > 0;
