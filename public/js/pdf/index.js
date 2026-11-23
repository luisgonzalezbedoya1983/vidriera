// Registro de plantillas de PDF. Para agregar una: crear el archivo y registrarla aquí
// (y agregar su nombre a PlantillaPdf en app/modules/configuracion/schemas.py).
import { clasica } from './clasica.js';
import { profesional } from './profesional.js';

export const PLANTILLAS = {
  clasica: { nombre: 'Clásica', generar: clasica },
  profesional: { nombre: 'Profesional', generar: profesional },
};

/** Genera el PDF (Uint8Array) de un documento resuelto por el servidor (snapshot de una versión). */
export async function makePdf(documento, assets) {
  const p = PLANTILLAS[documento.plantilla] || PLANTILLAS.clasica;
  return p.generar(documento, assets);
}
