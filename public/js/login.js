// Pantalla de inicio de sesión.
import { api } from './api.js';
import { $ } from './ui.js';

export function mostrarLogin(onEntrar) {
  $('#app').hidden = true;
  $('#vLogin').hidden = false;
  $('#loginError').textContent = '';
  $('#fLogin').onsubmit = async e => {
    e.preventDefault();
    const b = $('#entrar'); b.disabled = true; $('#loginError').textContent = '';
    try {
      await api('POST', '/api/login', { password: $('#password').value });
      $('#password').value = '';
      $('#vLogin').hidden = true;
      await onEntrar();
    } catch (err) {
      $('#loginError').textContent = err.message;
      $('#password').select();
    } finally { b.disabled = false; }
  };
  setTimeout(() => $('#password').focus(), 50);
}
