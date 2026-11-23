// Convierte una lectura (factura o cotización leída de una foto o PDF) en un BORRADOR de cotización.
// Función pura (sin DOM, sin red): se prueba con `make test-js` (JavaScriptCore o Node).
//
// Regla de totales (ver docs/ARQUITECTURA.md, ADR-024):
//  a) Sin IVA ni descuento: si el total impreso es igual a la suma de los ítems, total automático;
//  b) si es distinto, total manual con el valor impreso y un aviso con la diferencia.
//  c) Con IVA o descuento, la fila principal es el SUBTOTAL (se rotula así solo en esta cotización con el texto
//     del PDF `total`) y se agregan como totales alternativos, en el orden de la factura: DESCUENTO, IVA x% y
//     TOTAL CON IVA (o TOTAL). La comparación (a/b) se hace entonces contra el subtotal impreso.
//  d) Los demás totales leídos con su etiqueta se agregan tal cual.
import { money } from './formato.js';

const MAX_ALTERNATIVOS = 6; // límite de la API
const TOLERANCIA = 1;       // pesos (redondeos)
const ETIQUETAS_YA_USADAS = new Set(['subtotal', 'sub total', 'total', 'iva', 'descuento', 'total con iva', 'total a pagar', 'neto a pagar']);

const limpio = s => String(s ?? '').trim();
const clave = s => limpio(s).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9%]+/g, ' ').trim();
const numero = v => (typeof v === 'number' && Number.isFinite(v) && v >= 0 ? Math.round(v) : null);
const porcentaje = p => (Number.isInteger(p) ? String(p) : String(p).replace('.', ','));

/** Cantidad de la cotización: lo que se leyó en Cant. (p. ej. "2 und") y las medidas, una por línea. */
function cantidadTexto(it) {
  const cant = limpio(it.cantidad), medidas = limpio(it.medidas);
  if (!cant || medidas.split('\n').some(l => clave(l) === clave(cant))) return medidas;
  return medidas ? `${cant}\n${medidas}` : cant;
}

export const itemDeLectura = it => ({ detalle: limpio(it.detalle), cantidad: cantidadTexto(it), valor: numero(it.valor) });

/**
 * @param {object} r       resultado de la lectura (GET /api/lecturas/{id})
 * @param {object} config  configuración del negocio (ciudad, intro, condiciones por defecto)
 * @param {string} hoy     fecha de hoy AAAA-MM-DD
 * @returns {{q: object, avisos: {advertencias: string[], items: {indice: number, confianza: string, nota: string}[], totales: string[]}}}
 */
export function lecturaABorrador(r, config, hoy) {
  const avisos = { advertencias: [...(r.advertencias || [])], items: [], totales: [] };

  const leidos = (r.items || []).map(itemDeLectura);
  const items = [];
  leidos.forEach((it, i) => {
    if (!it.detalle && !it.cantidad && it.valor === null) return; // renglón vacío del talonario
    const o = r.items[i];
    if (o.confianza !== 'alta' || limpio(o.nota)) avisos.items.push({ indice: items.length, confianza: o.confianza || 'alta', nota: limpio(o.nota) });
    items.push(it);
  });
  if (!items.length) {
    items.push({ detalle: '', cantidad: '', valor: null });
    avisos.advertencias.push('No se encontraron ítems en el documento.');
  }
  const sinValor = items.filter(i => i.valor === null && i.detalle).length;
  if (sinValor) avisos.advertencias.push(`${sinValor} ítem${sinValor > 1 ? 's' : ''} sin valor: complételos antes de guardar.`);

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
  const suma = items.reduce((a, i) => a + (i.valor || 0), 0);
  const iva = r.iva ? numero(r.iva.valor) : null;
  const descuento = numero(r.descuento);
  const hayIva = !!r.iva && (iva !== null || r.iva.porcentaje !== null && r.iva.porcentaje !== undefined);
  const subtotal = numero(r.subtotal), total = numero(r.total);
  const conIvaODescuento = hayIva || (descuento !== null && descuento > 0);

  const comparar = (impreso, nombre) => {
    if (impreso === null || Math.abs(impreso - suma) <= TOLERANCIA) return;
    q.total_manual = impreso;
    avisos.totales.push(`El ${nombre} impreso (${money(impreso)}) es distinto de la suma de los ítems (${money(suma)}): diferencia ${money(Math.abs(impreso - suma))}. Se usó el valor impreso.`);
  };

  if (!conIvaODescuento) {
    const impreso = total ?? subtotal;
    comparar(impreso, 'total');
    if (impreso === null) avisos.totales.push('No se leyó el total: se usa la suma de los ítems.');
  } else {
    q.textos = { total: 'SUBTOTAL' };
    comparar(subtotal, 'subtotal');
    const base = q.total_manual ?? suma;
    if (descuento) q.totales_extra.push({ etiqueta: 'DESCUENTO', valor: descuento });
    let valorIva = iva;
    if (hayIva) {
      const etiqueta = r.iva.porcentaje !== null && r.iva.porcentaje !== undefined ? `IVA ${porcentaje(r.iva.porcentaje)}%` : 'IVA';
      if (valorIva === null) {
        valorIva = Math.round((base - (descuento || 0)) * r.iva.porcentaje / 100);
        avisos.totales.push(`No se leyó el valor del IVA: se calculó ${etiqueta} = ${money(valorIva)}.`);
      }
      q.totales_extra.push({ etiqueta, valor: valorIva });
    }
    const calculado = Math.max(0, base - (descuento || 0) + (valorIva || 0));
    const etiquetaTotal = hayIva ? 'TOTAL CON IVA' : 'TOTAL';
    if (total === null) {
      avisos.totales.push(`No se leyó el total: se calculó ${money(calculado)}.`);
    } else if (Math.abs(total - calculado) > TOLERANCIA) {
      avisos.totales.push(`El total impreso (${money(total)}) no coincide con subtotal, descuento e IVA (${money(calculado)}): diferencia ${money(Math.abs(total - calculado))}. Se dejó el valor impreso.`);
    }
    q.totales_extra.push({ etiqueta: etiquetaTotal, valor: total ?? calculado });
  }

  for (const t of r.totales || []) {
    const etiqueta = limpio(t.etiqueta), valor = numero(t.valor);
    if (!etiqueta) continue;
    const k = clave(etiqueta);
    if (ETIQUETAS_YA_USADAS.has(k) || /^iva\b/.test(k) || q.totales_extra.some(x => clave(x.etiqueta) === k)) continue;
    if (valor === null) { avisos.totales.push(`Total "${etiqueta}" ilegible: no se agregó.`); continue; }
    if (q.totales_extra.length >= MAX_ALTERNATIVOS) { avisos.totales.push(`Hay más de ${MAX_ALTERNATIVOS} totales: no se agregó "${etiqueta}".`); continue; }
    q.totales_extra.push({ etiqueta: etiqueta.slice(0, 120), valor });
  }
  return { q, avisos };
}

/** ¿Hay algo que avisar al abrir el borrador? */
export const hayAvisos = a => !!a && (a.advertencias.length + a.items.length + a.totales.length) > 0;
