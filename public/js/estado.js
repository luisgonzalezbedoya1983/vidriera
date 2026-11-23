// Estado de la cotización abierta y borrador local (localStorage).
import { hoy } from './formato.js';

const LS = {
  get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* sin espacio o modo privado */ } },
  del(k) { try { localStorage.removeItem(k); } catch (e) { /* nada */ } },
};
export { LS };

export const estado = {
  cfg: null,          // configuración del negocio (GET /api/config)
  esquema: [],        // textos editables del PDF (GET /api/config/esquema)
  q: null,            // cotización abierta
  dirty: false,       // hay cambios sin guardar
  ediciones: 0,       // contador para saber si se editó mientras se guardaba
};

export const itemVacio = () => ({ detalle: '', cantidad: '', valor: null });

export function blank() {
  const c = estado.cfg;
  return {
    id: null, numero: null, cliente: '', empresa: '', cedula: '', proyecto: '',
    ciudad: c.ciudad, fecha: hoy(), intro: c.intro, condiciones: c.condiciones,
    items: [itemVacio()], total_manual: null, mostrar_total: true, totales_extra: [],
    plantilla_pdf: null, dias_validez: null, textos: {}, version: null, envios: 0,
  };
}

/** Normaliza una cotización que viene del servidor al formato del editor. */
export function desdeServidor(c) {
  return {
    id: c.id, numero: c.numero, cliente: c.cliente, empresa: c.empresa, cedula: c.cedula, proyecto: c.proyecto,
    ciudad: c.ciudad, fecha: c.fecha || '', intro: c.intro, condiciones: c.condiciones,
    items: c.items.length ? c.items.map(i => ({ detalle: i.detalle, cantidad: i.cantidad, valor: i.valor })) : [itemVacio()],
    total_manual: c.total_manual, mostrar_total: c.mostrar_total,
    totales_extra: c.totales_extra.map(t => ({ etiqueta: t.etiqueta, valor: t.valor })),
    plantilla_pdf: c.plantilla_pdf, dias_validez: c.dias_validez, textos: { ...c.textos },
    version: c.version, envios: c.envios,
  };
}

/** Cuerpo para POST/PUT (sin campos calculados). */
export function paraEnviar(q) {
  return {
    cliente: q.cliente, empresa: q.empresa, cedula: q.cedula, proyecto: q.proyecto, ciudad: q.ciudad,
    fecha: q.fecha || null, intro: q.intro, condiciones: q.condiciones,
    items: q.items.map(i => ({ detalle: i.detalle, cantidad: i.cantidad, valor: i.valor })),
    total_manual: q.total_manual, mostrar_total: q.mostrar_total,
    totales_extra: q.totales_extra.map(t => ({ etiqueta: t.etiqueta.trim(), valor: t.valor })),
    plantilla_pdf: q.plantilla_pdf, dias_validez: q.dias_validez, textos: q.textos,
  };
}

export function guardarBorrador() { LS.set('av_borrador', { q: estado.q, dirty: estado.dirty }); }
export function leerBorrador() { return LS.get('av_borrador', null); }
export function descartarBorrador() { LS.del('av_borrador'); }
