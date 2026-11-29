// router.js — hash router + global bokslutsår parameter.
// Routes: #/oversikt #/enheter #/medlemmar #/ekonomi #/kalkyl #/arsredovisning[?ar=YYYY]
// Okänd route → egen "Sidan hittades inte"-vy (DA F9). Routebyte stänger öppna paneler (DA F10).
import { el, closeAllDrawers } from './ui.js';
import { yearsPresent, onYearsChanged } from './years.js';
import { renderOversikt } from './views/oversikt.js';
import { renderEnheter } from './views/enheter.js';
import { renderMedlemmar } from './views/medlemmar.js';
import { renderEkonomi } from './views/ekonomi.js';
import { renderKalkyl } from './views/kalkyl.js';
import { renderGranskning } from './views/granskning.js';
import { renderRedovisning } from './views/redovisning.js';

const ROUTES = [
  { hash: 'oversikt', label: 'Översikt', render: renderOversikt },
  { hash: 'enheter', label: 'Lägenheter', render: renderEnheter },
  { hash: 'medlemmar', label: 'Medlemmar', render: renderMedlemmar },
  { hash: 'ekonomi', label: 'Ekonomi', render: renderEkonomi },
  { hash: 'kalkyl', label: 'Kalkyl', render: renderKalkyl },
  { hash: 'granskning', label: 'Granskning', render: renderGranskning },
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
  const value = String(getAr());
  if ([...sel.options].some((o) => o.value === value)) sel.value = value;
}

function parseHash() {
  const raw = (location.hash || '#/oversikt').replace(/^#\/?/, '');
  const [routePart, queryPart] = raw.split('?');
  const route = ROUTES.find((r) => r.hash === routePart)
    || (routePart === '' ? ROUTES[0] : null);
  const params = Object.fromEntries(new URLSearchParams(queryPart || ''));
  params.ar = Number(params.ar) || getAr();
  return { route, params, raw };
}

function notFoundView(raw) {
  return el('div', { class: 'card', style: 'text-align:center;padding:var(--space-16) var(--space-6)' },
    el('h1', { text: 'Sidan hittades inte' }),
    el('p', { class: 'muted', style: 'margin:var(--space-3) auto var(--space-6)',
      text: `Adressen “#/${String(raw || '').split('?')[0]}” finns inte i administrationen.` }),
    el('a', { class: 'btn btn-primary', href: '#/oversikt', text: 'Till Översikt' }));
}

// Årsvalen hämtas från datat — inga påhittade år (DA F8).
async function loadArOptions() {
  const sel = document.getElementById('ar-select');
  if (!sel) return;
  let years = [];
  try {
    years = await yearsPresent();
  } catch { /* servern svarar inte */ }
  if (!years.length) years = [defaultAr];
  let ar = getAr();
  if (!years.includes(ar)) {
    ar = years.includes(defaultAr) ? defaultAr : years[0];
    localStorage.setItem(AR_KEY, String(ar));
  }
  sel.replaceChildren(...years.map((y) => el('option', { value: String(y), text: String(y) })));
  sel.value = String(ar);
}

function buildTabs() {
  const ul = document.getElementById('tabs');
  ul.replaceChildren(...ROUTES.map((r) =>
    el('li', {}, el('a', { href: `#/${r.hash}`, 'data-hash': r.hash, text: r.label }))));
}

function markActiveTab(hash) {
  for (const a of document.querySelectorAll('#tabs a')) {
    if (a.dataset.hash === hash) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  }
}

async function render() {
  closeAllDrawers(); // route change stänger öppna dialoger (DA F10)
  const { route, params, raw } = parseHash();
  const mount = document.getElementById('view');
  mount.replaceChildren();
  if (!route) {
    document.title = 'Sidan hittades inte — BRF Syrsan';
    markActiveTab(null);
    mount.append(notFoundView(raw));
    return;
  }
  document.title = `${route.label} — BRF Syrsan`;
  markActiveTab(route.hash);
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
  // Vald år = senaste året som faktiskt finns i datat (bokslut + transaktioner).
  try {
    const years = await yearsPresent();
    if (years.length) defaultAr = years[0];
  } catch { /* körs inte ännu — fallback nuvarande år */ }
  if (!Number(Number(localStorage.getItem(AR_KEY)) || 0)) localStorage.setItem(AR_KEY, String(defaultAr));
  onYearsChanged(() => { loadArOptions(); }); // nyåriga bokföringar uppdaterar väljaren
  await loadArOptions();
  const sel = document.getElementById('ar-select');
  sel.addEventListener('change', () => setAr(Number(sel.value) || defaultAr));
  window.addEventListener('hashchange', render);
  await render();
}

init();
