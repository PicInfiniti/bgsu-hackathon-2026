// Sign-in is handled by the server (backend/auth.py). This only reads the Demo/Live mode from the URL.
export const workspaceMode = (search) => new URLSearchParams(search).get('mode') === 'demo' ? 'demo' : 'live';
