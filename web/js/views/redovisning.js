// views/redovisning.js — årsredovisning: RR/BR/nyckeltal/berättelse, jämförelse, utskrift, export.
import { el, errorBox, skeletonList, emptyState, fmtKr, fmtKr2, fmtNum } from '../ui.js';
import { api } from '../api.js';

const NYCKELTAL_LABEL = {
  resultat_per_m2: 'Resultat per m²',
  eget_kapital_per_m2: 'Eget kapital per m²',
  belaningsgrad: 'Belåningsgrad',
};

const SECTIONS = [
  ['rr', 'Resultaträkning'],
  ['br', 'Balansräkning'],
  ['nyckeltal', 'Nyckeltal'],
  ['berattelse', 'Förvaltningsberättelse'],
];

export async function renderRedovisning(root, params) {
  const ar = Number(params.ar) || new Date().getFullYear();
  root.append(el('div', { class: 'card' },
    el('div', { class: 'card-header' },
      el('div', {},
        el('h1', { text: `Årsredovisning ${ar}` }),
        el('p', { class: 'sub', text: 'BRF Syrsan i Helsingborg · org.nr 743000-2076 · Klockaregatan 2 b, 252 49 Helsingborg' })),
      el('div', { class: 'actions no-print' },
        el('label', { class: 'small muted', for: 'doc-ar', text: 'År' }),
        arSelect(ar),
        el('a', { class: 'btn', href: `/api/redovisning/${ar}/export.json`, download: '', text: 'Export JSON' }),
        el('a', { class: 'btn', href: `/api/redovisning/${ar}/export.csv`, download: '', text: 'Export CSV' }),
        el('button', { class: 'btn btn-primary', type: 'button', text: 'Skriv ut (A4)',
          onclick: () => window.print() }))),
    el('div', { id: 'red-body' }, skeletonList(10))));

  const body = root.querySelector('#red-body');
  let doc;
  try {
    doc = await api(`/redovisning/${ar}`);
  } catch (err) {
    body.replaceChildren(errorBox(err.message, () => reload(root, params)));
    return;
  }
  if (!doc || typeof doc !== 'object') {
    body.replaceChildren(errorBox('Redovisningssvaret hade oväntad form.'));
    return;
  }

  body.replaceChildren(
    el('div', { class: 'doc-tabs no-print', role: 'tablist', 'aria-label': 'Redovisningens avsnitt' },
      ...SECTIONS.map(([id, label], i) => el('button', {
        type: 'button', role: 'tab', id: `tab-${id}`, 'aria-selected': i === 0 ? 'true' : 'false',
        text: label, onclick: () => select(id),
      }))),
    el('article', { class: 'document', 'aria-label': `Årsredovisning ${ar}` },
      el('header', { class: 'doc-head' },
        el('p', { class: 'doc-title', text: `Årsredovisning ${ar}` }),
        el('p', { class: 'small muted', text: 'Bostadsrättsföreningen Syrsan i Helsingborg · org.nr 743000-2076 · registrerad 1942' })),
      section('rr', 'Resultaträkning', rrTable(doc.resultatrakning || [], doc.jamforelse?.prior_year)),
      section('br', 'Balansräkning', rowsTable(doc.balansrakning || [], 'Balansräkning')),
      section('nyckeltal', 'Nyckeltal', nyckeltalTable(doc.nyckeltal || {})),
      section('berattelse', 'Förvaltningsberättelse', berattelse(doc.forvaltningsberattelse))));

  select(SECTIONS[0][0]);
  function select(id) {
    for (const [sid] of SECTIONS) {
      const tab = body.querySelector(`#tab-${sid}`);
      const sec = body.querySelector(`[data-sec="${sid}"]`);
      if (!tab || !sec) continue;
      const on = sid === id;
      tab.setAttribute('aria-selected', on ? 'true' : 'false');
      sec.hidden = !on;
    }
  }
}

function section(id, title, content) {
  return el('section', { 'data-sec': id, role: 'tabpanel', 'aria-labelledby': `tab-${id}` },
    el('h2', { text: title }), content);
}

function arSelect(ar) {
  const now = new Date().getFullYear();
  const years = [now, now - 1, now - 2, now - 3, ar].filter((y, i, a) => a.indexOf(y) === i)
    .sort((a, b) => b - a);
  const sel = el('select', { id: 'doc-ar', 'aria-label': 'Visa årsredovisning för år',
    onchange: (ev) => { location.hash = `#/arsredovisning?ar=${ev.target.value}`; } },
    ...years.map((y) => el('option', { value: String(y), selected: y === ar || null, text: String(y) })));
  return sel;
}

const SUMMARAD = /^(summa|intresse|resultat|eget kapital|saldo fram|total)/i;
function isSummary(rad) { return SUMMARAD.test(String(rad || '').trim()); }

function rowsTable(rows, caption) {
  if (!Array.isArray(rows) || !rows.length) {
    return emptyState({ title: 'Underlag saknas', desc: 'Det finns inga bokförda uppgifter för detta år än.' });
  }
  return el('div', { class: 'table-wrapper' },
    el('table', {},
      el('caption', { class: 'visually-hidden', text: caption }),
      el('tbody', {}, ...rows.map((r) => el('tr', {},
        isSummary(r.rad)
          ? el('th', { scope: 'row', text: r.rad })
          : el('td', { text: r.rad }),
        el('td', { class: 'num', text: fmtKr(r.belopp) }))))));
}

function rrTable(rows, prior) {
  const base = rowsTable(rows, 'Resultaträkning');
  const priorRows = Array.isArray(prior) ? prior : [];
  if (!priorRows.length) return base;
  const priorMap = new Map(priorRows.map((r) => [String(r.rad).trim(), Number(r.belopp)]));
  const withDelta = rows.map((r) => {
    const p = priorMap.get(String(r.rad).trim());
    return { rad: r.rad, belopp: Number(r.belopp), prior: p, delta: Number.isFinite(p) ? Number(r.belopp) - p : null };
  });
  return el('div', { class: 'stack' },
    el('h3', { text: 'Jämförelse med föregående år', style: 'margin-top:var(--space-4)' }),
    el('div', { class: 'table-wrapper' },
      el('table', {},
        el('caption', { class: 'visually-hidden', text: 'Resultaträkning jämfört med föregående år' }),
        el('thead', {}, el('tr', {},
          el('th', { scope: 'col', text: 'Rad' }),
          el('th', { scope: 'col', class: 'num', text: 'I år' }),
          el('th', { scope: 'col', class: 'num', text: 'Föregående år' }),
          el('th', { scope: 'col', class: 'num', text: 'Ändring' }))),
        el('tbody', {}, ...withDelta.map((r) => el('tr', {},
          isSummary(r.rad) ? el('th', { scope: 'row', text: r.rad }) : el('td', { text: r.rad }),
          el('td', { class: 'num', text: fmtKr(r.belopp) }),
          el('td', { class: 'num', text: Number.isFinite(r.prior) ? fmtKr(r.prior) : '—' }),
          el('td', { class: `num ${r.delta == null ? '' : r.delta >= 0 ? 'pos' : 'neg'}`,
            text: r.delta == null ? '—' : `${r.delta >= 0 ? '+' : '−'}${fmtKr(Math.abs(r.delta))}` })))))));
}

function nyckeltalTable(n) {
  const entries = Object.entries(n).filter(([k]) => k !== 'demo');
  if (!entries.length) {
    return emptyState({ title: 'Nyckeltal saknas', desc: 'Nyckeltal räknas från bokslut och bokförda transaktioner.' });
  }
  return el('div', { class: 'table-wrapper' },
    el('table', {},
      el('caption', { class: 'visually-hidden', text: 'Nyckeltal för året' }),
      el('tbody', {}, ...entries.map(([key, val]) => {
        const label = NYCKELTAL_LABEL[key] || key.replace(/_/g, ' ');
        let text;
        if (typeof val !== 'number' || !Number.isFinite(val)) text = String(val ?? '—');
        else if (key.includes('belaningsgrad')) text = `${(val * 100).toLocaleString('sv-SE', { maximumFractionDigits: 1 })} %`;
        else if (key.includes('per_m2')) text = fmtKr2(val);
        else text = fmtKr(val);
        return el('tr', {}, el('th', { scope: 'row', text: label }), el('td', { class: 'num', text }));
      }))));
}

function berattelse(text) {
  if (typeof text !== 'string' || !text.trim()) {
    return emptyState({ title: 'Förvaltningsberättelse saknas', desc: 'Texten genereras från årets bokslutsdata.' });
  }
  return el('div', {}, ...text.split(/\n{1,}/).filter(Boolean).map((p) => el('p', { text: p.trim() })));
}

function reload(root, params) {
  root.replaceChildren();
  renderRedovisning(root, params);
}
