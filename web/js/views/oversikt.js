// views/oversikt.js — KPI cards + kostnadsfördelning + senaste transaktioner.
import { el, errorBox, skeletonKpis, skeletonList, emptyState, kpiCard, barChart,
  fmtKr, fmtKrPerM2, fmtDate, fmtNum, KATEGORIER } from '../ui.js';
import { api } from '../api.js';

export async function renderOversikt(root, params) {
  const ar = params.ar;
  root.append(el('div', { class: 'card' },
    el('div', { class: 'card-header' },
      el('div', {},
        el('h1', { text: 'Översikt' }),
        el('p', { class: 'sub', text: `Bokslutsår ${ar} · BRF Syrsan i Helsingborg` }))),
    el('div', { id: 'ov-body' }, skeletonKpis(6))));

  const body = root.querySelector('#ov-body');
  const [txRes, kalkylRes, bokslutRes] = await Promise.allSettled([
    api(`/transactions?ar=${ar}`),
    api('/kalkyl'),
    api('/bokslut'),
  ]);

  const banners = [];
  if (txRes.status === 'rejected') banners.push(errorBox(txRes.reason.message, () => renderOversiktReset(root, params)));
  const kalkyl = kalkylRes.status === 'fulfilled' ? kalkylRes.value : null;

  const tx = txRes.status === 'fulfilled' ? (txRes.value?.items || []) : null;
  const sumIn = txRes.status === 'fulfilled' ? txRes.value?.sum_inflow : null;
  const sumOut = txRes.status === 'fulfilled' ? txRes.value?.sum_outflow : null;
  const resultat = Number.isFinite(sumIn) && Number.isFinite(sumOut) ? sumIn - sumOut : null;

  const bokslutRows = bokslutRes.status === 'fulfilled' ? (bokslutRes.value?.items || []) : [];
  const bs = bokslutRows
    .map((b) => ({ ar: Number(b.ar), ek: Number(b.summa_tillgangar) - Number(b.summa_skulder) }))
    .filter((b) => Number.isFinite(b.ar) && b.ar <= ar && Number.isFinite(b.ek))
    .sort((a, b) => b.ar - a.ar)[0];

  const snitt = kalkyl && Number.isFinite(Number(kalkyl.nuvarande_snitt_avgift_m2_man))
    ? Number(kalkyl.nuvarande_snitt_avgift_m2_man) : null;

  body.replaceChildren(
    ...banners,
    el('div', { class: 'card-grid' },
      kpiCard(`Resultat ${ar}`, resultat === null ? '—' : fmtKr(resultat),
        resultat === null ? 'Underlaget kunde inte hämtas' : `${fmtNum(tx.length)} transaktioner ${ar}`),
      kpiCard(`Intäkter ${ar}`, sumIn == null ? '—' : fmtKr(sumIn), 'Avgifter och övriga intäkter'),
      kpiCard(`Kostnader ${ar}`, sumOut == null ? '—' : fmtKr(sumOut), 'Alla utflöden'),
      kpiCard('Reserver (eget kapital)', bs ? fmtKr(bs.ek) : '—',
        bs ? `Enligt bokslut ${bs.ar}` : 'Bokslut saknas för detta år'),
      kpiCard('Snittavgift', snitt == null ? '—' : fmtKrPerM2(snitt), 'Nuvarande, per m²/mån'),
      kpiCard('Rekommenderad avgift', kalkyl && Number.isFinite(Number(kalkyl.rek_avgift_m2_man))
        ? fmtKrPerM2(Number(kalkyl.rek_avgift_m2_man)) : '—', 'Från kalkyl med buffert')),

    el('h2', { class: 'section-title', text: `Kostnadsfördelning ${ar}` }),
    tx ? kostnadsBars(tx) : skeletonList(4),

    el('h2', { class: 'section-title', text: `Senaste transaktioner ${ar}` }),
    tx ? recentTable(tx) : skeletonList(3),
  );
}

function kostnadsBars(tx) {
  const byKategori = new Map();
  for (const t of tx) {
    if (t.riktning !== 'outflow') continue;
    byKategori.set(t.kategori, (byKategori.get(t.kategori) || 0) + Number(t.belopp || 0));
  }
  const items = [...byKategori.entries()]
    .map(([k, v]) => ({ label: KATEGORIER[k] || k, value: v }))
    .sort((a, b) => b.value - a.value);
  if (!items.length) {
    return emptyState({ title: 'Inga utgifter för året', desc: 'Registrera transaktioner under Ekonomi för att se fördelningen.' });
  }
  return el('div', { class: 'card' }, barChart(items));
}

function recentTable(tx) {
  const recent = [...tx]
    .sort((a, b) => String(b.datum).localeCompare(String(a.datum)) || Number(b.id) - Number(a.id))
    .slice(0, 8);
  if (!recent.length) {
    return emptyState({
      title: 'Inga transaktioner för året',
      desc: 'Lägg in transaktioner eller boka månatliga avgifter under Ekonomi.',
      ctaLabel: 'Till Ekonomi',
      onCta: () => { location.hash = '#/ekonomi'; },
    });
  }
  return el('div', { class: 'card' }, el('div', { class: 'table-wrapper' },
    el('table', {},
      el('thead', {}, el('tr', {},
        el('th', { scope: 'col', text: 'Datum' }),
        el('th', { scope: 'col', text: 'Beskrivning' }),
        el('th', { scope: 'col', class: 'col-wide', text: 'Kategori' }),
        el('th', { scope: 'col', class: 'num', text: 'Belopp' }))),
      el('tbody', {}, ...recent.map((t) => el('tr', {},
        el('td', { text: fmtDate(t.datum) }),
        el('td', { text: t.beskrivning || KATEGORIER[t.kategori] || t.kategori }),
        el('td', { class: 'col-wide' }, el('span', { class: `badge ${t.riktning === 'inflow' ? 'badge-in' : 'badge-out'}`,
          text: KATEGORIER[t.kategori] || t.kategori })),
        el('td', { class: `num ${t.riktning === 'inflow' ? 'pos' : 'neg'}`,
          text: `${t.riktning === 'inflow' ? '+' : '−'}${fmtKr(t.belopp)}` })))))));
}

function renderOversiktReset(root, params) {
  root.replaceChildren();
  renderOversikt(root, params);
}
