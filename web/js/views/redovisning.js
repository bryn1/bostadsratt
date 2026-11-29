// views/redovisning.js — årsredovisning: RR/BR/nyckeltal/berättelse, jämförelse, utskrift, export.
import { el, errorBox, skeletonList, emptyState, field, toast, fmtKr, fmtKr2 } from '../ui.js';
import { api, API_BASE } from '../api.js';
import { yearsPresent } from '../years.js';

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
  let years = [];
  try {
    years = await yearsPresent();
  } catch { /* servern svarar inte — väljaren får bara detta år */ }
  root.append(el('div', { class: 'card' },
    el('div', { class: 'card-header' },
      el('div', {},
        el('h1', { text: `Årsredovisning ${ar}` }),
        el('p', { class: 'sub', text: 'BRF Syrsan i Helsingborg · org.nr 743000-2076 · Klockaregatan 2 b, 252 49 Helsingborg' })),
      el('div', { class: 'actions no-print' },
        el('label', { class: 'small muted', for: 'doc-ar', text: 'År' }),
        arSelect(ar, years),
        el('a', { class: 'btn', href: `${API_BASE}/redovisning/${ar}/export.json`, download: '', text: 'Export JSON' }),
        el('a', { class: 'btn', href: `${API_BASE}/redovisning/${ar}/export.csv`, download: '', text: 'Export CSV' }),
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
      section('rr', 'Resultaträkning', rrTable(doc.resultatrakning || [], priorRows(doc.jamforelse))),
      section('br', 'Balansräkning', rowsTable(doc.balansrakning || [], 'Balansräkning')),
      section('nyckeltal', 'Nyckeltal', nyckeltalTable(doc.nyckeltal || {})),
      section('berattelse', 'Förvaltningsberättelse',
        berattelseBlock(ar, doc.forvaltningsberattelse, () => reload(root, params)))));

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

// Jämförelse enligt kontraktet: jamforelse.prior_year = [{rad,belopp}] (docs/ARCHITECTURE).
// Tolererar tillfälligt en server som ännu keyar raderna på årstalssträng ('2023': [...]),
// så tabellen visas redan mot den gamla backenden — kontraktsgrenen är den primära.
function priorRows(jamforelse) {
  if (Array.isArray(jamforelse?.prior_year)) return jamforelse.prior_year;
  if (!jamforelse || typeof jamforelse !== 'object') return [];
  for (const [key, val] of Object.entries(jamforelse)) {
    if (/^\d{4}$/.test(key) && Array.isArray(val)) return val;
  }
  return [];
}

function section(id, title, content) {
  return el('section', { 'data-sec': id, role: 'tabpanel', 'aria-labelledby': `tab-${id}` },
    el('h2', { text: title }), content);
}

function arSelect(ar, dataYears = []) {
  // Bara år som faktiskt finns i datat (+ det valda, så URL:en aldrig blir tom).
  const years = [...dataYears, ar].filter((y, i, a) => Number.isFinite(Number(y)) && a.indexOf(y) === i)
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

// Förvaltningsberättelsen är redigerbar (DoD: templerad text + editable).
// Spara → PUT /api/redovisning/{ar}/berattelse {"text": str}; därefter hämtas
// dokumentet på nytt så att sidan visar det som faktiskt finns lagrat.
function berattelseBlock(ar, text, onSaved) {
  const current = typeof text === 'string' ? text : '';
  const wrap = el('div', {});

  function view() {
    const paras = current.split(/\n{1,}/).filter((p) => p.trim());
    wrap.replaceChildren(
      el('div', { class: 'form-actions no-print', style: 'justify-content:flex-start;margin-bottom:var(--space-3)' },
        el('button', { class: 'btn small', type: 'button', text: 'Redigera', onclick: edit })),
      ...(paras.length
        ? paras.map((p) => el('p', { text: p.trim() }))
        : [emptyState({
            title: 'Förvaltningsberättelse saknas',
            desc: 'Texten genereras från årets bokslutsdata. Du kan också skriva en egen.',
            ctaLabel: 'Skriv berättelse', onCta: edit })]));
  }

  function edit() {
    const ta = field({ name: 'berattelse', label: 'Förvaltningsberättelse', type: 'textarea',
      value: current, id: 'berattelse-text' }).querySelector('textarea');
    ta.setAttribute('aria-label', 'Text för förvaltningsberättelse');
    const errBox = el('div', {});
    const save = el('button', { class: 'btn btn-primary', type: 'submit', text: 'Spara' });
    const form = el('form', { class: 'stack no-print', novalidate: true, onsubmit: async (ev) => {
      ev.preventDefault();
      errBox.replaceChildren();
      save.disabled = true;
      try {
        await api(`/redovisning/${ar}/berattelse`, { method: 'PUT', body: { text: ta.value } });
        toast('Förvaltningsberättelsen sparad.');
        onSaved();
      } catch (err) {
        save.disabled = false;
        errBox.replaceChildren(errorBox(err.message));
      }
    } }, ta, errBox,
      el('div', { class: 'form-actions' },
        el('button', { class: 'btn', type: 'button', text: 'Avbryt', onclick: view }), save));
    wrap.replaceChildren(form);
    ta.focus();
  }

  view();
  return wrap;
}

function reload(root, params) {
  root.replaceChildren();
  renderRedovisning(root, params);
}
