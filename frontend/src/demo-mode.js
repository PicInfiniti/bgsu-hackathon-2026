// The public online demo is built with VITE_DEMO_MODE=1 (see Dockerfile). The server enforces every demo rule;
// this only changes what the page shows: demo buttons, the banner, no calls, no support emails, no university logo.
export const DEMO = import.meta.env?.VITE_DEMO_MODE === '1';
export const DEMO_BANNER = 'Demo with made-up data · AI results are prepared examples, not live AI · your changes stay in this browser';
// Online demo: no live AI. "Find homework", recaps, Ask and briefs show prepared examples or results made by code.
export const DEMO_AI_LABEL = 'Online demo: AI results are prepared examples or made by code. No live AI is used.';
export const DEMO_CREDIT = 'Made by team picInfiniti (Salma Hasannejad and Mohammad Javad Moghaddas Mehr) for the 2026 BGSU ACM/ACM-W Hackathon. Student project, not an official BGSU product. Demo uses made-up data.';
// Optional: put a logo you have permission to use (e.g. the hackathon or ACM chapter logo) at
// frontend/public/assets/event-logo.png. It shows on the demo sign-in page only when the file exists.
export const EVENT_LOGO = '/assets/event-logo.png';

/** Signs in to a demo account ("coach" or "player") without a password. Online demo only. */
export async function demoSignIn(role, fetcher = fetch) {
  const res = await fetcher('/api/auth/demo', { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin', body: JSON.stringify({ role }) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'The demo is not available right now. Try again in a minute.');
  return data.user;
}

/** "Reset my demo": back to the fresh made-up team, still signed in. Online demo only. */
export async function resetMyDemo(fetcher = fetch) {
  const res = await fetcher('/api/auth/demo/reset', { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin', body: '{}' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'The demo could not be reset. Reload the page and try again.');
  return data.user;
}

export function showDemoBanner(doc = document) {
  if (!DEMO || doc.querySelector('.demo-banner')) return;
  const bar = doc.createElement('div');
  bar.className = 'demo-banner'; bar.setAttribute('role', 'note');
  const main = doc.createElement('strong'); main.textContent = DEMO_BANNER;
  const credit = doc.createElement('small'); credit.textContent = DEMO_CREDIT;
  bar.append(main, credit);
  if (!['/login', '/signup'].includes(doc.location?.pathname)) {
    // Each visitor works on a private copy of the made-up team; this puts it back to how it started.
    const reset = doc.createElement('button');
    reset.type = 'button'; reset.className = 'text-button demo-reset'; reset.textContent = 'Reset my demo';
    reset.addEventListener('click', async () => {
      reset.disabled = true; reset.textContent = 'Resetting…';
      try { await resetMyDemo(); doc.location.reload(); }
      catch (error) { reset.disabled = false; reset.textContent = 'Reset my demo'; credit.textContent = error.message; }
    });
    bar.append(reset);
  }
  doc.body.prepend(bar);
  doc.body.classList.add('has-demo-banner');
}
