// views/enheter.js — lägenheter: tabell + CRUD via drawer.
import { el, errorBox, skeletonList, emptyState, openDrawer, field, formDataJson, toast,
  UPLATELSETYP, fmtM2, fmtNum } from '../ui.js';
import { api, list } from '../api.js';

export async function renderEnheter(root, params) {
  const card = el('div', { class: 'card' },
    el('div', { class: 'card-header' },
      el('div', {},
        el('h1', { text: 'Lägenheter' }),
        el('p', { class: 'sub', text: 'Föreningens 36 enheter med area, rum, våning och nuvarande medlem.' })),
      el('div', { class: 'actions' },
        el('button', { class: 'btn btn-primary', type: 'button', text: 'Ny lägenhet', onclick: () => openUnitForm(null, root, params) }))),
    el('div', { id: 'enh-body' }, skeletonList(8)));
  root.append(card);

  let units, rights, members;
  try {
    [units, rights, members] = await Promise.all([
      list('/units'), list('/rights'), list('/members'),
    ]);
  } catch (err) {
    card.querySelector('#enh-body').replaceChildren(errorBox(err.message, () => reload(root, params)));
    return;
  }

  const memberName = new Map(members.map((m) => [m.id, `${m.fornamn} ${m.efternamn}`]));
  const now = new Date().toISOString().slice(0, 10);
  const unitMember = new Map();
  for (const r of rights) {
    const valid = !r.t_o_m || r.t_o_m >= now;
    if (valid && r.unit_id != null && !unitMember.has(r.unit_id)) {
      unitMember.set(r.unit_id, memberName.get(r.member_id) || 'Okänd medlem');
    }
  }

  const body = card.querySelector('#enh-body');
  if (!units.length) {
    body.replaceChildren(emptyState({
      title: 'Inga lägenheter',
      desc: 'Lägg till föreningens lägenheter för att komma igång.',
      ctaLabel: 'Ny lägenhet',
      onCta: () => openUnitForm(null, root, params),
    }));
    return;
  }

  const sorted = [...units].sort((a, b) =>
    String(a.beteckning).localeCompare(String(b.beteckning), 'sv', { numeric: true }));
  const totalArea = sorted.reduce((s, u) => s + Number(u.areal_m2 || 0), 0);
  const totalTal = sorted.reduce((s, u) => s + Number(u.area_tal || 0), 0);

  body.replaceChildren(el('div', { class: 'table-wrapper' },
    el('table', {},
      el('caption', { class: 'visually-hidden', text: 'Föreningens lägenheter' }),
      el('thead', {}, el('tr', {},
        el('th', { scope: 'col', text: 'Beteckning' }),
        el('th', { scope: 'col', class: 'num', text: 'Area' }),
        el('th', { scope: 'col', class: 'num', text: 'Rum' }),
        el('th', { scope: 'col', class: 'num', text: 'Våning' }),
        el('th', { scope: 'col', text: 'Typ' }),
        el('th', { scope: 'col', text: 'Medlem' }),
        el('th', { scope: 'col', class: 'num', text: 'Åtgärder' }))),
      el('tbody', {}, ...sorted.map((u) => el('tr', {},
        el('th', { scope: 'row', text: u.beteckning }),
        el('td', { class: 'num', text: fmtM2(u.areal_m2) }),
        el('td', { class: 'num', text: fmtNum(u.rum) }),
        el('td', { class: 'num', text: fmtNum(u.vaning) }),
        el('td', {}, el('span', { class: 'badge', text: UPLATELSETYP[u.upplatelsetyp] || u.upplatelsetyp })),
        el('td', { text: unitMember.get(u.id) || '—' }),
        el('td', { class: 'num' }, el('div', { class: 'row-actions' },
          el('button', { class: 'icon-btn', type: 'button', 'aria-label': `Redigera lägenhet ${u.beteckning}`,
            text: '✎', onclick: () => openUnitForm(u, root, params) }),
          el('button', { class: 'icon-btn danger', type: 'button', 'aria-label': `Ta bort lägenhet ${u.beteckning}`,
            text: '🗑', onclick: () => deleteUnit(u, root, params) })))))),
      el('tfoot', {}, el('tr', {},
        el('td', { text: `${fmtNum(sorted.length)} lägenheter` }),
        el('td', { class: 'num', text: fmtM2(totalArea) }),
        el('td', { class: 'num', text: `∑ ${fmtNum(totalTal)}` }),
        el('td', { colspan: '4' })) ))));
}

function openUnitForm(unit, root, params) {
  const u = unit || {};
  const form = el('form', { class: 'stack', novalidate: true },
    el('div', { class: 'form-grid' },
      field({ name: 'beteckning', label: 'Beteckning (t.ex. 3/2)', value: u.beteckning || '', required: true }),
      field({ name: 'upplatelsetyp', label: 'Upplåtelseform', type: 'select', value: u.upplatelsetyp || 'tvva',
        options: Object.entries(UPLATELSETYP).map(([value, label]) => ({ value, label })) }),
      field({ name: 'areal_m2', label: 'Area (m²)', type: 'number', step: '0.1', inputmode: 'decimal',
        value: u.areal_m2 ?? '', required: true }),
      field({ name: 'area_tal', label: 'Andelstal', type: 'number', step: '1', inputmode: 'numeric',
        value: u.area_tal ?? '', required: true }),
      field({ name: 'rum', label: 'Antal rum', type: 'number', step: '1', inputmode: 'numeric',
        value: u.rum ?? '', required: true }),
      field({ name: 'vaning', label: 'Våning', type: 'number', step: '1', inputmode: 'numeric',
        value: u.vaning ?? '', required: true })),
    el('div', { id: 'unit-form-err' }),
    el('div', { class: 'form-actions' },
      el('button', { class: 'btn', type: 'button', text: 'Avbryt', onclick: () => drawer.close() }),
      el('button', { class: 'btn btn-primary', type: 'submit', text: 'Spara' })));

  const drawer = openDrawer(unit ? `Redigera lägenhet ${unit.beteckning}` : 'Ny lägenhet', form);
  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const errBox = form.querySelector('#unit-form-err');
    errBox.replaceChildren();
    const data = formDataJson(form);
    for (const k of ['areal_m2', 'area_tal', 'rum', 'vaning']) {
      if (data[k] !== undefined) data[k] = Number(data[k].replace(',', '.'));
    }
    try {
      if (unit) await api(`/units/${unit.id}`, { method: 'PUT', body: data });
      else await api('/units', { method: 'POST', body: data });
      drawer.close();
      toast(unit ? 'Lägenheten uppdaterad.' : 'Lägenhet tillagd.');
      reload(root, params);
    } catch (err) {
      errBox.replaceChildren(errorBox(err.message));
    }
  });
}

async function deleteUnit(unit, root, params) {
  if (!window.confirm(`Ta bort lägenhet ${unit.beteckning}? Rättigheter och transaktioner måste först flyttas.`)) return;
  try {
    await api(`/units/${unit.id}`, { method: 'DELETE' });
    toast('Lägenheten borttagen.');
    reload(root, params);
  } catch (err) {
    window.alert(`Kunde inte ta bort: ${err.message}`);
  }
}

function reload(root, params) {
  root.replaceChildren();
  renderEnheter(root, params);
}
