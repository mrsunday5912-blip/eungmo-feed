import { eventExpired, eventIdentity, isInstagramPostUrl, validateCatalog } from './validate.mjs';
import { isLegacyCompatibleEvent } from './catalog-policy.mjs';

export const CATALOG_FILES = ['catalog.json', 'catalog-v2.json', 'catalog-v3.json', 'catalog-v4.json', 'catalog-v5.json'];

export function eventLayer(event) {
  return event.source === 'sns' ? 3 : isInstagramPostUrl(event.referenceUrl) ? 2 : event.source === 'company' ? 1 : 0;
}

export function deadlineOrder(a, b) {
  const left = (a.deadline ?? '9999-12-31') + 'T' + (a.deadlineTime ?? '23:59');
  const right = (b.deadline ?? '9999-12-31') + 'T' + (b.deadlineTime ?? '23:59');
  return left < right ? -1 : left > right ? 1 : a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
}

function duplicateKeys(event) {
  const normalize = value => value.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '');
  const title = normalize(event.title).replace(/이벤트|행사|참여|년/gu, '');
  const urls = [event.referenceUrl, event.entryUrl].filter(Boolean).map(value => {
    const url = new URL(value);
    url.hash = '';
    for (const key of [...url.searchParams.keys()]) if (/^(utm_|fbclid$|gclid$|igsh|si$)/i.test(key)) url.searchParams.delete(key);
    url.searchParams.sort();
    return ['url:' + url.href, event.deadline ?? '', normalize(event.organizer), title].join('|');
  });
  return ['id:' + event.id, 'identity:' + eventIdentity(event), ...urls];
}

function deduplicate(events, previous) {
  const known = new Set(previous?.events.map(event => event.id));
  const completeness = event => Object.values(event).filter(value => value !== null && value !== '').length;
  const ordered = events.map((event, index) => ({ event, index })).sort((a, b) =>
    Number(known.has(b.event.id)) - Number(known.has(a.event.id)) || completeness(b.event) - completeness(a.event) || a.index - b.index);
  const seen = new Map();
  const groups = [];
  for (const { event } of ordered) {
    const keys = duplicateKeys(event);
    const matches = new Set(keys.map(key => seen.get(key)).filter(Boolean));
    const group = [...matches].reduce((best, match) => !best || match.rank < best.rank ? match : best, null)
      ?? { event, rank: groups.length, keys: new Set(), removed: false };
    if (!matches.size) groups.push(group);
    for (const match of matches) {
      if (match === group) continue;
      match.removed = true;
      for (const key of match.keys) { group.keys.add(key); seen.set(key, group); }
    }
    for (const key of keys) { group.keys.add(key); seen.set(key, group); }
  }
  return groups.filter(group => !group.removed).map(group => group.event);
}

function socialFor(rows, events) {
  const posts = new Set(events.filter(event => eventLayer(event) === 2).map(event => event.referenceUrl));
  return rows.map(row => ({ ...row, postUrls: row.postUrls.filter(post => posts.has(post)) })).filter(row => row.postUrls.length);
}

export function buildCatalogs(input, { now = Date.now(), previous = null } = {}) {
  if (input?.format !== 'eungmo-toss-v5' || !Array.isArray(input.events)) throw new Error('승인된 eungmo-toss-v5 전체 카탈로그가 필요합니다.');
  const active = input.events.filter(event => !eventExpired(event, now));
  const unique = deduplicate(active, previous);
  const grouped = [...unique].sort((a, b) => eventLayer(a) - eventLayer(b) || deadlineOrder(a, b));
  const full = { ...input, officialSocial: socialFor(input.officialSocial, grouped), events: grouped };
  validateCatalog(full, previous, { schemaOnly: true });
  const compatible = grouped.filter(isLegacyCompatibleEvent);
  const selected = new Set([...compatible].sort(deadlineOrder).slice(0, 80).map(event => event.id));
  const legacy = grouped.filter(event => selected.has(event.id));
  const { companyHosts, officialSocial, ...base } = full;
  const v1 = { ...base, format: 'eungmo-toss-v1', events: legacy.filter(event => eventLayer(event) === 0)
    .map(({ source, ...event }) => event) };
  const v2 = { ...base, format: 'eungmo-toss-v2', companyHosts,
    events: legacy.filter(event => eventLayer(event) < 2) };
  const social = socialFor(officialSocial, legacy);
  const v3 = { ...v2, format: 'eungmo-toss-v3', officialSocial: social,
    events: legacy.filter(event => eventLayer(event) < 3) };
  const v4 = { ...v3, format: 'eungmo-toss-v4', events: legacy };
  const catalogs = [v1, v2, v3, v4, full];
  for (const catalog of catalogs) validateCatalog(catalog, null, { schemaOnly: true });
  return { catalogs, expired: input.events.length - active.length, duplicates: active.length - unique.length,
    legacyExcluded: grouped.length - compatible.length,
    waiting: Math.max(0, compatible.length - v4.events.length) };
}
