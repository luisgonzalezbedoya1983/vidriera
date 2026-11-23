// Genera un PDF sin navegador a partir de un "documento" JSON (el snapshot de una versión).
// Sirve para verificar las plantillas. Se ejecuta desde la raíz del proyecto con:
//   JavaScriptCore (macOS): $(JSC) -m scripts/pdf/generar.mjs -- documento.json salida.pdf [logo] [firma]
//   Node 20+:               node scripts/pdf/generar.mjs documento.json salida.pdf [logo] [firma]
// El documento puede ser el snapshot completo ({"documento": ...}) o el documento directamente.
// Logo y firma: archivos PNG/JPEG (por defecto, los de app/modules/empresas/semillas/). Solo se dibujan
// si el documento los referencia (documento.logo / documento.firma); "-" = sin archivo.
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

const [entrada, salida, rutaLogo = 'app/modules/empresas/semillas/logo.png', rutaFirma = 'app/modules/empresas/semillas/firma.png'] = args;
if (!entrada || !salida) throw new Error('Uso: generar.mjs documento.json salida.pdf');
cargarPdfLib();
const json = JSON.parse(leerTexto(entrada));
const documento = json.documento || (json.snapshot && json.snapshot.documento) || json;
const leerOpcional = (ruta, usar) => (usar && ruta && ruta !== '-' ? leerBinario(ruta) : null);
const assets = { logo: leerOpcional(rutaLogo, documento.logo), firma: leerOpcional(rutaFirma, documento.firma) };
const bytes = await makePdf(documento, assets);
escribir(salida, bytes);
const paginas = (await globalThis.PDFLib.PDFDocument.load(bytes)).getPageCount();
(esNode ? console.log : globalThis.print)(`${salida}: ${bytes.length} bytes, ${paginas} página(s), plantilla ${documento.plantilla}`);
