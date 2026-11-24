// Registro de plantillas de PDF. Para agregar una: crear el archivo y registrarla aquí
// (y agregar su nombre a PlantillaPdf en app/modules/configuracion/schemas.py).
import { clasica } from './clasica.js';
import { clasicaV2 } from './clasica_v2.js';
import { profesional } from './profesional.js';
import { profesionalV2 } from './profesional_v2.js';

// `generarV2` dibuja las versiones enviadas antes de la 0.5.0 (documento.esquema < 3, tabla de 3 columnas).
export const PLANTILLAS = {
  clasica: { nombre: 'Clásica', generar: clasica, generarV2: clasicaV2 },
  profesional: { nombre: 'Profesional', generar: profesional, generarV2: profesionalV2 },
};

/** Genera el PDF (Uint8Array) de un documento resuelto por el servidor (snapshot de una versión). */
export async function makePdf(documento, assets) {
  const p = PLANTILLAS[documento.plantilla] || PLANTILLAS.clasica;
  return (documento.esquema || 1) < 3 && p.generarV2 ? p.generarV2(documento, assets) : p.generar(documento, assets);
}
