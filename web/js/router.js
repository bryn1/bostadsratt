// router.js — hash router + global bokslutsår parameter.
// Routes: #/oversikt #/enheter #/medlemmar #/ekonomi #/kalkyl #/arsredovisning[?ar=YYYY]
import { el } from './ui.js';
import { api } from './api.js';
import { renderOversikt } from './views/oversikt.js';
import { renderEnheter } from './views/enheter.js';
import { renderMedlemmar } from './views/medlemmar.js';
import { renderEkonomi } from './views/ekonomi.js';
import { renderKalkyl } from './views/kalkyl.js';
import { renderRedovisning } from './views/redovisning.js';

const ROUTES = [
  { hash: 'oversikt', label: 'Översikt', render: renderOversikt },
  { hash: 'enheter', label: 'Lägenheter', render: renderEnheter },
  { hash: 'medlemmar', label: 'Medlemmar', render: renderMedlemmar },
  { hash: 'ekonomi', label: 'Ekonomi', render: renderEkonomi },
  { hash: 'kalkyl', label: 'Kalkyl', render: renderKalkyl },
  { hash: 'arsredovisning', label: 'Årsredovisning', render: renderRedovisning },
];

const AR_KEY = 'brf.ar';
let defaultAr = new Date().getFullYear();

export function getAr() {
  const stored = Number(localStorage.getItem(AR_KEY));
  return Number.isFinite(stored) && stored > 1900 ? stored : defaultAr;
}

export function setAr(ar) {
  localStorage.setItem(AR_KEY, String(ar));
  syncArSelect();
  render(); // global filter: re-render current view with new år
}

function syncArSelect() {
  const sel = document.getElementById('ar-select');
  if (!sel) return;
  if (![...sel.options].some((o) => o.value === String(getAr()))) {
    sel.append(el('option', { value: String(getAr()), text: String(getAr()) }));
  }
  sel.value = String(getAr());
}

export function navigate(hash) {
  if (location.hash === hash) render();
  else location.hash = hash;
}

function parseHash() {
  const raw = (location.hash || '#/oversikt').replace(/^#\/?/, '');
  const [routePart, queryPart] = raw.split('?');
  const route = ROUTES.find((r) => r.hash === routePart) || ROUTES[0];
  const params = Object.fromEntries(new URLSearchParams(queryPart || ''));
  params.ar = Number(params.ar) || getAr();
  return { route, params };
}

async function loadArOptions() {
  const sel = document.getElementById('ar-select');
  const years = new Set([defaultAr, defaultAr - 1, defaultAr - 2]);
  try {
    const bokslut = await api('/bokslut');
    for (const row of bokslut?.items || []) if (Number.isFinite(Number(row.ar))) years.add(Number(row.ar));
  } catch { /* API unreachable: fallback years above */ }
  const sorted = [...years].sort((a, b) => b - a);
  sel.replaceChildren(...sorted.map((y) => el('option', { value: String(y), text: String(y) })));
  sel.value = String(getAr());
}

function buildTabs() {
  const ul = document.getElementById('tabs');
  ul.replaceChildren(...ROUTES.map((r) =>
    el('li', {}, el('a', { href: `#/${r.hash}`, 'data-hash': r.hash, text: r.label }))));
}

async function render() {
  const { route, params } = parseHash();
  document.title = `${route.label} — BRF Syrsan`;
  for (const a of document.querySelectorAll('#tabs a')) {
    if (a.dataset.hash === route.hash) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  }
  const mount = document.getElementById('view');
  mount.replaceChildren();
  try {
    await route.render(mount, params);
  } catch (err) {
    mount.replaceChildren(el('div', { class: 'card' },
      el('div', { class: 'banner-error', role: 'alert' },
        el('p', { text: `Fel: ${err && err.message ? err.message : 'okänt fel'}` }))));
  }
}

async function init() {
  buildTabs();
  // Vald år: senaste bokslut, annars senaste transaktionsår, annars nuvarande år.
  try {
    const bokslut = await api('/bokslut');
    const ar = Math.max(...(bokslut?.items || []).map((b) => Number(b.ar)).filter(Number.isFinite), 0);
    if (ar > 0) defaultAr = ar;
  } catch { /* körs inte ännu — fallback */ }
  if (defaultAr === new Date().getFullYear()) {
    try {
      const tx = await api('/transactions?manad=12');
      const ar = Math.max(...(tx?.items || []).map((t) => Number(String(t.datum).slice(0, 4))).filter(Number.isFinite), 0);
      if (ar > 0) defaultAr = ar;
    } catch { /* fallback */ }
  }
  if (!Number(Number(localStorage.getItem(AR_KEY)) || 0)) localStorage.setItem(AR_KEY, String(defaultAr));
  await loadArOptions();
  const sel = document.getElementById('ar-select');
  sel.addEventListener('change', () => setAr(Number(sel.value) || defaultAr));
  window.addEventListener('hashchange', render);
  await render();
}

init();
