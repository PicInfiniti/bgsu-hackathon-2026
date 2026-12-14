// Sign-in page: "I'm a Coach | I'm a Player". The toggle only says which version you expect;
// the server decides the role from the account and refuses a mismatch.
import { DEMO, DEMO_CREDIT, EVENT_LOGO, demoSignIn } from './demo-mode.js';

const esc = (s = '') => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const PHOTO = '/assets/login-stadium-photo.jpg';

/** What the form sends: a first-time player with an invite code joins; everyone else signs in. */
export function signInRequest({ role, email, password, code }) {
  const clean = { email: (email || '').trim(), password: password || '' };
  if (role === 'player' && (code || '').trim()) return { path: '/api/auth/join', body: { ...clean, code: code.trim().toUpperCase() } };
  return { path: '/api/auth/login', body: { ...clean, role: role === 'player' ? 'player' : 'coach' } };
}

const eye = (open) => open
  ? '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>'
  : '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M3 3l18 18M10.6 5.1A10 10 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.2 4M6.6 6.6C3.9 8.3 2 12 2 12s3.6 7 10 7a9.6 9.6 0 0 0 4.4-1"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg>';

export function renderLogin(root, { signup = false } = {}) {
  let role = new URLSearchParams(location.search).get('as') === 'player' ? 'player' : 'coach';
  document.title = `${signup ? 'Create a team' : 'Sign in'} | Falcon Follow-up`;
  root.innerHTML = `<div class="login">
    <main class="login-panel">
      <a class="login-brand" href="/login"><span class="login-logo" aria-hidden="true">F.</span><span class="login-rule" aria-hidden="true"></span><span class="login-name">Falcon <small>Follow-up</small></span></a>
      <div class="login-body">
        ${signup ? `<h1>Create a team</h1><p class="login-sub">From the film room to the next practice.</p>
          <div class="login-info"><p><strong>Team sign-up opens when the app is hosted online.</strong> On this computer there is one team. Sign in with the demo coach account (see README → Demo accounts), then invite players from <em>Team &amp; invites</em>.</p></div>
          <a class="login-submit as-link" href="/login">Back to sign in</a>`
        : DEMO ? `<h1>Try the demo</h1><p class="login-sub">A made-up football team. Look around as the coach or as a player: no account, no password.</p>
          <div class="demo-choices"><button type="button" class="login-submit" data-demo="coach">View as coach</button><button type="button" class="login-submit secondary" data-demo="player">View as player</button></div>
          <p class="login-error" role="alert" hidden></p>
          <div class="login-info"><p>Everything here is made up and resets every night. AI features, uploads, deleting, invites and calls are turned off in this demo.</p></div>
          <div class="demo-credit"><img src="${EVENT_LOGO}" alt="" data-hide-if-missing><p>${esc(DEMO_CREDIT)}</p></div>`
        : `<h1>Welcome back</h1><p class="login-sub">From the film room to the next practice.</p>
        <div class="role-toggle" role="radiogroup" aria-label="Sign in as">
          <button type="button" role="radio" data-role="coach">I'm a Coach</button><button type="button" role="radio" data-role="player">I'm a Player</button>
        </div>
        <form class="login-form" novalidate>
          <label for="login-email">University email</label>
          <input id="login-email" name="email" type="email" autocomplete="username" placeholder="name@bgsu.edu" required maxlength="254">
          <label for="login-password">Password</label>
          <div class="login-password"><input id="login-password" name="password" type="password" autocomplete="current-password" placeholder="Your password" required maxlength="200">
            <button type="button" class="login-eye" aria-label="Show password" aria-pressed="false">${eye(true)}</button></div>
          <div class="login-code" hidden><label for="login-code">Team invite code <span>(players, first time only)</span></label>
            <input id="login-code" name="code" autocomplete="off" placeholder="FALCON-7Q2K" maxlength="20" spellcheck="false"></div>
          <p class="login-error" role="alert" hidden></p>
          <button class="login-submit" type="submit">Sign in</button>
        </form>`}
      </div>
      <footer class="login-foot">${DEMO ? '<span>Online demo · team picInfiniti · not an official BGSU product</span>' : '<span>New coach? <a href="/signup">Create a team</a></span>'}<span>🔒 Private mode is on by default: no AI calls.</span></footer>
    </main>
    <aside class="login-photo" aria-hidden="true"><img src="${PHOTO}" alt="" data-hide-if-missing></aside>
  </div>`;
  // A missing optional image (event logo, photo) is removed; no inline handlers, so the page security policy can forbid them.
  root.querySelectorAll('img[data-hide-if-missing]').forEach(img => { img.addEventListener('error', () => img.remove(), { once: true }); if (img.complete && !img.naturalWidth) img.remove(); });
  if (signup) return;
  const $ = (s) => root.querySelector(s);
  if (DEMO) {
    root.querySelector('.demo-choices').addEventListener('click', async e => {
      const b = e.target.closest('[data-demo]'); if (!b) return;
      const error = $('.login-error'); b.disabled = true; error.hidden = true;
      try { await demoSignIn(b.dataset.demo); location.assign('/workspace'); }
      catch (err) { error.textContent = err.message; error.hidden = false; b.disabled = false; }
    });
    return;
  }
  const setRole = (next) => {
    role = next;
    root.querySelectorAll('[data-role]').forEach(b => b.setAttribute('aria-checked', String(b.dataset.role === role)));
    $('.login-code').hidden = role !== 'player';
    $('.login-error').hidden = true;
  };
  setRole(role);
  root.querySelector('.role-toggle').addEventListener('click', e => { const b = e.target.closest('[data-role]'); if (b) setRole(b.dataset.role); });
  root.querySelector('.role-toggle').addEventListener('keydown', e => {
    if (!['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
    e.preventDefault(); setRole(role === 'coach' ? 'player' : 'coach'); root.querySelector(`[data-role="${role}"]`).focus();
  });
  $('.login-eye').addEventListener('click', e => {
    const input = $('#login-password'), show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    e.currentTarget.innerHTML = eye(!show);
    e.currentTarget.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
    e.currentTarget.setAttribute('aria-pressed', String(show));
  });
  $('.login-form').addEventListener('submit', async e => {
    e.preventDefault();
    const error = $('.login-error'), button = $('.login-submit');
    const { path, body } = signInRequest({ role, email: $('#login-email').value, password: $('#login-password').value, code: $('#login-code').value });
    if (!body.email || !body.password) { error.textContent = 'Enter your university email and password.'; error.hidden = false; return; }
    button.disabled = true; button.textContent = 'Signing in…'; error.hidden = true;
    try {
      const res = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), credentials: 'same-origin' });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Sign-in failed. Try again.');
      $('#login-password').value = '';
      location.assign('/workspace');
    } catch (err) {
      error.textContent = err.message === 'Failed to fetch' ? 'The app server is not running. Start the backend on port 8001.' : err.message;
      error.hidden = false; button.disabled = false; button.textContent = 'Sign in';
    }
  });
}

