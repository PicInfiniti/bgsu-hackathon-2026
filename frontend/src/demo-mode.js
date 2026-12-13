// The public online demo is built with VITE_DEMO_MODE=1 (see Dockerfile). The server enforces every demo rule;
// this only changes what the page shows: demo buttons, the banner, no calls, no support emails, no university logo.
export const DEMO = import.meta.env?.VITE_DEMO_MODE === '1';
export const DEMO_BANNER = 'Demo with made-up data · nothing here is real · it resets every night';
export const DEMO_CREDIT = 'Made by team picInfiniti (Salma Hasannejad and Mohammad Javad Moghaddas Mehr) for the 2026 BGSU ACM/ACM-W Hackathon. Student project, not an official BGSU product. Demo uses made-up data.';
// Optional: put a logo you have permission to use (e.g. the hackathon or ACM chapter logo) at
// frontend/public/assets/event-logo.png. It shows on the demo sign-in page only when the file exists.
export const EVENT_LOGO = '/assets/event-logo.png';
export const CALLS_OFF = 'Calls are off in the online demo: calls across the internet need a TURN relay server, which this free demo does not have.';

/** Signs in to a demo account ("coach" or "player") without a password. Online demo only. */
export async function demoSignIn(role, fetcher = fetch) {
  const res = await fetcher('/api/auth/demo', { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin', body: JSON.stringify({ role }) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'The demo is not available right now. Try again in a minute.');
  return data.user;
}

export function showDemoBanner(doc = document) {
  if (!DEMO || doc.querySelector('.demo-banner')) return;
  const bar = doc.createElement('div');
  bar.className = 'demo-banner'; bar.setAttribute('role', 'note');
  const main = doc.createElement('strong'); main.textContent = DEMO_BANNER;
  const credit = doc.createElement('small'); credit.textContent = DEMO_CREDIT;
  bar.append(main, credit);
  doc.body.prepend(bar);
  doc.body.classList.add('has-demo-banner');
}
