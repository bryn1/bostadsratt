// ui.js — shared DOM helpers, formatters and state components (empty/loading/error).
// All copy Swedish; all interactive elements get accessible names.

export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, val] of Object.entries(attrs || {})) {
    if (val === null || val === undefined || val === false) continue;
    if (key === 'class') node.className = val;
    else if (key === 'text') node.textContent = String(val);
    else if (key.startsWith('on') && typeof val === 'function') node.addEventListener(key.slice(2).toLowerCase(), val);
    else if (key === 'dataset') Object.assign(node.dataset, val);
    else node.setAttribute(key, val === true ? '' : String(val));
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  return node;
}

const kr0 = new Intl.NumberFormat('sv-SE', { style: 'currency', currency: 'SEK', maximumFractionDigits: 0 });
const kr2 = new Intl.NumberFormat('sv-SE', { style: 'currency', currency: 'SEK', minimumFractionDigits: 2, maximumFractionDigits: 2 });
const num1 = new Intl.NumberFormat('sv-SE', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const num2 = new Intl.NumberFormat('sv-SE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const numInt = new Intl.NumberFormat('sv-SE', { maximumFractionDigits: 0 });

const safe = (n, fallback = 0) => (typeof n === 'number' && Number.isFinite(n) ? n : fallback);

export const fmtKr = (n) => kr0.format(safe(n));            // "1 234 kr"
export const fmtKr2 = (n) => kr2.format(safe(n));            // "4,20 kr"
export const fmtM2 = (n) => `${num1.format(safe(n))} m²`;
export const fmtKrPerM2 = (n) => `${num2.format(safe(n))} kr/m²`;
export const fmtNum = (n) => numInt.format(safe(n));
export const fmtPct = (n) => `${num1.format(safe(n))} %`;
export const fmtDate = (s) => (typeof s === 'string' && s ? s.slice(0, 10) : '—');

// Month names without a year — filter labels must not carry a placeholder year (DA F11).
export const MANADER = [
  'januari', 'februari', 'mars', 'april', 'maj', 'juni',
  'juli', 'augusti', 'september', 'oktober', 'november', 'december',
];

export function monthLabel(ym) {
  if (typeof ym !== 'string' || !/^\d{4}-\d{2}$/.test(ym)) return ym || '—';
  const [y, m] = ym.split('-').map(Number);
  return new Intl.DateTimeFormat('sv-SE', { month: 'long', year: 'numeric' }).format(new Date(y, m - 1, 1));
}

export const UPLATELSETYP = {
  etta: 'Eta', tvva: 'Tvåa', treva: 'Treva', fyra: 'Fyra',
};
export const KATEGORIER = {
  avgift: 'Avgift',
  ovriga_intakter: 'Övriga intäkter',
  skatt_fastighet: 'Fastighetsavgift',
  ranta: 'Räntekostnader',
  drift_el_vatten: 'Drift (el/vatten)',
  stad: 'Städning',
  sophamtning: 'Sophämtning',
  forvaltning: 'Förvaltning',
  underhall: 'Underhåll',
  planerat_underhall: 'Planerat underhåll',
  ovrigt: 'Övrigt',
};
export const INTAKTSKAT = new Set(['avgift', 'ovriga_intakter']);

// ---------- State components ----------

export function errorBox(message, retry) {
  return el('div', { class: 'banner-error', role: 'alert' },
    el('p', { text: `Fel: ${message}` }),
    retry ? el('button', { class: 'btn small', type: 'button', onclick: retry, text: 'Försök igen' }) : null);
}

export function skeletonList(rows = 6) {
  return el('div', { 'aria-hidden': 'true' },
    ...Array.from({ length: rows }, () => el('div', { class: 'skeleton row' })));
}

export function skeletonKpis(n = 3) {
  return el('div', { class: 'card-grid', 'aria-hidden': 'true' },
    ...Array.from({ length: n }, () => el('div', { class: 'skeleton kpi' })));
}

export function loadingLabel(label = 'Laddar…') {
  return el('p', { class: 'muted', style: 'display:flex;align-items:center;gap:var(--space-3)' },
    el('span', { class: 'spinner', 'aria-hidden': 'true' }), label);
}

export function emptyState({ title, desc, ctaLabel, onCta }) {
  return el('div', { class: 'empty-state' },
    el('p', { class: 'empty-title', text: title }),
    desc ? el('p', { class: 'empty-desc', text: desc }) : null,
    ctaLabel && onCta ? el('button', { class: 'btn btn-primary', type: 'button', text: ctaLabel, onclick: onCta }) : null);
}

export function toast(message) {
  const root = document.getElementById('toast-root');
  if (!root) return;
  const node = el('div', { class: 'toast', text: message });
  root.append(node);
  setTimeout(() => node.remove(), 4000);
}

// ---------- Form field helper ----------

export function field({ name, label, type = 'text', value = '', required = false, options, step, placeholder, inputmode, id }) {
  const inputId = id || `f-${name}-${Math.random().toString(36).slice(2, 7)}`;
  let control;
  if (type === 'select') {
    control = el('select', { id: inputId, name, required: required || null },
      ...(options || []).map((o) => el('option', { value: o.value, selected: String(o.value) === String(value) || null, text: o.label })));
  } else if (type === 'textarea') {
    control = el('textarea', { id: inputId, name, required: required || null, placeholder: placeholder || null });
    control.value = value || '';
  } else {
    control = el('input', {
      id: inputId, name, type, required: required || null,
      step: step || null, placeholder: placeholder || null, inputmode: inputmode || null,
      value: value ?? '',
    });
  }
  return el('div', { class: 'field' }, el('label', { for: inputId, text: label }), control);
}

export function formDataJson(form) {
  const out = {};
  for (const [key, val] of new FormData(form).entries()) {
    if (typeof val !== 'string') { out[key] = val; continue; }
    const trimmed = val.trim();
    if (trimmed === '') continue;
    out[key] = trimmed;
  }
  return out;
}

// ---------- Drawer (native dialog → focus trap, Esc, backdrop click closes) ----------

const openDrawers = new Set();

// Route changes close any open dialog (DA F10) — the router calls this before rendering.
export function closeAllDrawers() {
  for (const dlg of [...openDrawers]) if (dlg.open) dlg.close();
}

export function openDrawer(title, contentNode) {
  const root = document.getElementById('drawer-root');
  const dlg = el('dialog', { class: 'drawer', 'aria-modal': 'true', 'aria-label': title });
  openDrawers.add(dlg);
  const body = el('div', { class: 'drawer-body' });
  const inner = el('div', { class: 'drawer-inner' },
    el('div', { class: 'drawer-head' },
      el('h2', { text: title }),
      el('button', { class: 'icon-btn', type: 'button', 'aria-label': 'Stäng panel', text: '✕', onclick: () => close() })),
    body);
  body.append(contentNode);
  dlg.append(inner);
  dlg.addEventListener('click', (ev) => { if (ev.target === dlg) close(); });
  dlg.addEventListener('close', () => { openDrawers.delete(dlg); dlg.remove(); });
  root.append(dlg);
  dlg.showModal();
  (dlg.querySelector('input, select, textarea, button.btn') || dlg).focus();
  function close() { if (dlg.open) dlg.close(); }
  return { close, body };
}

// ---------- Bars ----------

export function barChart(items) {
  // items: [{label, value, shade?}]  shade = opacity 0.35..1 (no invented colors)
  const max = Math.max(...items.map((i) => Math.abs(safe(i.value))), 1);
  return el('div', { class: 'bars' },
    ...items.map((it, idx) => el('div', { class: 'bar-row' },
      el('span', { class: 'bar-label', text: it.label }),
      el('div', { class: 'bar-track', role: 'img', 'aria-label': `${it.label}: ${it.valueText || fmtKr(it.value)}` },
        el('div', {
          class: 'bar-fill',
          style: `width:${Math.max((Math.abs(safe(it.value)) / max) * 100, 0.5)}%;opacity:${it.shade ?? (0.45 + 0.55 * (1 - idx / Math.max(items.length - 1, 1)))}`,
        })),
      el('span', { class: 'bar-value', text: it.valueText || fmtKr(it.value) }))));
}

export function kpiCard(label, valueText, sub) {
  return el('section', { class: 'card kpi' },
    el('p', { class: 'kpi-label', text: label }),
    el('p', { class: 'kpi-value', text: valueText }),
    sub ? el('p', { class: 'kpi-sub', text: sub }) : null);
}
