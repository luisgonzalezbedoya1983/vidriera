// Utilidades de interfaz: selección, creación segura de nodos (sin innerHTML), avisos y confirmaciones.
export const $ = s => document.querySelector(s);
export const $$ = s => [...document.querySelectorAll(s)];

/** Crea un elemento. Los textos se insertan como nodos de texto (nunca como HTML). */
export function h(tag, attrs = {}, ...hijos) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'dataset') Object.assign(el.dataset, v);
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else if (k === 'value') el.value = v;
    else if (k === 'checked') el.checked = !!v;
    else el.setAttribute(k, v === true ? '' : String(v));
  }
  for (const c of hijos.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : String(c));
  }
  return el;
}

let temporizador = null;
/** Aviso breve. Con `accion` muestra un botón (p. ej. "Deshacer"). */
export function toast(mensaje, ms = 2600, accion = null) {
  const t = $('#toast');
  t.replaceChildren(h('span', {}, mensaje));
  t.classList.toggle('con-accion', !!accion);
  if (accion) {
    t.append(h('button', { type: 'button', onclick: () => { cerrar(); accion.fn(); } }, accion.texto));
  }
  t.classList.add('on');
  clearTimeout(temporizador);
  const cerrar = () => { t.classList.remove('on', 'con-accion'); };
  temporizador = setTimeout(cerrar, accion ? Math.max(ms, 5000) : ms);
}

/** Confirmación de doble toque en el mismo botón (como el prototipo). */
export function arm(b, fn, txt = 'Toca otra vez') {
  if (b.dataset.armed) { delete b.dataset.armed; b.classList.remove('armed'); b.textContent = b.dataset.orig || b.textContent; fn(); return; }
  b.dataset.orig = b.textContent; b.dataset.armed = '1'; b.classList.add('armed'); b.textContent = txt;
  setTimeout(() => { if (b.dataset.armed) { delete b.dataset.armed; b.classList.remove('armed'); b.textContent = b.dataset.orig; } }, 3500);
}

export const debounce = (fn, ms = 250) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

const VISTAS = { ed: ['#vEd', '#tEd'], li: ['#vLi', '#tLi'], ca: ['#vCa', '#tCa'], aj: ['#vAj', '#tAj'] };
const alCambiar = {};
export const alMostrarVista = (v, fn) => { alCambiar[v] = fn; };
export function vista(v) {
  for (const [k, [main, tab]] of Object.entries(VISTAS)) { $(main).hidden = k !== v; $(tab).classList.toggle('on', k === v); }
  $('#bar').hidden = !(v === 'ed' || v === 'li');
  document.body.classList.toggle('sin-barra', $('#bar').hidden);
  if (alCambiar[v]) alCambiar[v]();
}
