// Ítems de la cotización: cantidad (entero >= 1), valor unitario (pesos o null) y subtotal = cantidad × unitario.
export const MAX_CANTIDAD = 100000;
export const MAX_PESOS = 999999999999;

export const itemVacio = () => ({ detalle: '', cantidad: 1, valor_unitario: null });
export const entero = v => (typeof v === 'number' && Number.isInteger(v) ? v : null);
export const cantidadValida = v => { const n = entero(v); return n !== null && n >= 1 && n <= MAX_CANTIDAD ? n : null; };
export const subtotal = it => (it.valor_unitario === null || it.valor_unitario === undefined ? null : it.cantidad * it.valor_unitario);
export const itemConTexto = it => !!it.detalle.trim() || it.valor_unitario !== null;

/**
 * Convierte un ítem del formato anterior a la 0.5.0 ({detalle, cantidad: texto, valor: total de la línea}) con las
 * mismas reglas de la migración 0006: el total de la línea no cambia y no se pierde ningún texto.
 */
export function convertirItem(it) {
  if (it && 'valor_unitario' in it) {
    return { detalle: String(it.detalle ?? ''), cantidad: cantidadValida(it.cantidad) ?? 1, valor_unitario: entero(it.valor_unitario) };
  }
  const detalle = String(it?.detalle ?? ''), texto = String(it?.cantidad ?? ''), t = texto.trim();
  const valor = entero(it?.valor);
  if (/^[1-9][0-9]{0,5}$/.test(t) && Number(t) <= MAX_CANTIDAD) {
    const n = Number(t);
    if (valor === null) return { detalle, cantidad: n, valor_unitario: null };
    if (valor % n === 0) return { detalle, cantidad: n, valor_unitario: valor / n };
  }
  const conTexto = !t || t === '1' ? detalle : detalle ? `${detalle}\n${texto}` : texto;
  return { detalle: conTexto, cantidad: 1, valor_unitario: valor };
}

/** Borrador guardado en el navegador por una versión anterior. */
export function convertirBorrador(q) {
  return {
    ...q,
    items: (q.items || []).map(convertirItem),
    totales_extra: (q.totales_extra || []).map(t => ({ ...t, antes_del_total: !!t.antes_del_total })),
  };
}
