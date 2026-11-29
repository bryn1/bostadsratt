// views/granskning.js — granskning av investeringar och kostnader (MC 12904.9 B).
// Kontrakt: GET api('granskning') → {period, riktmarken, per_year[], anmarkningar[],
// begransningar[]} — byggt exakt mot den pinned formen, inga gissade nyckelnamn.
import { el, errorBox, skeletonList, skeletonKpis, emptyState,
  fmtKr, fmtNum } from '../ui.js';
import { api } from '../api.js';

// Riktmärken: nyckel → svensk etikett + enhet, i visningsordning.
const RIKTMARKE = [
  ['drift_kr_m2_ar', 'Drift (el/vatten/stad/sopor)', 'kr/m²/år'],
  ['underhall_kr_m2_ar', 'Underhåll', 'kr/m²/år'],
  ['forvaltning_kr_m2_man', 'Förvaltning', 'kr/m²/mån'],
];

// Bedömning: API-värde → badge (ok grönt, avvikelse bärnstens, saknar_data dämpad).
const BEDOMNING = {
  drift: 'Drift',
  underhall: 'Underhåll',
  forvaltning: 'Förvaltning',
};
const BEDOMNING_BADGE = {
  ok: ['badge badge-ok', 'OK'],
  avvikelse: ['badge badge-warn', 'Avvikelse'],
  saknar_data: ['badge', 'Saknar data'],
};

// Anmärkningar: allvarlighetsgrad → etikett + färgklass, sorterad allvarlig→varning→info.
const ALLVAR = { allvarlig: 0, varning: 1, info: 2 };
const ALLVAR_LABEL = { allvarlig: 'Allvarlig', varning: 'Varning', info: 'Info' };

const num2 = (n) => new Intl.NumberFormat('sv-SE', { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(n);

// Belopp → sträng; null/undefined/ICH-tal → '—' (t.ex. låneskuld kan vara null).
const money = (n) => (typeof n === 'number' && Number.isFinite(n) ? fmtKr(n) : '—');
const krPerM2 = (n, enhet) => (typeof n === 'number' && Number.isFinite(n) ? `${num2(n)} kr/m²/${enhet}` : '—');

export async function renderGranskning(root) {
  root.append(el('div', { class: 'card' },
    el('div', { class: 'card-header' },
      el('div', {},
        el('h1', { text: 'Granskning av investeringar och kostnader' }),
        el('p', { class: 'sub', text: 'Mönsteravikelser flaggas — kräv underlag vid anmärkningar. Detta är ingen revision.' }))),
    el('div', { id: 'gr-body' }, skeletonKpis(4), skeletonList(6))));

  const body = root.querySelector('#gr-body');
  let data;
  try {
    data = await api('granskning');
  } catch (err) {
    body.replaceChildren(errorBox(err.message, () => reload(root)));
    return;
  }
  if (!data || typeof data !== 'object' || !Array.isArray(data.per_year)) {
    body.replaceChildren(errorBox('Granskningssvaret hade oväntad form.'));
    return;
  }

  const years = data.per_year
    .filter((y) => y && typeof y === 'object')
    .slice()
    .sort((a, b) => Number(b.ar) - Number(a.ar)); // nyaste året först
  if (!years.length) {
    body.replaceChildren(emptyState({
      title: 'Granskningsunderlag saknas',
      desc: 'Det finns inga bokslutsår att granska ännu. Bokför transaktioner och bokslut under Ekonomi.',
      ctaLabel: 'Till Ekonomi',
      onCta: () => { location.hash = '#/ekonomi'; },
    }));
    return;
  }

  body.replaceChildren(
    periodBlock(data.period),
    legendBlock(data.riktmarken),
    ...years.map(yearCard),
    anmarkningarBlock(data.anmarkningar),
    begransningarBlock(data.begransningar));
}

function reload(root) {
  root.replaceChildren();
  renderGranskning(root);
}

// ---------- Period + riktmärken ----------

function periodBlock(period) {
  const fran = Number(period?.fran);
  const till = Number(period?.till);
  if (!Number.isFinite(fran) || !Number.isFinite(till)) return null;
  // År är identifierare, inte tal — ingen tusenskiljare ("2024", inte "2 024").
  return el('p', { class: 'muted small', style: 'margin-bottom:var(--space-2)',
    text: `Granskningsperiod ${String(fran)}–${String(till)}` });
}

function legendBlock(riktmarken) {
  const items = RIKTMARKE
    .map(([key, label, enhet]) => {
      const band = Array.isArray(riktmarken?.[key]) ? riktmarken[key] : null;
      const lo = Number(band?.[0]);
      const hi = Number(band?.[1]);
      if (!Number.isFinite(lo) || !Number.isFinite(hi)) return null;
      return el('span', { class: 'legend-item' },
        el('span', { class: 'legend-label', text: `${label}: ` }),
        el('span', { class: 'legend-band', text: `${fmtNum(lo)}–${fmtNum(hi)} ${enhet}` }));
    })
    .filter(Boolean);
  if (!items.length) return null;
  return el('div', { class: 'legend', 'aria-label': 'Riktmärken per kostnadskategori' },
    el('span', { class: 'legend-head', text: 'Riktmärken' }), ...items);
}

// ---------- Årskort ----------

function yearCard(y) {
  const ar = Number(y.ar);
  const bed = y.bedomning && typeof y.bedomning === 'object' ? y.bedomning : {};
  return el('section', { class: 'card' },
    el('h2', { class: 'year-title', text: Number.isFinite(ar) ? String(ar) : 'År saknas' }),
    el('div', { class: 'kpi-row' },
      kpi('Avgift', krPerM2(Number(y.avgift_kr_m2_man), 'mån')),
      kpi('Kostnad', krPerM2(Number(y.kostnad_kr_m2_ar), 'år')),
      kpi('Resultat', money(Number.isFinite(Number(y.resultat_kr)) ? Number(y.resultat_kr) : null)),
      kpi('Låneskuld', money(y.laneskuld_kr == null ? null : Number(y.laneskuld_kr)))),
    el('p', { class: 'bedo' },
      el('span', { class: 'muted small bedo-head', text: 'Bedömning' }),
      ...Object.entries(BEDOMNING).map(([key, label]) => {
        const [cls, text] = BEDOMNING_BADGE[bed[key]] || ['badge', 'Saknar data'];
        return el('span', { class: 'bedo-item' },
          el('span', { class: 'small muted', text: `${label}: ` }),
          el('span', { class: cls, text }));
      })),
    el('h3', { class: 'invest-title', text: 'Investeringar' }),
    investTable(y.investeringar));
}

function kpi(label, valueText) {
  return el('div', { class: 'kpi' },
    el('p', { class: 'kpi-label', text: label }),
    el('p', { class: 'kpi-value', text: valueText }));
}

function investTable(rows) {
  const list = Array.isArray(rows) ? rows.filter((r) => r && typeof r === 'object') : [];
  if (!list.length) {
    return el('p', { class: 'muted small', text: 'Inga investeringar registrerade för året.' });
  }
  return el('div', { class: 'table-wrapper' },
    el('table', {},
      el('caption', { class: 'visually-hidden', text: 'Investeringar för året' }),
      el('thead', {}, el('tr', {},
        el('th', { scope: 'col', text: 'Datum' }),
        el('th', { scope: 'col', text: 'Beskrivning' }),
        el('th', { scope: 'col', class: 'num', text: 'Belopp' }),
        el('th', { scope: 'col', class: 'col-wide', text: 'Referens' }))),
      el('tbody', {}, ...list.map((r) => el('tr', {},
        el('td', { text: typeof r.datum === 'string' ? r.datum.slice(0, 10) : '—' }),
        el('td', { text: r.beskrivning || '—' }),
        el('td', { class: 'num', text: money(r.belopp == null ? null : Number(r.belopp)) }),
        el('td', { class: 'col-wide small', text: r.referens || '—' }))))));
}

// ---------- Anmärkningar ----------

function anmarkningarBlock(rows) {
  const list = (Array.isArray(rows) ? rows.filter((r) => r && typeof r === 'object') : [])
    .slice()
    .sort((a, b) => (ALLVAR[a.allvar] ?? 9) - (ALLVAR[b.allvar] ?? 9)
      || Number(b.ar) - Number(a.ar));
  if (!list.length) return null;
  return el('section', { class: 'card' },
    el('h2', { text: 'Anmärkningar' }),
    el('p', { class: 'muted small', text: `Totalt ${fmtNum(list.length)} anmärkningar. Kräv underlag hos förvaltaren innan beslut.` }),
    el('div', { class: 'anm-list' }, ...list.map(anmRow)));
}

function anmRow(a) {
  const sev = ALLVAR[a.allvar] === undefined ? 'info' : a.allvar;
  const ar = Number(a.ar);
  const tx = a.transaktion_id == null ? null : Number(a.transaktion_id);
  return el('article', { class: `anm anm-${sev}` },
    el('div', { class: 'anm-head' },
      el('span', { class: 'badge', text: ALLVAR_LABEL[sev] }),
      el('span', { class: 'muted small', text: Number.isFinite(ar) ? String(ar) : '—' })),
    el('p', { class: 'anm-text', text: typeof a.text === 'string' && a.text.trim() ? a.text.trim() : 'Anmärkning saknar beskrivningstext.' }),
    el('p', { class: 'anm-meta' },
      `Belopp: ${money(a.belopp == null ? null : Number(a.belopp))}`,
      el('span', { class: 'anm-sep', text: ' · ' }),
      `Transaktion: ${tx != null && Number.isFinite(tx) ? `#${String(tx)}` : '—'}`));
}

// ---------- Begränsningar ----------

function begransningarBlock(rows) {
  const list = (Array.isArray(rows) ? rows : []).filter((s) => typeof s === 'string' && s.trim());
  if (!list.length) return null;
  return el('section', { class: 'card' },
    el('h2', { text: 'Begränsningar' }),
    el('ul', { class: 'begr' }, ...list.map((s) => el('li', { text: s.trim() }))));
}
