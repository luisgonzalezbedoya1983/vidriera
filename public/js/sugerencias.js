// Sugerencias del catálogo al escribir el Detalle de un ítem (combobox accesible con teclado y táctil).
import { api } from './api.js';
import { money } from './formato.js';
import { sinMedidas } from './medidas.js';
import { debounce, h } from './ui.js';

let lista = null;        // <ul role="listbox"> visible
let campo = null;        // textarea activo
let opciones = [];       // productos mostrados
let activa = -1;
let pedido = 0;          // descarta respuestas viejas
let alElegir = null;

function cerrar() {
  if (lista) lista.remove();
  if (campo) { campo.setAttribute('aria-expanded', 'false'); campo.removeAttribute('aria-activedescendant'); }
  lista = null; opciones = []; activa = -1;
}

function marcar(i) {
  if (!lista) return;
  activa = i;
  [...lista.children].forEach((li, j) => li.setAttribute('aria-selected', String(j === i)));
  if (i >= 0) { campo.setAttribute('aria-activedescendant', lista.children[i].id); lista.children[i].scrollIntoView({ block: 'nearest' }); }
  else campo.removeAttribute('aria-activedescendant');
}

function elegir(i) {
  const p = opciones[i];
  const destino = campo;
  cerrar();
  if (p && destino && alElegir) alElegir(destino, p);
}

function mostrar(textarea, productos) {
  cerrar();
  if (!productos.length || document.activeElement !== textarea) return;
  campo = textarea; opciones = productos;
  const id = 'sug-' + (textarea.id || Math.random().toString(36).slice(2));
  lista = h('ul', { class: 'sug', role: 'listbox', id, 'aria-label': 'Sugerencias del catálogo' },
    productos.map((p, i) => h('li', {
      role: 'option', id: `${id}-${i}`, 'aria-selected': 'false',
      onpointerdown: e => e.preventDefault(), // no quitar el foco del textarea
      onclick: () => elegir(i),
    },
    h('span', { class: 'sug-t' }, p.favorito ? '★ ' + p.texto : p.texto),
    h('span', { class: 'sug-m' }, [
      p.veces_usado ? `Usado ${p.veces_usado} ${p.veces_usado === 1 ? 'vez' : 'veces'}` : 'Del catálogo',
      p.precio_base !== null ? ` · precio base unitario: ${money(p.precio_base)}` : p.ultimo_valor !== null ? ` · último valor unitario: ${money(p.ultimo_valor)}` : '',
    ].join('')))));
  textarea.setAttribute('aria-controls', id);
  textarea.setAttribute('aria-expanded', 'true');
  textarea.closest('label').after(lista);
}

const buscar = debounce(async textarea => {
  const q = sinMedidas(textarea.value); // las medidas escritas en el detalle no cuentan para buscar
  const n = ++pedido;
  if (q.length < 2) { cerrar(); return; }
  try {
    const r = await api('GET', `/api/catalogo?limit=6&q=${encodeURIComponent(q.slice(0, 200))}`);
    if (n !== pedido) return;
    // No sugerir lo que ya está escrito tal cual
    mostrar(textarea, r.items.filter(p => p.texto.trim() !== q));
  } catch (e) { cerrar(); }
}, 220);

/** Conecta las sugerencias a los textarea con data-f="detalle" dentro de `contenedor`. */
export function conectarSugerencias(contenedor, onElegir) {
  alElegir = onElegir;
  contenedor.addEventListener('input', e => {
    const t = e.target;
    if (t.matches('textarea[data-f="detalle"]')) {
      t.setAttribute('role', 'combobox'); t.setAttribute('aria-autocomplete', 'list');
      buscar(t);
    }
  });
  contenedor.addEventListener('keydown', e => {
    if (!lista || e.target !== campo) return;
    if (e.key === 'ArrowDown') { e.preventDefault(); marcar((activa + 1) % opciones.length); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); marcar(activa <= 0 ? opciones.length - 1 : activa - 1); }
    else if (e.key === 'Enter' && activa >= 0) { e.preventDefault(); elegir(activa); }
    else if (e.key === 'Escape') { e.preventDefault(); cerrar(); }
  });
  contenedor.addEventListener('focusout', e => { if (e.target === campo) setTimeout(cerrar, 150); });
}
