// Genera un PDF sin navegador a partir de un "documento" JSON (el snapshot de una versión).
// Sirve para verificar las plantillas. Se ejecuta desde la raíz del proyecto con:
//   JavaScriptCore (macOS): $(JSC) -m scripts/pdf/generar.mjs -- documento.json salida.pdf
//   Node 20+:               node scripts/pdf/generar.mjs documento.json salida.pdf
// El documento puede ser el snapshot completo ({"documento": ...}) o el documento directamente.
import { makePdf } from '../../public/js/pdf/index.js';

const esNode = typeof process !== 'undefined' && process.versions && process.versions.node;
let leerTexto, leerBinario, escribir, args, cargarPdfLib;

if (esNode) {
  const fs = await import('node:fs');
  const { createRequire } = await import('node:module');
  args = process.argv.slice(2);
  leerTexto = p => fs.readFileSync(p, 'utf8');
  leerBinario = p => new Uint8Array(fs.readFileSync(p));
  escribir = (p, datos) => fs.writeFileSync(p, datos);
  cargarPdfLib = () => { globalThis.PDFLib = createRequire(import.meta.url)('../../public/vendor/pdf-lib.min.js'); };
} else {
  args = [...globalThis.arguments];
  leerTexto = p => globalThis.readFile(p);
  leerBinario = p => globalThis.readFile(p, 'binary');
  escribir = (p, datos) => globalThis.writeFile(p, datos);
  cargarPdfLib = () => { globalThis.self = globalThis; globalThis.load('public/vendor/pdf-lib.min.js'); };
}

const [entrada, salida] = args;
if (!entrada || !salida) throw new Error('Uso: generar.mjs documento.json salida.pdf');
cargarPdfLib();
const json = JSON.parse(leerTexto(entrada));
const documento = json.documento || (json.snapshot && json.snapshot.documento) || json;
const assets = { logo: leerBinario('public/img/logo.png'), firma: leerBinario('public/img/firma.png') };
const bytes = await makePdf(documento, assets);
escribir(salida, bytes);
const paginas = (await globalThis.PDFLib.PDFDocument.load(bytes)).getPageCount();
(esNode ? console.log : globalThis.print)(`${salida}: ${bytes.length} bytes, ${paginas} página(s), plantilla ${documento.plantilla}`);
