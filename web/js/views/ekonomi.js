// views/ekonomi.js — transaktioner: filter, tabell, CRUD, bulk-avgift, CSV-import.
import { el, errorBox, skeletonList, emptyState, openDrawer, field, formDataJson, toast,
  fmtKr, fmtDate, fmtNum, monthLabel, MANADER, KATEGORIER, INTAKTSKAT } from '../ui.js';
import { api } from '../api.js';
import { yearsPresent, invalidateYears } from '../years.js';

// `riktning` = the row/body field name (TxIn). The QUERY filter is spelled `rikting`
// per docs/ARCHITECTURE.md §API — that spelling is the contract and stays.
const state = { ar: '', manad: '', enhet: '', riktning: '' };
let unitLabels = new Map(); // senaste lägeshetsmappen, för om-laddning efter bulk/import

export async function renderEkonomi(root, params) {
  let units = [];
  let years = [];
  try {
    const res = await api('/units');
    units = res?.items || [];
  } catch { /* enhetsfelet visas i transaktionsladdningen */ }
  try {
    years = await yearsPresent();
  } catch { /* tomdatum: filtret får bara "Alla år" */ }
  const unitLabel = new Map(units.map((u) => [u.id, u.beteckning]));
  unitLabels = unitLabel;
  // Årsvalet måste finnas i datat — annars fallback till "Alla år".
  if (state.ar && !years.includes(Number(state.ar))) state.ar = '';
  if (!state.ar && years.includes(Number(params.ar))) state.ar = String(params.ar);

  root.append(el('div', { class: 'card' },
    el('div', { class: 'card-header' },
      el('div', {},
        el('h1', { text: 'Ekonomi' }),
        el('p', { class: 'sub', text: 'Inflöden och utflöden. Avgifter bokas i bulk per månad.' })),
      el('div', { class: 'actions' },
        el('button', { class: 'btn', type: 'button', text: 'Importera CSV', onclick: () => openImportForm(root, params) }),
        el('button', { class: 'btn', type: 'button', text: 'Boka avgifter', onclick: () => openBulkForm(root, params) }),
        el('button', { class: 'btn btn-primary', type: 'button', text: 'Ny transaktion', onclick: () => openTxForm(null, root, params, unitLabel) }))),
    filterRow(unitLabel, root, params, years),
    el('div', { id: 'tx-body' }, skeletonList(8))));

  loadTable(root, params, unitLabel);
}

// After any mutation: re-read which years exist and rebuild the view (filter options
// and table come from the same data, so they stay in sync — one mechanism).
function refresh(root, params) {
  invalidateYears();
  root.replaceChildren();
  renderEkonomi(root, params);
}

function filterRow(unitLabel, root, params, years = []) {
  const set = (key) => (ev) => { state[key] = ev.target.value; loadTable(root, params, unitLabel); };
  return el('form', { class: 'form-grid', style: 'margin-bottom:var(--space-5)', role: 'search',
      'aria-label': 'Filter för transaktioner', onsubmit: (ev) => ev.preventDefault() },
    fieldWrap(field({ name: 'f_ar', label: 'År', type: 'select', value: state.ar,
      options: [{ value: '', label: 'Alla år' }, ...years.map((y) => ({ value: String(y), label: String(y) }))] }),
      'onchange', set('ar')),
    fieldWrap(field({ name: 'f_manad', label: 'Månad', type: 'select', value: state.manad,
      options: [{ value: '', label: 'Alla månader' },
        ...MANADER.map((name, i) => ({ value: String(i + 1), label: name }))] }),
      'onchange', set('manad')),
    fieldWrap(field({ name: 'f_enhet', label: 'Lägenhet', type: 'select', value: state.enhet,
      options: [{ value: '', label: 'Alla lägenheter' },
        ...[...unitLabel.entries()].sort((a, b) => a[1].localeCompare(b[1], 'sv', { numeric: true }))
          .map(([id, b]) => ({ value: String(id), label: b }))] }),
      'onchange', set('enhet')),
    fieldWrap(field({ name: 'f_riktning', label: 'Riktning', type: 'select', value: state.riktning,
      options: [{ value: '', label: 'Inflöde + utflöde' },
        { value: 'inflow', label: 'Endast inflöde' }, { value: 'outflow', label: 'Endast utflöde' }] }),
      'onchange', set('riktning')));
}

function fieldWrap(node, evName, handler) {
  const control = node.querySelector('select, input');
  if (control && evName === 'onchange') control.addEventListener('change', handler);
  return node;
}

async function loadTable(root, params, unitLabel) {
  const body = root.querySelector('#tx-body');
  if (!body) return;
  body.replaceChildren(skeletonList(8));
  const q = new URLSearchParams();
  if (state.ar) q.set('ar', state.ar);
  if (state.manad) q.set('manad', state.manad);
  if (state.enhet) q.set('enhet', state.enhet);
  if (state.riktning) q.set('rikting', state.riktning); // queryparam stavas rikting per arkitekturkontraktet
  const qs = q.toString();
  let data;
  try {
    data = await api(`/transactions${qs ? `?${qs}` : ''}`);
  } catch (err) {
    body.replaceChildren(errorBox(err.message, () => loadTable(root, params, unitLabel)));
    return;
  }
  const items = data?.items || [];
  if (!items.length) {
    body.replaceChildren(emptyState({
      title: 'Inga transaktioner matchar filtret',
      desc: 'Justera filtren eller lägg in nya transaktioner.',
      ctaLabel: 'Ny transaktion',
      onCta: () => openTxForm(null, root, params, unitLabel),
    }));
    return;
  }
  const sumIn = Number(data.sum_inflow || 0);
  const sumOut = Number(data.sum_outflow || 0);
  body.replaceChildren(
    el('div', { class: 'table-wrapper' },
      el('table', {},
        el('caption', { class: 'visually-hidden', text: 'Transaktioner med valda filter' }),
        el('thead', {}, el('tr', {},
          el('th', { scope: 'col', text: 'Datum' }),
          el('th', { scope: 'col', text: 'Beskrivning' }),
          el('th', { scope: 'col', class: 'col-wide', text: 'Kategori' }),
          el('th', { scope: 'col', class: 'col-wide', text: 'Lägenhet' }),
          el('th', { scope: 'col', class: 'col-wide', text: 'Referens' }),
          el('th', { scope: 'col', class: 'num', text: 'Belopp' }),
          el('th', { scope: 'col', class: 'num', text: 'Åtgärder' }))),
        el('tbody', {}, ...items.map((t) => el('tr', {},
          el('td', { text: fmtDate(t.datum) }),
          el('td', { text: t.beskrivning || '—' }),
          el('td', { class: 'col-wide' }, el('span', { class: `badge ${t.riktning === 'inflow' ? 'badge-in' : 'badge-out'}`,
            text: KATEGORIER[t.kategori] || t.kategori })),
          el('td', { class: 'col-wide', text: t.unit_id != null ? (unitLabel.get(t.unit_id) || `#${t.unit_id}`) : '—' }),
          el('td', { class: 'small col-wide', text: t.referens || '—' }),
          el('td', { class: `num ${t.riktning === 'inflow' ? 'pos' : 'neg'}`,
            text: `${t.riktning === 'inflow' ? '+' : '−'}${fmtKr(t.belopp)}` }),
          el('td', { class: 'num' }, el('div', { class: 'row-actions' },
            el('button', { class: 'icon-btn', type: 'button', 'aria-label': `Redigera transaktion ${fmtDate(t.datum)} ${fmtKr(t.belopp)}`,
              text: '✎', onclick: () => openTxForm(t, root, params, unitLabel) }),
            el('button', { class: 'icon-btn danger', type: 'button', 'aria-label': `Ta bort transaktion ${fmtDate(t.datum)} ${fmtKr(t.belopp)}`,
              text: '🗑', onclick: async () => {
                if (!window.confirm(`Ta bort transaktionen ${fmtDate(t.datum)} · ${fmtKr(t.belopp)}?`)) return;
                try { await api(`/transactions/${t.id}`, { method: 'DELETE' }); toast('Transaktionen borttagen.'); refresh(root, params); }
                catch (err) { window.alert(`Kunde inte ta bort: ${err.message}`); }
              } })))))),
        // Summeringsraden har colspan som inte får följa med under 480px (då döljs
        // <tfoot> som en .col-wide) — summeringen finns redan i raden under tabellen.
        el('tfoot', { class: 'col-wide' }, el('tr', {},
          el('td', { colspan: '5', text: `${fmtNum(items.length)} transaktioner` }),
          el('td', { class: 'num', text: `+${fmtKr(sumIn)} / −${fmtKr(sumOut)}` }),
          el('td', { class: 'num', text: `=${fmtKr(sumIn - sumOut)}` }))))),
    el('p', { class: 'small muted', text: `${fmtNum(items.length)} transaktioner · summa inflöde ${fmtKr(sumIn)} · utflöde ${fmtKr(sumOut)} · resultat ${fmtKr(sumIn - sumOut)}.` }));
}

// ---------- Transaktionsform ----------
function openTxForm(tx, root, params, unitLabel) {
  const t = tx || {};
  const inKats = Object.entries(KATEGORIER).filter(([k]) => INTAKTSKAT.has(k))
    .map(([value, label]) => ({ value, label }));
  const outKats = Object.entries(KATEGORIER).filter(([k]) => !INTAKTSKAT.has(k))
    .map(([value, label]) => ({ value, label }));
  const form = el('form', { class: 'stack', novalidate: true },
    el('div', { class: 'form-grid' },
      field({ name: 'datum', label: 'Datum', type: 'date', required: true,
        value: t.datum || new Date().toISOString().slice(0, 10) }),
      field({ name: 'belopp', label: 'Belopp (kr, positift)', type: 'number', step: '0.01',
        inputmode: 'decimal', required: true, value: t.belopp ?? '' }),
      field({ name: 'riktning', label: 'Riktning', type: 'select', required: true,
        value: t.riktning || 'outflow',
        options: [{ value: 'inflow', label: 'Inflöde' }, { value: 'outflow', label: 'Utflöde' }] }),
      field({ name: 'kategori', label: 'Kategori', type: 'select', required: true,
        value: t.kategori || 'ovrigt', options: inKats.concat(outKats) }),
      field({ name: 'unit_id', label: 'Lägenhet (valfri)', type: 'select', value: t.unit_id ?? '',
        options: [{ value: '', label: '— ingen —' },
          ...[...unitLabel.entries()].sort((a, b) => a[1].localeCompare(b[1], 'sv', { numeric: true }))
            .map(([id, b]) => ({ value: String(id), label: b }))] }),
      field({ name: 'referens', label: 'Referens (fakturanummer)', value: t.referens || '' })),
    field({ name: 'beskrivning', label: 'Beskrivning', type: 'textarea', value: t.beskrivning || '' }),
    el('div', { id: 'tx-form-err' }),
    el('div', { class: 'form-actions' },
      el('button', { class: 'btn', type: 'button', text: 'Avbryt', onclick: () => drawer.close() }),
      el('button', { class: 'btn btn-primary', type: 'submit', text: 'Spara' })));

  const drawer = openDrawer(tx ? 'Redigera transaktion' : 'Ny transaktion', form);
  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const errBox = form.querySelector('#tx-form-err');
    errBox.replaceChildren();
    try {
      const data = formDataJson(form);
      data.belopp = Number(String(data.belopp).replace(',', '.'));
      if (!(data.belopp > 0)) throw new Error('Beloppet måste vara större än 0.');
      if (data.unit_id) data.unit_id = Number(data.unit_id);
      else delete data.unit_id;
      if (tx) await api(`/transactions/${tx.id}`, { method: 'PUT', body: data });
      else await api('/transactions', { method: 'POST', body: data });
      drawer.close();
      toast(tx ? 'Transaktionen uppdaterad.' : 'Transaktion sparad.');
      refresh(root, params);
    } catch (err) {
      errBox.replaceChildren(errorBox(err.message));
    }
  });
}

// ---------- Bulk-avgift ----------
function openBulkForm(root, params) {
  const form = el('form', { class: 'stack', novalidate: true },
    el('p', { class: 'muted small', text: 'Skapar en avgiftstransaktion per lägenhet: belopp = area × pris per m². Månaden kan bara bokas en gång.' }),
    el('div', { class: 'form-grid' },
      field({ name: 'manad', label: 'Månad (YYYY-MM)', required: true,
        value: `${params.ar}-${String(new Date().getMonth() + 1).padStart(2, '0')}`,
        placeholder: '2025-12', pattern: '\\d{4}-\\d{2}' }),
      field({ name: 'pris_per_m2', label: 'Pris per m² (kr/mån)', type: 'number', step: '0.01',
        inputmode: 'decimal', required: true, value: '4.20' })),
    el('div', { id: 'bulk-err' }),
    el('div', { class: 'form-actions' },
      el('button', { class: 'btn', type: 'button', text: 'Avbryt', onclick: () => drawer.close() }),
      el('button', { class: 'btn btn-primary', type: 'submit', text: 'Boka avgifter' })));

  const drawer = openDrawer('Boka månatliga avgifter', form);
  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const errBox = form.querySelector('#bulk-err');
    errBox.replaceChildren();
    try {
      const data = formDataJson(form);
      if (!/^\d{4}-\d{2}$/.test(data.manad || '')) throw new Error('Månad måste anges som YYYY-MM.');
      const res = await api('/transactions/bulk-avgift', { method: 'POST', body: {
        manad: data.manad, pris_per_m2: Number(String(data.pris_per_m2).replace(',', '.')) } });
      drawer.close();
      toast(`${res?.created ?? 0} avgifter bokförda för ${monthLabel(data.manad)}.`);
      refresh(root, params);
    } catch (err) {
      errBox.replaceChildren(errorBox(err.message));
    }
  });
}

// ---------- CSV-import ----------
function openImportForm(root, params) {
  const form = el('form', { class: 'stack', novalidate: true },
    el('p', { class: 'muted small',
      text: 'Kolumnvärden: datum,belopp,riktning,kategori,beskrivning,enhet,referens. Enhet matchas på beteckning (t.ex. 3/2).' }),
    field({ name: 'file', label: 'CSV-fil', type: 'file', required: true }),
    el('div', { id: 'import-err' }),
    el('div', { id: 'import-result' }),
    el('div', { class: 'form-actions' },
      el('button', { class: 'btn', type: 'button', text: 'Avbryt', onclick: () => drawer.close() }),
      el('button', { class: 'btn btn-primary', type: 'submit', text: 'Importera' })));

  const drawer = openDrawer('Importera transaktioner (CSV)', form);
  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const errBox = form.querySelector('#import-err');
    const resBox = form.querySelector('#import-result');
    errBox.replaceChildren(); resBox.replaceChildren();
    const fileInput = form.querySelector('input[type="file"]');
    if (!fileInput.files.length) { errBox.replaceChildren(errorBox('Välj en CSV-fil.')); return; }
    try {
      const fd = new FormData();
      fd.append('file', fileInput.files[0]);
      const res = await api('/import/transactions.csv', { method: 'POST', body: fd });
      const skipped = res?.skipped?.length || 0;
      resBox.replaceChildren(el('p', { class: 'banner-info', role: 'status',
        text: `Importerade ${fmtNum(res?.imported ?? 0)} rader.` +
          (skipped ? ` ${fmtNum(skipped)} rader hoppades över (felaktigt datum, okänd kategori eller okänd enhet).` : '') }));
      toast('Import klar.');
      refresh(root, params);
    } catch (err) {
      errBox.replaceChildren(errorBox(err.message));
    }
  });
}
