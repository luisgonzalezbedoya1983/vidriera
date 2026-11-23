// Ajustes: datos del negocio, valores por defecto, textos del PDF, plantillas de condiciones,
// tema, respaldo y cierre de sesión.
import { api, ErrorApi } from './api.js';
import { estado, LS } from './estado.js';
import { pintar as pintarEditor } from './editor.js';
import { PLANTILLAS } from './pdf/index.js';
import { $, $$, h, toast } from './ui.js';

let plantillas = [];

export function aplicarTema(valor) {
  if (valor) document.documentElement.dataset.theme = valor; else delete document.documentElement.dataset.theme;
}

export function pintarAjustes() {
  const c = estado.cfg;
  $$('[data-n]').forEach(el => { el.value = c.negocio[el.dataset.n] ?? ''; });
  const sel = $('[data-c="plantilla_pdf"]');
  sel.replaceChildren(...Object.entries(PLANTILLAS).map(([k, p]) => h('option', { value: k }, p.nombre)));
  $$('[data-c]').forEach(el => { if (el.type === 'checkbox') el.checked = !!c[el.dataset.c]; else el.value = c[el.dataset.c] ?? ''; });
  $('#cfgTextos').replaceChildren(...estado.esquema.map(campo => h('label', {},
    campo.etiqueta, campo.grupo === 'profesional' ? h('small', {}, ' (plantilla profesional)') : null,
    h('input', { dataset: { ct: campo.clave }, maxlength: campo.maximo, placeholder: campo.por_defecto, value: c.textos[campo.clave] ?? '' }))));
  plantillas = structuredClone(c.plantillas_condiciones);
  pintarPlantillas();
  $('#tema').value = LS.get('av_tema', '');
}

function pintarPlantillas() {
  $('#cfgPlantillas').replaceChildren(...plantillas.map((p, i) => h('div', { class: 'plantilla', dataset: { i } },
    h('div', { class: 'row' },
      h('label', {}, 'Nombre', h('input', { dataset: { pc: 'nombre' }, maxlength: 60, value: p.nombre })),
      h('label', {}, 'Días hábiles de validez', h('input', { dataset: { pc: 'dias_validez' }, type: 'number', min: 1, max: 365, value: p.dias_validez ?? '' }))),
    h('label', {}, 'Condiciones (una por línea)', h('textarea', { dataset: { pc: 'texto' }, rows: 4, maxlength: 3000, value: p.texto })),
    h('button', { class: 'btn sm danger', type: 'button', dataset: { a: 'quitar' } }, 'Quitar plantilla'))));
}

function leerFormulario() {
  const c = structuredClone(estado.cfg);
  $$('[data-n]').forEach(el => { c.negocio[el.dataset.n] = el.value.trim(); });
  $$('[data-c]').forEach(el => {
    const k = el.dataset.c;
    c[k] = el.type === 'checkbox' ? el.checked : k === 'dias_validez' ? (parseInt(el.value, 10) || 15) : el.value;
  });
  $$('[data-ct]').forEach(el => {
    const defecto = estado.esquema.find(x => x.clave === el.dataset.ct)?.por_defecto ?? '';
    c.textos[el.dataset.ct] = el.value === '' ? defecto : el.value;
  });
  c.plantillas_condiciones = plantillas
    .filter(p => p.nombre.trim() || p.texto.trim())
    .map(p => ({ nombre: p.nombre.trim() || 'Sin nombre', texto: p.texto, dias_validez: p.dias_validez || null }));
  return c;
}

export function iniciarAjustes({ onCerrarSesion }) {
  $('#cfgPlantillas').addEventListener('input', e => {
    const el = e.target;
    if (!el.dataset.pc) return;
    const p = plantillas[+el.closest('.plantilla').dataset.i];
    p[el.dataset.pc] = el.dataset.pc === 'dias_validez' ? (parseInt(el.value, 10) || null) : el.value;
  });
  $('#cfgPlantillas').addEventListener('click', e => {
    if (!e.target.matches('[data-a="quitar"]')) return;
    plantillas.splice(+e.target.closest('.plantilla').dataset.i, 1); pintarPlantillas();
  });
  $('#addPlantilla').addEventListener('click', () => {
    plantillas.push({ nombre: '', texto: '', dias_validez: null }); pintarPlantillas();
    $$('#cfgPlantillas [data-pc="nombre"]').at(-1).focus();
  });
  $('#cfgSave').addEventListener('click', async e => {
    const b = e.currentTarget; b.disabled = true;
    try {
      estado.cfg = await api('PUT', '/api/config', leerFormulario());
      pintarAjustes(); pintarEditor();
      toast('Ajustes guardados');
    } catch (err) { toast(err instanceof ErrorApi ? err.message : 'No se pudieron guardar los ajustes', 5000); }
    finally { b.disabled = false; }
  });
  $('#tema').addEventListener('change', e => { LS.set('av_tema', e.target.value); aplicarTema(e.target.value); });
  $('#logout').addEventListener('click', async () => {
    try { await api('POST', '/api/logout'); } catch (e) { /* la sesión ya no era válida */ }
    onCerrarSesion();
  });
}
