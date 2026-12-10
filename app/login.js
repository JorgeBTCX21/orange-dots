// Login page: shown only when a password protects the app.
(() => {
  const T = {
    es: { pw: 'Contraseña', go: 'Entrar', wrong: 'Contraseña incorrecta.', locked: 'Demasiados intentos. Espera {s} s.', damaged: 'El archivo de la contraseña está dañado y la app sigue cerrada. Borra auth.json y reinicia la app para quitar la contraseña.', net: 'No se puede conectar con el servidor.', hint: 'Solo lectura: nunca pide claves privadas.', busy: 'Comprobando…' },
    en: { pw: 'Password', go: 'Log in', wrong: 'Wrong password.', locked: 'Too many attempts. Wait {s} s.', damaged: 'The password file is damaged, so the app stays locked. Delete auth.json and restart the app to remove the password.', net: 'Cannot reach the server.', hint: 'Read-only: never asks for private keys.', busy: 'Checking…' },
  };
  let lang = 'en';
  try { lang = JSON.parse(localStorage.getItem('orange-dots-prefs'))?.lang || ''; } catch {}
  if (!T[lang]) lang = (navigator.language || '').toLowerCase().startsWith('es') ? 'es' : 'en';
  const t = T[lang];
  document.documentElement.lang = lang;
  const $ = (id) => document.getElementById(id);
  $('lblPassword').textContent = t.pw;
  $('btnLogin').textContent = t.go;
  $('loginHint').textContent = t.hint;
  const say = (msg, err) => { $('loginStatus').textContent = msg; $('loginStatus').className = err ? 'error' : ''; };

  $('loginForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    $('btnLogin').disabled = true;
    say(t.busy);
    try {
      const r = await fetch('/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Orange-Dots': '1' },
        body: JSON.stringify({ password: $('password').value }),
      });
      const body = await r.json().catch(() => ({}));
      if (r.ok) { location.replace('/'); return; }
      say(r.status === 429 ? t.locked.replace('{s}', body.wait || 60) : body.error === 'damaged' ? t.damaged : t.wrong, true);
      $('password').select();
    } catch {
      say(t.net, true);
    } finally {
      $('btnLogin').disabled = false;
    }
  });
})();
