// views/kalkyl.js — rek avgift/m², kostnadsnedbrytning, räntesensitivitet, 5-år prognosis.
import { el, errorBox, skeletonKpis, skeletonList, openDrawer, field, formDataJson, toast, barChart,
  fmtKr, fmtKrPerM2, fmtNum, fmtPct } from '../ui.js';
import { api } from '../api.js';

const DELAR = [
  ['drift', 'Drift (el, vatten, soptaxa)'],
  ['underhall', 'Underhåll'],
  ['planerat_underhall', 'Planerat underhåll'],
  ['forvaltning', 'Förvaltning'],
  ['skatt', 'Fastighetsavgift'],
  ['ranta', 'Räntor'],
  ['buffer', 'Buffert'],
];

export async function renderKalkyl(root, params) {
  root.append(el('div', { class: 'card' },
    el('div', { class: 'card-header' },
      el('div', {},
        el('h1', { text: 'Kalkyl' }),
        el('p', { class: 'sub', text: 'Rekommenderad avgift per m² och månad, med hänsyn till drift, underhåll, räntor och buffert.' })),
      el('div', { class: 'actions' },
        el('button', { class: 'btn', type: 'button', text: 'Ändra antaganden', onclick: () => openAssumptionForm(root, params) }))),
    el('div', { id: 'kal-body' }, skeletonKpis(3), skeletonList(6))));

  const body = root.querySelector('#kal-body');
  let k;
  try {
    k = await api('/kalkyl');
  } catch (err) {
    body.replaceChildren(errorBox(err.message, () => reload(root, params)));
    return;
  }
  if (!k || typeof k !== 'object') {
    body.replaceChildren(errorBox('Kalkylsvaret hade oväntad form.'));
    return;
  }

  const kost = k.kostnad_per_m2_man || {};
  const bars = DELAR
    .filter(([key]) => Number.isFinite(Number(kost[key])))
    .map(([key, label]) => ({ label, value: Number(kost[key]), valueText: fmtKrPerM2(Number(kost[key])) }));
  const rek = Number(k.rek_avgift_m2_man);
  const nu = Number(k.nuvarande_snitt_avgift_m2_man);
  const diff = Number.isFinite(rek) && Number.isFinite(nu) ? rek - nu : null;

  body.replaceChildren(
    el('div', { class: 'split-2' },
      antagandenPanel(k.antaganden || {}),
      el('div', { class: 'stack' },
        el('div', { class: 'card-grid' },
          el('section', { class: 'card kpi' },
            el('p', { class: 'kpi-label', text: 'Rekommenderad avgift' }),
            el('p', { class: 'kpi-value hero', text: Number.isFinite(rek) ? fmtKrPerM2(rek) : '—' }),
            el('p', { class: 'kpi-sub', text: 'per m² och månad, inkl. buffert' })),
          kpiMini('Nuvarande snitt', Number.isFinite(nu) ? fmtKrPerM2(nu) : '—'),
          kpiMini('Skillnad', diff === null ? '—'
            : `${diff >= 0 ? '+' : '−'}${fmtKrPerM2(Math.abs(diff))}`,
            diff === null ? undefined : (diff > 0.005 ? 'avgiften bör höjas' : diff < -0.005 ? 'avgiften kan sänkas' : 'av vikt'))),

        engangsinvesteringarBlock(k.engangsinvesteringar),

        el('section', { class: 'card' },
          el('h2', { class: 'section-title', style: 'margin-top:0', text: 'Kostnad per m² och månad' }),
          bars.length ? barChart(bars) : el('p', { class: 'muted', text: 'Underlag saknas.' }),
          Number.isFinite(Number(kost.total))
            ? el('p', { class: 'small muted', style: 'margin-top:var(--space-4)',
                text: `Summa kostnad ${fmtKrPerM2(Number(kost.total))} · rek avgift ${Number.isFinite(rek) ? fmtKrPerM2(rek) : '—'} (inkl. buffert).` }) : null),

        rantaTable(k.ransensitivitet || {}),
        prognosTable(k.prognos_5ar || []))),
  );
}

function kpiMini(label, valueText, sub) {
  return el('section', { class: 'card kpi' },
    el('p', { class: 'kpi-label', text: label }),
    el('p', { class: 'kpi-value', text: valueText }),
    sub ? el('p', { class: 'kpi-sub', text: sub }) : null);
}

function antagandenPanel(a) {
  const ranta = Number(a.ranta);
  return el('section', { class: 'card' },
    el('h2', { class: 'section-title', style: 'margin-top:0', text: 'Antaganden' }),
    el('dl', { style: 'display:grid;gap:var(--space-3);margin:0' },
      antRow('Lånets snittraenta', Number.isFinite(ranta) ? fmtPct(ranta * 100) : '—'),
      antRow('Buffert', Number.isFinite(Number(a.buffert_pct)) ? fmtPct(Number(a.buffert_pct)) : '—'),
      antRow('Planerat underhåll', Number.isFinite(Number(a.underhall_per_m2_year))
        ? `${fmtKr(Number(a.underhall_per_m2_year))} /m²/år` : '—')),
    el('p', { class: 'small muted', text: 'Formel: (drift + underhåll + planerat underhåll + förvaltning + avgift + ränta × låneskuld) / area / 12 × (1 + buffert).' }));
}

const antRow = (label, value) => el('div', { style: 'display:flex;justify-content:space-between;gap:var(--space-3)' },
  el('dt', { class: 'muted small', text: label }),
  el('dd', { style: 'margin:0;font-family:var(--font-mono)', text: value }));

// Engångsinvesteringar (>= 50 000 kr) undantas ur rekommendationsformeln (domain.py) —
// kontexten visas så ägaren ser att skärmen inte fördiger de stora engångsposterna (DA-c4 P1).
function engangsinvesteringarBlock(e) {
  const antal = Number(e?.antal);
  if (!Number.isFinite(antal) || antal <= 0) return null;
  const belopp = Number(e?.belopp_kr);
  return el('section', { class: 'card' },
    el('h2', { class: 'section-title', style: 'margin-top:0', text: 'Engångsinvesteringar som inte ingår i rekommendationen' }),
    el('dl', { style: 'display:grid;gap:var(--space-3);margin:0' },
      antRow('Sammanlagt belopp', Number.isFinite(belopp) ? fmtKr(belopp) : '—'),
      antRow('Antal poster', `${fmtNum(antal)} st`)),
    el('p', { class: 'small muted', text: 'Större engångsposter för underhåll och investeringar, 50 000 kr eller mer, är undantagna ur rekommendationen så att den bara visar föreningens återkommande kostnad. Finansiera dem i stället med avgiftsökning eller föreningens reserve. I 5-år prognosisen ingår fortfarande dessa poster i resultatet, och låneskulden amorteras därför endast under år med positivt resultat.' }));
}

function rantaTable(rs) {
  const rows = [
    ['Ränta −1 procentenhet', rs.minus_1pp],
    ['Ränta oförändrad', rs.oforandrad],
    ['Ränta +1 procentenhet', rs.plus_1pp],
  ].filter(([, v]) => Number.isFinite(Number(v)));
  if (!rows.length) return null;
  return el('section', { class: 'card' },
    el('h2', { class: 'section-title', style: 'margin-top:0', text: 'Räntesensitivitet' }),
    el('div', { class: 'table-wrapper' },
      el('table', {},
        el('caption', { class: 'visually-hidden', text: 'Rekommenderad avgift vid olika räntenivåer' }),
        el('tbody', {}, ...rows.map(([label, v]) => el('tr', {},
          el('th', { scope: 'row', text: label }),
          el('td', { class: 'num', text: fmtKrPerM2(Number(v)) })))))));
}

function prognosTable(rows) {
  if (!Array.isArray(rows) || !rows.length) {
    return el('section', { class: 'card' }, el('p', { class: 'muted', text: 'Prognos underlag saknas — kräv bokslut.' }));
  }
  return el('section', { class: 'card' },
    el('h2', { class: 'section-title', style: 'margin-top:0', text: '5-år prognosis' }),
    el('div', { class: 'table-wrapper' },
      el('table', {},
        el('caption', { class: 'visually-hidden', text: 'Fem års prognos: intäkter, kostnader, resultat, låneskuld' }),
        el('thead', {}, el('tr', {},
          el('th', { scope: 'col', text: 'År' }),
          el('th', { scope: 'col', class: 'num', text: 'Intäkter' }),
          el('th', { scope: 'col', class: 'num', text: 'Kostnader' }),
          el('th', { scope: 'col', class: 'num', text: 'Resultat' }),
          el('th', { scope: 'col', class: 'num', text: 'Låneskuld' }))),
        el('tbody', {}, ...rows.map((r) => el('tr', {},
          el('th', { scope: 'row', text: fmtNum(r.ar) }),
          el('td', { class: 'num', text: fmtKr(r.intakter) }),
          el('td', { class: 'num', text: fmtKr(r.kostnader) }),
          el('td', { class: `num ${Number(r.resultat) >= 0 ? 'pos' : 'neg'}`, text: fmtKr(r.resultat) }),
          el('td', { class: 'num', text: fmtKr(r.laneskuld) })))))));
}

function openAssumptionForm(root, params) {
  api('/assumptions').then((a) => {
    if (!a || typeof a !== 'object') throw new Error('Antagandesvar hade oväntad form.');
    const form = el('form', { class: 'stack', novalidate: true },
      el('div', { class: 'form-grid' },
        field({ name: 'ranta', label: 'Snittraenta (t.ex. 0,035)', type: 'number', step: '0.001',
          inputmode: 'decimal', required: true, value: a.ranta ?? '' }),
        field({ name: 'buffert_pct', label: 'Buffert (%)', type: 'number', step: '0.1',
          inputmode: 'decimal', required: true, value: a.buffert_pct ?? '' }),
        field({ name: 'underhall_per_m2_year', label: 'Planerat underhåll (kr/m²/år)', type: 'number',
          step: '1', inputmode: 'decimal', required: true, value: a.underhall_per_m2_year ?? '' })),
      el('div', { id: 'asm-err' }),
      el('div', { class: 'form-actions' },
        el('button', { class: 'btn', type: 'button', text: 'Avbryt', onclick: () => drawer.close() }),
        el('button', { class: 'btn btn-primary', type: 'submit', text: 'Spara antaganden' })));
    const drawer = openDrawer('Antaganden för kalkyl', form);
    form.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const errBox = form.querySelector('#asm-err');
      errBox.replaceChildren();
      try {
        const d = formDataJson(form);
        const body = {
          ...a,
          ranta: Number(String(d.ranta).replace(',', '.')),
          buffert_pct: Number(String(d.buffert_pct).replace(',', '.')),
          underhall_per_m2_year: Number(String(d.underhall_per_m2_year).replace(',', '.')),
        };
        await api('/assumptions', { method: 'PUT', body });
        drawer.close();
        toast('Antaganden sparade.');
        reload(root, params);
      } catch (err) {
        errBox.replaceChildren(errorBox(err.message));
      }
    });
  }).catch((err) => window.alert(`Kunde inte hämta antaganden: ${err.message}`));
}

function reload(root, params) {
  root.replaceChildren();
  renderKalkyl(root, params);
}
