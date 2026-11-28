// years.js — ONE source for "which years actually exist in the data".
// Union of bokslut years and transaction years; cached per session, invalidated when
// a mutation may have introduced a new year (tx create, bulk-avgift, CSV import).
// Every year selector (global bokslutsår, Ekonomi filter, Årsredovisning) reads this —
// no invented placeholder years (DA F8 / QA, brief item 6).
import { api } from './api.js';

let cache = null;
const listeners = new Set();

export async function yearsPresent() {
  if (cache) return cache;
  const years = new Set();
  try {
    for (const row of (await api('/bokslut'))?.items || []) {
      const ar = Number(row?.ar);
      if (Number.isFinite(ar)) years.add(ar);
    }
  } catch { /* servern svarar inte — tom lista hanteras av anroparen */ }
  try {
    for (const t of (await api('/transactions'))?.items || []) {
      const ar = Number(String(t?.datum ?? '').slice(0, 4));
      if (Number.isFinite(ar)) years.add(ar);
    }
  } catch { /* se ovan */ }
  cache = [...years].sort((a, b) => b - a);
  return cache;
}

export function invalidateYears() {
  cache = null;
  for (const fn of listeners) fn();
}

export function onYearsChanged(fn) {
  listeners.add(fn);
}
