// views/medlemmar.js — medlemmar: tabell + CRUD + rättighet (medlem↔lägenhet).
import { el, errorBox, skeletonList, emptyState, openDrawer, field, formDataJson, toast,
  fmtDate, fmtNum } from '../ui.js';
import { api, list } from '../api.js';

export async function renderMedlemmar(root, params) {
  const card = el('div', { class: 'card' },
    el('div', { class: 'card-header' },
      el('div', {},
        el('h1', { text: 'Medlemmar' }),
        el('p', { class: 'sub', text: 'Ägare kopplade till lägenheter via rättighet. Inga personnummer registreras.' })),
      el('div', { class: 'actions' },
        el('button', { class: 'btn btn-primary', type: 'button', text: 'Ny medlem', onclick: () => openMemberForm(null, root, params) }))),
    el('div', { id: 'mem-body' }, skeletonList(8)));
  root.append(card);

  let members;
  try {
    members = await list('/members');
  } catch (err) {
    card.querySelector('#mem-body').replaceChildren(errorBox(err.message, () => reload(root, params)));
    return;
  }

  const body = card.querySelector('#mem-body');
  if (!members.length) {
    body.replaceChildren(emptyState({
      title: 'Inga medlemmar',
      desc: 'Lägg till föreningens medlemmar och koppla dem till lägenheter.',
      ctaLabel: 'Ny medlem',
      onCta: () => openMemberForm(null, root, params),
    }));
    return;
  }

  body.replaceChildren(el('div', { class: 'table-wrapper' },
    el('table', {},
      el('caption', { class: 'visually-hidden', text: 'Föreningens medlemmar' }),
      el('thead', {}, el('tr', {},
        el('th', { scope: 'col', text: 'Namn' }),
        el('th', { scope: 'col', text: 'Lägenheter' }),
        el('th', { scope: 'col', text: 'Telefon' }),
        el('th', { scope: 'col', text: 'E-post' }),
        el('th', { scope: 'col', text: 'Inflyttad' }),
        el('th', { scope: 'col', class: 'num', text: 'Åtgärder' }))),
      el('tbody', {}, ...members.map((m) => el('tr', {},
        el('th', { scope: 'row', text: `${m.fornamn} ${m.efternamn}` }),
        el('td', { text: (m.units || []).join(', ') || '—' }),
        el('td', { text: m.telefon || '—' }),
        el('td', {}, m.epost
          ? el('a', { href: `mailto:${m.epost}`, text: m.epost })
          : el('span', { class: 'muted', text: '—' })),
        el('td', { text: fmtDate(m.inflyttad_date) }),
        el('td', { class: 'num' }, el('div', { class: 'row-actions' },
          el('button', { class: 'icon-btn', type: 'button', 'aria-label': `Redigera medlem ${m.fornamn} ${m.efternamn}`,
            text: '✎', onclick: () => openMemberForm(m, root, params) }),
          el('button', { class: 'icon-btn danger', type: 'button', 'aria-label': `Ta bort medlem ${m.fornamn} ${m.efternamn}`,
            text: '🗑', onclick: () => deleteMember(m, root, params) })))))),
    ),
    el('p', { class: 'small muted', text: `Totalt ${fmtNum(members.length)} medlemmar.` })));
}

function openMemberForm(member, root, params) {
  const m = member || {};
  const form = el('form', { class: 'stack', novalidate: true },
    el('div', { class: 'form-grid' },
      field({ name: 'fornamn', label: 'Förnamn', value: m.fornamn || '', required: true }),
      field({ name: 'efternamn', label: 'Efternamn', value: m.efternamn || '', required: true }),
      field({ name: 'telefon', label: 'Telefon', type: 'tel', value: m.telefon || '' }),
      field({ name: 'epost', label: 'E-post', type: 'email', value: m.epost || '' }),
      field({ name: 'inflyttad_date', label: 'Inflyttningsdatum', type: 'date',
        value: m.inflyttad_date || '', required: true })),
    el('div', { id: 'mem-form-err' }),
    el('div', { class: 'form-actions' },
      el('button', { class: 'btn', type: 'button', text: 'Avbryt', onclick: () => drawer.close() }),
      el('button', { class: 'btn btn-primary', type: 'submit', text: 'Spara' })));

  const drawer = openDrawer(member ? `Redigera medlem ${member.fornamn} ${member.efternamn}` : 'Ny medlem', form);
  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const errBox = form.querySelector('#mem-form-err');
    errBox.replaceChildren();
    try {
      const data = formDataJson(form);
      if (member) await api(`/members/${member.id}`, { method: 'PUT', body: data });
      else await api('/members', { method: 'POST', body: data });
      toast(member ? 'Medlemmen uppdaterad.' : 'Medlem tillagd.');
      if (!member) { drawer.close(); reload(root, params); return; }
      // befintlig: uppdatera även rättighetslistan i panelen
      errBox.replaceChildren(el('p', { class: 'small muted', text: 'Sparad.' }));
      reload(root, params);
    } catch (err) {
      errBox.replaceChildren(errorBox(err.message));
    }
  });

  if (member) form.append(rightsSection(member, root, params));
}

// Rättighet: koppling medlem ↔ lägenhet med giltighetstid.
function rightsSection(member, root, params) {
  const wrap = el('section', { class: 'stack' },
    el('h3', { class: 'section-title', text: 'Rättigheter (lägenheter)' }),
    el('div', { id: 'rights-list' }, el('p', { class: 'muted', text: 'Laddar…' })));

  async function refresh() {
    try {
      const [rights, units] = await Promise.all([list('/rights'), list('/units')]);
      const unitLabel = new Map(units.map((u) => [u.id, u.beteckning]));
      const mine = rights.filter((r) => r.member_id === member.id);
      const listBox = wrap.querySelector('#rights-list');
      if (!mine.length) {
        listBox.replaceChildren(el('p', { class: 'muted small', text: 'Ingen lägenhet kopplad än.' }));
      } else {
        listBox.replaceChildren(...mine.map((r) => el('p', { style: 'display:flex;gap:var(--space-3);align-items:center;justify-content:space-between;flex-wrap:wrap' },
          el('span', { text: `Lägenhet ${unitLabel.get(r.unit_id) ?? '?'} · ${fmtDate(r.fr_o_t)} – ${r.t_o_m ? fmtDate(r.t_o_m) : 'gällande'}` }),
          el('button', { class: 'icon-btn danger', type: 'button', 'aria-label': `Ta bort rättighet till lägenhet ${unitLabel.get(r.unit_id) ?? '?'}`,
            text: '🗑', onclick: async () => {
              if (!window.confirm(`Ta bort rättigheten för ${member.fornamn} ${member.efternamn}?`)) return;
              try {
                await api(`/rights/${r.id}`, { method: 'DELETE' });
                toast('Rättighet borttagen.');
                refresh();
                reload(root, params);
              } catch (err) {
                window.alert(`Kunde inte ta bort: ${err.message}`);
              }
            } }))));
      }
      listBox.append(el('button', { class: 'btn small', type: 'button', text: 'Koppla lägenhet',
        onclick: () => openRightForm(member, units, refresh, root, params) }));
    } catch (err) {
      wrap.querySelector('#rights-list').replaceChildren(errorBox(err.message, refresh));
    }
  }

  refresh();
  return wrap;
}

async function openRightForm(member, units, afterSave, root, params) {
  const form = el('form', { class: 'stack', novalidate: true },
    el('div', { class: 'form-grid' },
      field({ name: 'unit_id', label: 'Lägenhet', type: 'select', required: true,
        options: [...units]
          .sort((a, b) => String(a.beteckning).localeCompare(String(b.beteckning), 'sv', { numeric: true }))
          .map((u) => ({ value: String(u.id), label: u.beteckning })) }),
      field({ name: 'fr_o_t', label: 'Fr.o.m. (datum)', type: 'date', required: true,
        value: new Date().toISOString().slice(0, 10) }),
      field({ name: 't_o_m', label: 'T.o.m. (tom = gällande)', type: 'date' })),
    el('div', { id: 'right-form-err' }),
    el('div', { class: 'form-actions' },
      el('button', { class: 'btn', type: 'button', text: 'Avbryt', onclick: () => drawer.close() }),
      el('button', { class: 'btn btn-primary', type: 'submit', text: 'Spara rättighet' })));

  const drawer = openDrawer(`Koppla lägenhet — ${member.fornamn} ${member.efternamn}`, form);
  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const errBox = form.querySelector('#right-form-err');
    errBox.replaceChildren();
    try {
      const data = formDataJson(form);
      data.unit_id = Number(data.unit_id);
      data.member_id = member.id;
      await api('/rights', { method: 'POST', body: data });
      drawer.close();
      toast('Rättighet sparad.');
      afterSave();
      if (root) reload(root, params);
    } catch (err) {
      errBox.replaceChildren(errorBox(err.message));
    }
  });
}

async function deleteMember(member, root, params) {
  if (!window.confirm(`Ta bort ${member.fornamn} ${member.efternamn}? Rättigheter måste först tas bort.`)) return;
  try {
    await api(`/members/${member.id}`, { method: 'DELETE' });
    toast('Medlemmen borttagen.');
    reload(root, params);
  } catch (err) {
    window.alert(`Kunde inte ta bort: ${err.message}`);
  }
}

function reload(root, params) {
  root.replaceChildren();
  renderMedlemmar(root, params);
}
