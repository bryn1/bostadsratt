// api.js — fetch wrapper for the /api contract (docs/ARCHITECTURE.md).
// Throws Error with the server's `detail` message; callers show error banners.

const BASE = '/api';

export async function api(path, opts = {}) {
  const options = { method: opts.method || 'GET', headers: { ...(opts.headers || {}) } };
  if (opts.body !== undefined) {
    if (opts.body instanceof FormData) {
      options.body = opts.body; // multipart — browser sets Content-Type
    } else {
      options.headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(opts.body);
    }
  }
  let res;
  try {
    res = await fetch(BASE + path, options);
  } catch {
    throw new Error('Kunde inte nå servern. Kontrollera att appen körs.');
  }
  if (res.status === 204) return null;
  let data = null;
  try { data = await res.json(); } catch { /* tomt eller icke-JSON svar */ }
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    if (data && data.detail) {
      detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
    }
    throw new Error(detail);
  }
  return data;
}

export const list = (path) => api(path).then((d) => (d && Array.isArray(d.items) ? d.items : []));
