// Formatos compartidos por la interfaz y los PDF (sin DOM: también corre en JavaScriptCore/Node).
export const MES = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic'];

export const digits = s => String(s ?? '').replace(/\D/g, '');
/** 23443000 -> "$23.443.000" */
export const money = n => '$' + String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
/** Igual que money pero sin el signo, para los campos de texto. */
export const miles = n => (n === null || n === undefined || n === '') ? '' : money(n).slice(1);
/** "1.234.000" -> 1234000 ; "" -> null */
export const leerPesos = s => { const d = digits(s); return d ? Number(d) : null; };
export const numTxt = n => n ? String(n).padStart(3, '0') : '';
/** "2026-11-14" -> "14 Nov 2026" */
export const fFecha = s => { if (!s) return ''; const [y, m, d] = s.split('-'); return `${+d} ${MES[+m - 1]} ${y}`; };
export const pad2 = n => String(n).padStart(2, '0');
export const hoy = () => { const d = new Date(); return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()); };

/** COTIZACION_<PROYECTO o CLIENTE en mayúsculas sin tildes>_<NNN>.pdf */
export const nombreArchivo = x => {
  const base = (x.proyecto || x.cliente || 'CLIENTE').normalize('NFD').replace(/[̀-ͯ]/g, '')
    .toUpperCase().replace(/[^A-Z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 40) || 'CLIENTE';
  return `COTIZACION_${base}_${numTxt(x.numero)}.pdf`;
};

/** Suma de m² de líneas tipo "2.90x3.40=1" (igual que el prototipo). */
export function m2(txt) {
  let s = 0, n = 0;
  const re = /(\d+(?:[.,]\d+)?|[.,]\d+)\s*[xX×*]\s*(\d+(?:[.,]\d+)?|[.,]\d+)(?:\s*=\s*(\d+))?/g;
  for (const m of String(txt).matchAll(re)) {
    const a = parseFloat(m[1].replace(',', '.')), b = parseFloat(m[2].replace(',', '.'));
    s += a * b * (m[3] ? +m[3] : 1); n++;
  }
  return { s, n };
}

export const sumaItems = items => items.reduce((a, i) => a + (Number(i.valor) || 0), 0);
export const totalPrincipal = q => (q.total_manual !== null && q.total_manual !== undefined) ? q.total_manual : sumaItems(q.items);
export const totalMostrado = q => (q.mostrar_total !== false || !q.totales_extra.length) ? totalPrincipal(q) : (q.totales_extra[0].valor || 0);
