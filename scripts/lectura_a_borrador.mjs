// Muestra el borrador de cotización que saldría de una lectura guardada en JSON (para verificar el mapeo).
// Uso (macOS): make borrador json=lectura.json   ·   Node: node scripts/lectura_a_borrador.mjs lectura.json
import { lecturaABorrador } from '../public/js/borrador.js';
import { hoy } from '../public/js/formato.js';

const esNode = typeof process !== 'undefined' && process.versions && process.versions.node;
const [ruta] = esNode ? process.argv.slice(2) : [...globalThis.arguments];
const texto = esNode ? (await import('node:fs')).readFileSync(ruta, 'utf8') : globalThis.readFile(ruta);
const CONFIG = { ciudad: 'Pereira', intro: 'A Continuación, el detallado del servicio solicitado:', condiciones: '(condiciones de Ajustes)' };
(esNode ? console.log : globalThis.print)(JSON.stringify(lecturaABorrador(JSON.parse(texto), CONFIG, hoy()), null, 2));
