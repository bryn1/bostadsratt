// api.js — fetch wrapper for the /api contract (docs/ARCHITECTURE.md).
// Throws Error with a HUMAN Swedish message: FastAPI 422 `detail` arrays are mapped
// field-by-field, business details (409/404 strings) pass through, and raw JSON is
// never shown to the user (DA F7).

// API_BASE — adressbas för alla fetch-anrop, härledd ur dokumentets URL-katalog
// (location.pathname är utan hash och query, så hash-routes ändrar aldrig basen).
// SPA:t kan därmed serveras under valfri path-prefix: katalogen '/' på rotdomänen
// ger api-bas med prefixet api…, katalogen '/syrsan/' ger prefixet /syrsan/api…
// Absoluta sökvägar i koden är förbjudna — alla anrop går via denna bas.
function deriveDir() {
  const p = location.pathname || '/';
  return p.slice(0, p.lastIndexOf('/') + 1); // inkluderar avslutande '/'
}

export const API_BASE = `${deriveDir()}api`;

// 'units' och '/units' ger samma anrop: API_BASE + '/' + path.
export const apiUrl = (path) => `${API_BASE}/${String(path || '').replace(/^\/+/, '')}`;

// Field names from the API body models → Swedish labels shown in error banners.
const FIELD_LABELS = {
  datum: 'Datum',
  belopp: 'Belopp',
  riktning: 'Riktning',
  kategori: 'Kategori',
  beskrivning: 'Beskrivning',
  unit_id: 'Lägenhet',
  referens: 'Referens',
  manad: 'Månad',
  pris_per_m2: 'Pris per m²',
  ar: 'År',
  enhet: 'Lägenhet',
  text: 'Text',
  ranta: 'Ränta',
  buffert_pct: 'Buffertprocent',
  underhall_per_m2_year: 'Planerat underhåll per m²',
  beteckning: 'Beteckning',
  areal_m2: 'Areal',
  area_tal: 'Andelstal',
  rum: 'Rum',
  vaning: 'Våning',
  upplatelsetyp: 'Upplåtelseform',
  fornamn: 'Förnamn',
  efternamn: 'Efternamn',
  telefon: 'Telefon',
  epost: 'E-post',
  inflyttad_date: 'Inflyttningsdatum',
  unit: 'Lägenhet',
  member_id: 'Medlem',
  fr_o_t: 'Från och med',
  t_o_m: 'Till och med',
};

const FIELD_FALLBACK = 'Fältet';

function fieldLabel(loc) {
  const last = Array.isArray(loc) ? loc[loc.length - 1] : loc;
  if (typeof last === 'string' && FIELD_LABELS[last]) return FIELD_LABELS[last];
  if (typeof last === 'string' && last && last !== 'body') return last.replace(/_/g, ' ');
  return FIELD_FALLBACK;
}

// One FastAPI validation row → one Swedish sentence.
function numberOr(ctxVal, fallback) {
  const n = Number(ctxVal);
  return Number.isFinite(n) ? n : fallback;
}

function validationMessage(row) {
  const label = fieldLabel(row.loc);
  const type = String(row.type || '');
  const ctx = row.ctx || {};
  if (type === 'missing') return `Fältet “${label}” saknas.`;
  if (type === 'greater_than') {
    if (label === 'Belopp') return 'Ange ett belopp större än 0.';
    return `“${label}” måste vara större än ${numberOr(ctx.gt, 0)}.`;
  }
  if (type === 'greater_than_equal') return `“${label}” måste vara minst ${numberOr(ctx.ge, 0)}.`;
  if (type === 'less_than') return `“${label}” måste vara mindre än ${numberOr(ctx.lt, 0)}.`;
  if (type === 'less_than_equal') return `“${label}” får vara högst ${numberOr(ctx.le, 0)}.`;
  if (type === 'literal_error' || type === 'enum') return `Värdet för “${label}” är inte giltigt.`;
  if (type.includes('date') || type === 'string_to_date' || type === 'parsing' && label === 'Datum') {
    return `“${label}” är inte ett giltigt datum (ange ÅÅÅÅ-MM-DD).`;
  }
  if (type.endsWith('_type') || type.includes('parsing')) return `“${label}” har fel format.`;
  if (type.includes('too_short')) return `“${label}” är för kort.`;
  if (type.includes('too_long')) return `“${label}” är för lång.`;
  return `“${label}” kunde inte godkännas.`;
}

const STATUS_MESSAGES = {
  400: 'Begäran kunde inte förstås.',
  404: 'Uppgiften hittades inte.',
  405: 'Den åtgärden stöds inte ännu.',
  409: 'Uppgiften finns redan registrerad.',
  422: 'Inmatningen godkändes inte. Kontrollera fälten.',
};

export function humanError(detail, status) {
  if (Array.isArray(detail)) {
    const rows = detail.filter((r) => r && typeof r === 'object').map(validationMessage);
    return rows.length ? rows.join(' ') : (STATUS_MESSAGES[status] || `Något gick fel (HTTP ${status}).`);
  }
  if (typeof detail === 'string' && detail.trim()) return detail.trim();
  return STATUS_MESSAGES[status] || `Något gick fel (HTTP ${status}).`;
}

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
    res = await fetch(apiUrl(path), options);
  } catch {
    throw new Error('Kunde inte nå servern. Kontrollera att appen körs.');
  }
  if (res.status === 204) return null;
  let data = null;
  try { data = await res.json(); } catch { /* tomt eller icke-JSON svar */ }
  if (!res.ok) throw new Error(humanError(data && data.detail, res.status));
  return data;
}

export const list = (path) => api(path).then((d) => (d && Array.isArray(d.items) ? d.items : []));
