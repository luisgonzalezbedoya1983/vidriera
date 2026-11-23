// Inicio de sesión y cambio de contraseña obligatorio.
import { api } from './api.js';
import { $ } from './ui.js';

function soloVista(id) {
  for (const v of ['#app', '#vLogin', '#vCambio']) $(v).hidden = v !== id;
}

export function mostrarLogin(onEntrar) {
  soloVista('#vLogin');
  $('#loginError').textContent = '';
  $('#fLogin').onsubmit = async e => {
    e.preventDefault();
    const b = $('#entrar'); b.disabled = true; $('#loginError').textContent = '';
    try {
      const sesion = await api('POST', '/api/login', { usuario: $('#usuario').value.trim(), password: $('#password').value });
      $('#password').value = '';
      await onEntrar(sesion);
    } catch (err) {
      $('#loginError').textContent = err.message;
      $('#password').select();
    } finally { b.disabled = false; }
  };
  setTimeout(() => ($('#usuario').value ? $('#password') : $('#usuario')).focus(), 50);
}

/** Pantalla obligatoria cuando el usuario tiene una contraseña temporal. */
export function mostrarCambioObligatorio(sesion, { onListo, onSalir }) {
  soloVista('#vCambio');
  $('#cambioNota').textContent = `Hola, ${sesion.usuario.nombre}. Está usando una contraseña temporal: elija una nueva para continuar.`;
  $('#cambioError').textContent = '';
  $('#cambioSalir').onclick = onSalir;
  $('#fCambio').onsubmit = async e => {
    e.preventDefault();
    const nueva = $('#cambioNueva').value;
    if (nueva !== $('#cambioRepite').value) { $('#cambioError').textContent = 'Las dos contraseñas nuevas no coinciden.'; return; }
    try {
      const s = await api('POST', '/api/cuenta/password', { actual: $('#cambioActual').value, nueva });
      for (const id of ['#cambioActual', '#cambioNueva', '#cambioRepite']) $(id).value = '';
      await onListo(s);
    } catch (err) { $('#cambioError').textContent = err.message; }
  };
  setTimeout(() => $('#cambioActual').focus(), 50);
}
