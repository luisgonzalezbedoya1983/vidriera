// Estado de la cotización abierta y borrador local (localStorage).
import { hoy } from './formato.js';
import { convertirBorrador, itemVacio } from './items.js';

const LS = {
  get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* sin espacio o modo privado */ } },
  del(k) { try { localStorage.removeItem(k); } catch (e) { /* nada */ } },
};
export { LS };

export const estado = {
  sesion: null,       // GET /api/sesion: usuario, empresa, debe_cambiar_password
  cfg: null,          // configuración del negocio (GET /api/config)
  esquema: [],        // textos editables del PDF (GET /api/config/esquema)
  q: null,            // cotización abierta
  dirty: false,       // hay cambios sin guardar
  ediciones: 0,       // contador para saber si se editó mientras se guardaba
};

export function blank() {
  const c = estado.cfg;
  return {
    id: null, numero: null, cliente: '', empresa: '', cedula: '', proyecto: '',
    ciudad: c.ciudad, fecha: hoy(), intro: c.intro, condiciones: c.condiciones,
    items: [itemVacio()], total_manual: null, mostrar_total: true, totales_extra: [],
    plantilla_pdf: null, dias_validez: null, textos: {}, version: null, envios: 0, lectura_id: null,
  };
}

/** Normaliza una cotización que viene del servidor al formato del editor. */
export function desdeServidor(c) {
  return {
    id: c.id, numero: c.numero, cliente: c.cliente, empresa: c.empresa, cedula: c.cedula, proyecto: c.proyecto,
    ciudad: c.ciudad, fecha: c.fecha || '', intro: c.intro, condiciones: c.condiciones,
    items: c.items.length ? c.items.map(i => ({ detalle: i.detalle, cantidad: i.cantidad, valor_unitario: i.valor_unitario })) : [itemVacio()],
    total_manual: c.total_manual, mostrar_total: c.mostrar_total,
    totales_extra: c.totales_extra.map(t => ({ etiqueta: t.etiqueta, valor: t.valor, antes_del_total: t.antes_del_total })),
    plantilla_pdf: c.plantilla_pdf, dias_validez: c.dias_validez, textos: { ...c.textos },
    version: c.version, envios: c.envios, lectura_id: c.lectura_id ?? null,
  };
}

/** Cuerpo para POST/PUT (sin campos calculados). */
export function paraEnviar(q) {
  return {
    cliente: q.cliente, empresa: q.empresa, cedula: q.cedula, proyecto: q.proyecto, ciudad: q.ciudad,
    fecha: q.fecha || null, intro: q.intro, condiciones: q.condiciones,
    items: q.items.map(i => ({ detalle: i.detalle, cantidad: i.cantidad, valor_unitario: i.valor_unitario })),
    total_manual: q.total_manual, mostrar_total: q.mostrar_total,
    totales_extra: q.totales_extra.map(t => ({ etiqueta: t.etiqueta.trim(), valor: t.valor, antes_del_total: !!t.antes_del_total })),
    plantilla_pdf: q.plantilla_pdf, dias_validez: q.dias_validez, textos: q.textos, lectura_id: q.lectura_id ?? null,
  };
}

// El borrador es por usuario y empresa: en un celular compartido no se mezclan.
const LEGADO = 'av_borrador'; // clave de la versión 0.1 (una sola contraseña)
function claveBorrador() {
  const s = estado.sesion;
  return s && s.usuario ? `av_borrador:${s.usuario.id}:${s.empresa.id}` : null;
}
export function guardarBorrador() { const k = claveBorrador(); if (k) LS.set(k, { q: estado.q, dirty: estado.dirty }); }
/** Los borradores de antes de la 0.5.0 (cantidad en texto y valor de la línea) se convierten sin perder nada. */
const vigente = b => (b && b.q ? { ...b, q: convertirBorrador(b.q) } : b);
export function leerBorrador() {
  const k = claveBorrador();
  if (!k) return null;
  const propio = LS.get(k, null);
  if (propio) return vigente(propio);
  // Borrador de la versión anterior: lo adopta el primer usuario de Aluvidrios que entre en este equipo.
  const viejo = LS.get(LEGADO, null);
  if (viejo && estado.sesion.empresa.slug === 'aluvidrios') { LS.del(LEGADO); LS.set(k, viejo); return vigente(viejo); }
  return null;
}
export function descartarBorrador() { const k = claveBorrador(); if (k) LS.del(k); }
export const esAdmin = () => !!estado.sesion && ['admin', 'superadmin'].includes(estado.sesion.usuario.rol);
export const esSuperadmin = () => !!estado.sesion && estado.sesion.usuario.rol === 'superadmin';
