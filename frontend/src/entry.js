import './styles.scss';

const route = window.location.pathname.replace(/\/$/, '') || '/';
const app = document.querySelector('#app');

async function whoAmI() {
  try {
    const res = await fetch('/api/auth/me', { credentials: 'same-origin' });
    if (res.status === 401) return null;
    if (!res.ok) throw Error();
    return (await res.json()).user;
  } catch {
    app.innerHTML = '<p style="padding:40px;font-family:sans-serif">The app server is not running. Start the backend on port 8001, then reload.</p>';
    throw Error('backend offline');
  }
}

if (route === '/workspace') {
  whoAmI().then(user => {
    if (!user) { location.replace('/login'); return; }
    window.__falconUser = user;
    if (user.role === 'player') {
      import('./player-app.js').then(m => m.startPlayerApp(app, user));
    } else {
      import('./roster-store.js').then(m => m.loadRoster()).then(() => import('./main.js'));
    }
  }).catch(() => {});
} else if (route.startsWith('/pack/')) {
  import('./film.scss');
  import('./pack-page.js').then(m => m.renderPack(app, route.slice(6)));
} else {
  import('./login.scss');
  import('./login-page.js').then(async m => {
    // Already signed in? Go straight to the right version.
    const user = await whoAmI().catch(() => null);
    if (user && route !== '/signup') { location.replace('/workspace'); return; }
    m.renderLogin(app, { signup: route === '/signup' });
  });
}
