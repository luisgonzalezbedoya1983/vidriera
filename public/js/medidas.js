// Medidas dentro del detalle. Misma regla que app/modules/catalogo/limpieza.py (mismos casos de prueba en
// tests/datos/medidas.json): el catálogo nunca guarda medidas y elegir una sugerencia no borra las ya escritas.
const NUM = '(?:[0-9]+(?:[.,][0-9]+)?|[.,][0-9]+)';
const UNIDAD = '(?:cms?|mts?|mtrs?|metros?|mm|m)(?![0-9a-záéíóúñ²])';
const LADO = '(?:de\\s+)?(?:alto|ancho|largo|fondo|altura)(?![a-záéíóúñ])';
const MEDIDA = `${NUM}(?:\\s*${UNIDAD})?(?:\\s*${LADO}(?!\\s*:?\\s*[0-9.]))?`;
const crear = fuente => { try { return new RegExp(fuente, 'gi'); } catch (e) { return null; } }; // Safari < 16.4 no admite (?<!
const DIMENSIONES = crear(
  `(?:\\b(?:medidas?\\s*:?\\s*)?(?:de\\s+)?)?(?<![0-9.,/+½¼¾])(?<primera>${MEDIDA})`
  + `(?:(?:\\s*[x×*]\\s*(?:${LADO}\\s*)?${MEDIDA})+(?:\\s*${LADO}\\s*:?\\s*${MEDIDA})*)`
  + '(?![0-9/½¼¾])(?:\\s*[x×](?=en\\b|\\s|$))?(?:\\s*=\\s*[0-9]+)?');
const LADO_SUELTO = crear(
  `(?<![a-záéíóúñ])(?:${LADO}\\s*(?:de|:|=)?\\s*${NUM}(?:\\s*${UNIDAD})?|(?<![0-9.,/+])(?:de\\s+)?${NUM}\\s*(?:${UNIDAD}\\s*)?${LADO})`);
const AREA = crear(`(?<![0-9.,/+])(?:(?:total|son)\\s*:?\\s*(?:de\\s+)?)?${NUM}\\s*(?:m²|mts?²|m2|mts?2|metros?\\s+cuadrados?)(?![0-9a-z])`);
const LONGITUD = crear(`(?<![0-9.,/+])(?:de\\s+)?${NUM}\\s*(?:cms?|mts?|mtrs?|metros?|m)(?![0-9a-záéíóúñ²/])`);
const TOTAL = crear(`\\b(?:total|cant(?:idad)?\\s*:)\\s*:?\\s*${NUM}\\b[^\\n,.;]*`);
const CONTEO = crear('(?<![0-9.,/+])[0-9]+\\s*(?:unidades|unidad|unds?|uds?|piezas?|pzas?|pzs?|juegos?|jgos?)\\b\\.?');
const REFERENCIA = /\bref(?:erencia)?\.?\s*$/i;
const PERFIL = /(?:^|[^a-záéíóúñ])(?:tubular|tubo|perfil|[aá]ngulo|platina|canal)(?:\s+de)?\s*$/i;
const RELLENO = /^(?:[\s0-9.,;:()=*+×x/²-]|\b(?:total(?:es)?|medidas?|cant(?:idad)?|ancho|alto|largo|fondo|altura|cms?|mts?|mm?|unidad(?:es)?|unds?|c\/u|cada|una?|de|y|son)\b)*$/i;

const COMPLETO = !!(DIMENSIONES && LADO_SUELTO && AREA && LONGITUD && TOTAL && CONTEO);

/** Aplica `cambio(fragmento)` a cada medida de la línea; devuelve la línea cambiada. */
function cambiarMedidas(linea, cambio) {
  if (!COMPLETO) return linea; // el servidor igual limpia el texto antes de guardarlo en el catálogo
  let s = linea.replace(DIMENSIONES, (todo, ...args) => {
    const { primera } = args.at(-1), texto = args.at(-2), pos = args.at(-3);
    const inicio = todo.indexOf(primera);
    const antes = texto.slice(0, pos + inicio);
    if (PERFIL.test(antes)) return todo;
    if (REFERENCIA.test(antes)) { cambio(todo.slice(inicio + primera.length)); return todo.slice(0, inicio) + primera; }
    return cambio(todo);
  });
  for (const patron of [AREA, TOTAL, LADO_SUELTO, LONGITUD, CONTEO]) s = s.replace(patron, m => cambio(m));
  return s;
}

function limpiarLinea(linea) {
  let s = cambiarMedidas(linea, () => ' ');
  if (RELLENO.test(s)) return '';
  if (s === linea) return linea.trimEnd();
  s = s.replace(/\(\s*\)/g, ' ').replace(/(\s)[=x×*](?=\s|$)/g, '$1 ').replace(/\s+([,.;:])/g, '$1').replace(/([,;:])(?:\s*[,;:])+/g, '$1')
    .replace(/[ \t]+/g, ' ').trim().replace(/^[\s,;:.=x×-]+(?=\s)|[\s,;:=-]+$/g, '');
  return s.replace(/\s+(?:de|y|con|por)$/i, '').trim();
}

export const sinMedidas = texto => String(texto ?? '').trim().split('\n').map(limpiarLinea).filter(l => l.trim()).join('\n').trim();

/** Las medidas escritas en un detalle: líneas completas que solo son medidas y fragmentos dentro de otras líneas. */
export function medidasDe(texto) {
  const salida = [];
  for (const linea of String(texto ?? '').split('\n')) {
    if (!linea.trim()) continue;
    if (!limpiarLinea(linea) || (!COMPLETO && /^\s*[0-9.,]/.test(linea))) { salida.push(linea.trim()); continue; }
    cambiarMedidas(linea, m => { const f = m.trim().replace(/^(?:medidas?\s*:?\s*)?(?:de\s+)?/i, ''); if (f) salida.push(f); return ' '; });
  }
  return salida;
}

/** Al elegir una sugerencia: el texto del catálogo, conservando debajo las medidas que la persona ya escribió. */
export const conSugerencia = (actual, sugerido) => [sugerido, ...medidasDe(actual)].join('\n');
