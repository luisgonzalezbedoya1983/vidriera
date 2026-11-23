// Cliente de la API. Los errores llegan como {error: {codigo, mensaje}} en español.
export class ErrorApi extends Error {
  constructor(estado, codigo, mensaje) { super(mensaje); this.estado = estado; this.codigo = codigo; }
}

export async function api(metodo, ruta, cuerpo) {
  const opciones = { method: metodo, headers: { Accept: 'application/json' }, credentials: 'same-origin' };
  if (cuerpo !== undefined) { opciones.headers['Content-Type'] = 'application/json'; opciones.body = JSON.stringify(cuerpo); }
  let r;
  try { r = await fetch(ruta, opciones); }
  catch (e) { throw new ErrorApi(0, 'sin_conexion', 'No hay conexión. Revise el internet e intente de nuevo.'); }
  if (r.status === 204) return null;
  let datos = null;
  try { datos = await r.json(); } catch (e) { /* respuesta sin JSON */ }
  if (!r.ok) {
    const err = (datos && datos.error) || {};
    if (r.status === 401 && ruta !== '/api/login') window.dispatchEvent(new CustomEvent('sesion-expirada'));
    if (r.status === 403 && err.codigo === 'cambio_password_requerido') window.dispatchEvent(new CustomEvent('cambio-requerido'));
    throw new ErrorApi(r.status, err.codigo || 'error', err.mensaje || 'No se pudo completar la acción.');
  }
  return datos;
}

/** Sube un archivo tal cual (cuerpo binario con su Content-Type). */
export async function subirArchivo(ruta, archivo) {
  let r;
  try { r = await fetch(ruta, { method: 'PUT', headers: { 'Content-Type': archivo.type, Accept: 'application/json' }, body: archivo, credentials: 'same-origin' }); }
  catch (e) { throw new ErrorApi(0, 'sin_conexion', 'No hay conexión. Revise el internet e intente de nuevo.'); }
  let datos = null;
  try { datos = await r.json(); } catch (e) { /* sin JSON */ }
  if (!r.ok) {
    const err = (datos && datos.error) || {};
    throw new ErrorApi(r.status, err.codigo || 'error', err.mensaje || 'No se pudo subir el archivo.');
  }
  return datos;
}

/** Envía un formulario multipart (archivo). El navegador pone el Content-Type con su separador. */
export async function subirFormulario(ruta, formulario) {
  let r;
  try { r = await fetch(ruta, { method: 'POST', body: formulario, headers: { Accept: 'application/json' }, credentials: 'same-origin' }); }
  catch (e) { throw new ErrorApi(0, 'sin_conexion', 'No hay conexión. Revise el internet e intente de nuevo.'); }
  let datos = null;
  try { datos = await r.json(); } catch (e) { /* sin JSON */ }
  if (!r.ok) {
    const err = (datos && datos.error) || {};
    if (r.status === 401) window.dispatchEvent(new CustomEvent('sesion-expirada'));
    throw new ErrorApi(r.status, err.codigo || 'error', err.mensaje || 'No se pudo enviar el archivo.');
  }
  return datos;
}
