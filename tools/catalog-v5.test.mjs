import assert from 'node:assert/strict';
import { copyFileSync, mkdtempSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';
import { buildCatalogs, CATALOG_FILES } from './catalog-v5.mjs';
import { CATALOG_MAX_BYTES, checkV4Base, readCatalog, takeSourceArgs, validateCatalog } from './validate.mjs';

const now = Date.parse('2026-12-01T10:00:00+09:00');
const event = index => ({
  id: 'event-' + index, source: 'public', title: '행사 ' + index, organizer: '예시 기관', prize: '상품권',
  startDate: '2026-11-01', deadline: '2026-12-31', deadlineTime: null,
  announcementDate: null, announcementMethod: '개별 안내', rules: '퀴즈 참여 후 추첨해요.',
  firstPublishedOn: '2026-11-30', verifiedAt: '2026-11-30', referenceUrl: 'https://example.go.kr/notice?id=' + index,
  announcementUrl: null, resultUrl: null, category: 'quiz',
});
const full = events => ({ format: 'eungmo-toss-v5', review: 'ai-double-checked',
  updatedAt: '2026-12-01T10:00:00+09:00', officialHosts: ['example.go.kr'], companyHosts: {}, officialSocial: [], events });
const sns = index => ({ ...event(index), source: 'sns', category: 'event',
  referenceUrl: 'https://www.instagram.com/p/Post' + String(index).padStart(6, '0') + '/',
  image: { wide: `images/event-${index}-wide.webp`, square: `images/event-${index}-square.webp`, kind: 'ai', credit: 'AI 이미지' },
  sns: { platform: 'instagram', accountName: '예시 기관', accountUrl: 'https://www.instagram.com/example_agency/',
    evidenceKind: 'official-site', evidenceUrl: 'https://example.go.kr/social', methods: ['comment'], commentTopic: '응원', winnerCount: 1 } });
const options = { schemaOnly: true, now };

test('80 stays 80; 81 selects the nearest 80 for every legacy version and keeps all in v5', () => {
  const eighty = full(Array.from({ length: 80 }, (_, index) => event(index)));
  assert.deepEqual(buildCatalogs(eighty, { now }).catalogs.map(catalog => catalog.events.length), [80, 80, 80, 80, 80]);
  const late = { ...event(80), deadline: '2026-12-30', deadlineTime: '12:00' };
  const result = buildCatalogs(full([...eighty.events, late]), { now });
  assert.deepEqual(result.catalogs.map(catalog => catalog.events.length), [80, 80, 80, 80, 81]);
  assert.equal(result.waiting, 1);
  assert.equal(result.catalogs[3].events[0].id, late.id);
  assert.equal(result.catalogs[4].events.length, 81);
  checkV4Base(result.catalogs[3], result.catalogs[2]);
});

test('the total v4 cap includes ordinary and SNS rows and cannot be bypassed through options', () => {
  const mixed = full([...Array.from({ length: 80 }, (_, index) => event(index)), sns(80)]);
  validateCatalog(mixed, null, options);
  assert.throws(() => validateCatalog({ ...mixed, format: 'eungmo-toss-v4' }, null,
    { ...options, maxEvents: 5000, limit: 5000, v5: true }), /최대 80건/);
  for (const catalog of buildCatalogs(mixed, { now }).catalogs.slice(0, 4)) {
    assert.ok(catalog.events.length <= 80);
    validateCatalog(catalog, null, options);
    assert.throws(() => validateCatalog({ ...catalog, events: Array.from({ length: 81 }, (_, index) =>
      catalog.format === 'eungmo-toss-v1' ? (({ source, ...row }) => row)(event(index)) : event(index)) }, null,
    { ...options, maxEvents: 5000 }), /최대 80건/);
  }
});

test('v5 accepts 5000 ordinary rows and 5000 SNS rows but rejects 5001', () => {
  for (const row of [event, sns]) {
    const draft = full(Array.from({ length: 5000 }, (_, index) => row(index)));
    validateCatalog(draft, null, options);
    assert.throws(() => validateCatalog({ ...draft, events: [...draft.events, row(5000)] }, null, options), /최대 5000건/);
  }
});

test('v5 enforces the UTF-8 10MiB cap in memory and on exact input file bytes', () => {
  const oversized = full(Array.from({ length: 1100 }, (_, index) => ({ ...event(index),
    rules: '가'.repeat(1800), prize: '나'.repeat(1800) })));
  assert.throws(() => validateCatalog(oversized, null, options), /10MiB/);
  const root = mkdtempSync(join(tmpdir(), 's986-bytes-'));
  const path = join(root, 'catalog-v5.json');
  const json = JSON.stringify(full([]));
  writeFileSync(path, json + ' '.repeat(CATALOG_MAX_BYTES - Buffer.byteLength(json)));
  assert.equal(readCatalog(path).events.length, 0);
  writeFileSync(path, json + ' '.repeat(CATALOG_MAX_BYTES + 1 - Buffer.byteLength(json)));
  assert.throws(() => readCatalog(path), /10MiB/);
});

test('all versions exclude expired ordinary and SNS rows at the exact last millisecond of the deadline minute', () => {
  const rows = [{ ...event(0), deadline: '2026-11-30' }, { ...sns(1), deadline: '2026-12-01', deadlineTime: '09:59' },
    { ...event(2), deadline: '2026-12-01', deadlineTime: '10:00' },
    { ...event(3), deadline: '2026-12-01' }, { ...event(4), deadline: null }];
  const result = buildCatalogs(full(rows), { now });
  assert.equal(result.expired, 2);
  for (const catalog of result.catalogs) assert.deepEqual(catalog.events.map(row => row.id), ['event-2', 'event-3', 'event-4']);
  assert.ok(buildCatalogs(full(rows), { now: Date.parse('2026-12-01T10:00:59.999+09:00') }).catalogs[4].events.some(row => row.id === 'event-2'));
  assert.ok(!buildCatalogs(full(rows), { now: Date.parse('2026-12-01T10:01:00+09:00') }).catalogs[4].events.some(row => row.id === 'event-2'));
  assert.throws(() => validateCatalog(full([rows[0]]), null, { now }), /마감이 지난/);
});

test('duplicate identities and canonical notice or entry links collapse before selection, preserving published IDs', () => {
  const first = event(0);
  const copy = { ...first, id: 'new-copy', image: { wide: 'images/new-copy-wide.webp', square: 'images/new-copy-square.webp', kind: 'ai', credit: 'AI 이미지' } };
  const sameNotice = { ...event(2), title: first.title + ' 이벤트', referenceUrl: first.referenceUrl + '&utm_source=duplicate' };
  const transitive = { ...event(3), title: first.title + ' 참여', entryUrl: 'https://example.go.kr/entry?id=shared' };
  const linked = { ...event(4), title: first.title + ' 행사', referenceUrl: sameNotice.referenceUrl, entryUrl: transitive.entryUrl };
  const result = buildCatalogs(full([copy, sameNotice, first, transitive, linked]), { now, previous: full([first]) });
  assert.equal(result.duplicates, 4);
  assert.deepEqual(result.catalogs[4].events.map(row => row.id), [first.id]);
});

test('a three-row bridge matching the published URL last preserves the published ID and first date', () => {
  const published = { ...event(0), title: '중복 연결 퀴즈', firstPublishedOn: '2026-11-29' };
  const alternate = { ...event(1), title: published.title + ' 이벤트', entryUrl: 'https://example.go.kr/entry?id=alternate' };
  const bridge = { ...event(2), title: published.title + ' 참여', referenceUrl: alternate.referenceUrl,
    entryUrl: published.referenceUrl };
  const result = buildCatalogs(full([alternate, bridge, published]), { now, previous: full([published]) });
  assert.equal(result.duplicates, 2);
  for (const catalog of result.catalogs) {
    assert.equal(catalog.events[0].id, published.id);
    assert.equal(catalog.events[0].firstPublishedOn, published.firstPublishedOn);
  }
});

test('transitive merges preserve completeness priority and original input order when completeness ties', () => {
  for (const richer of [false, true]) {
    const preferred = { ...event(0), title: '중복 연결 퀴즈', entryUrl: 'https://example.go.kr/entry?id=preferred',
      ...(richer ? { image: { wide: 'images/event-0-wide.webp', square: 'images/event-0-square.webp', kind: 'ai', credit: 'AI 이미지' } } : {}) };
    const alternate = { ...event(1), title: preferred.title + ' 이벤트', entryUrl: 'https://example.go.kr/entry?id=alternate' };
    const bridge = { ...event(2), title: preferred.title + ' 참여', referenceUrl: alternate.referenceUrl,
      entryUrl: preferred.referenceUrl };
    const rows = richer ? [alternate, bridge, preferred] : [preferred, alternate, bridge];
    const result = buildCatalogs(full(rows), { now });
    assert.equal(result.duplicates, 2);
    assert.deepEqual(result.catalogs[4].events, [preferred]);
  }
});

test('a shared PDF or entry page preserves distinct quiz and survey opportunities', () => {
  const referenceUrl = 'https://example.go.kr/board/file/down.do?fid=33319749';
  const entryUrl = 'https://example.go.kr/entry';
  const quiz = { ...event(0), title: '2026년 예산춘추 독자 퀴즈', referenceUrl, entryUrl, category: 'quiz' };
  const survey = { ...event(1), title: '2026 예산춘추 독자 만족도 조사', referenceUrl: referenceUrl + '#page125', entryUrl, category: 'survey' };
  const result = buildCatalogs(full([quiz, survey]), { now });
  assert.equal(result.duplicates, 0);
  assert.equal(result.catalogs[4].events.length, 2);
});

test('distinct published IDs sharing an exact PDF URL survive review while replacement IDs remain rejected', () => {
  const referenceUrl = 'https://example.go.kr/board/file/down.do?fid=33319749';
  const quiz = { ...event(0), title: '2026년 예산춘추 독자 퀴즈', referenceUrl, category: 'quiz' };
  const survey = { ...event(1), title: '2026 예산춘추 독자 만족도 조사', referenceUrl, category: 'survey' };
  const previous = full([quiz, survey]);
  validateCatalog(previous, previous, options);
  assert.throws(() => validateCatalog(full([{ ...quiz, id: 'replacement-id' }, survey]), previous, options), /기존 행사 ID/);
  assert.throws(() => validateCatalog(full([{ ...quiz, id: 'replacement-id', title: '새 제목으로 바꾼 퀴즈' }, survey]), previous, options), /기존 행사 ID/);
});

test('v5 keeps URL, privacy, image, company, social and identity/date validation', () => {
  for (const override of [{ entryUrl: 'http://example.go.kr/entry' }, { title: '연락 test@example.org' },
    { category: 'contest' }, { image: { wide: 'other.webp' } }, { source: 'company' }]) {
    assert.throws(() => validateCatalog(full([{ ...event(0), ...override }]), null, options));
  }
  const prior = full([event(0)]);
  assert.throws(() => validateCatalog(full([{ ...event(0), firstPublishedOn: '2026-12-01' }]), prior, options), /최초 게시일/);
  assert.throws(() => validateCatalog(full([{ ...sns(0), sns: { ...sns(0).sns, platform: 'other' } }]), null, options), /sns.platform/);
});

test('ordinary events beyond the legacy 80 need original evidence and map entries preserve each capture date', () => {
  const rows = Array.from({ length: 81 }, (_, index) => event(index));
  rows[80].entryUrl = 'https://form.naver.com/response/Verified';
  const result = buildCatalogs(full(rows), { now });
  assert.throws(() => validateCatalog(result.catalogs[4], null, { now }), /entryUrl/);
  const root = mkdtempSync(join(tmpdir(), 's986-sources-'));
  mkdirSync(join(root, rows[80].id));
  const stamp = '20261130-1800';
  writeFileSync(join(root, rows[80].id, stamp + '.txt'),
    `URL: ${rows[80].referenceUrl}\nOpenedAt: 2026-11-30T18:00:00+09:00\nFinalURL: ${rows[80].referenceUrl}\n\n${rows[80].entryUrl}`);
  const file = join(root, 'map.json');
  writeFileSync(file, JSON.stringify({ [rows[80].id]: { root, stamp } }));
  const args = ['--sources-map', file];
  const sources = takeSourceArgs(args);
  assert.deepEqual(args, []);
  assert.equal(sources.byId[rows[80].id].date, '2026-11-30');
  validateCatalog(result.catalogs[4], null, { sources, now });
});

test('the unified CLI validates every catalog before writing and commits can include all five files together', () => {
  const root = mkdtempSync(join(tmpdir(), 's986-cli-'));
  const command = (...args) => spawnSync(args[0], args.slice(1), { cwd: root, encoding: 'utf8', windowsHide: true });
  mkdirSync(join(root, 'tools'));
  for (const name of ['validate.mjs', 'catalog-policy.mjs', 'catalog-v5.mjs', 'sync-v5.mjs']) {
    copyFileSync(fileURLToPath(new URL(name, import.meta.url)), join(root, 'tools', name));
  }
  writeFileSync(join(root, 'feed-settings.json'), JSON.stringify({ company: true }));
  const rows = Array.from({ length: 80 }, (_, index) => ({ ...event(index), deadline: '2099-12-31' }));
  const initial = buildCatalogs(full(rows), { now }).catalogs;
  for (const [index, catalog] of initial.entries()) writeFileSync(join(root, CATALOG_FILES[index]), JSON.stringify(catalog, null, 2) + '\n');
  assert.equal(command('git', 'init', '--quiet').status, 0);
  assert.equal(command('git', 'add', '.').status, 0);
  assert.equal(command('git', '-c', 'user.name=S986 test', '-c', 'user.email=s986@example.invalid', 'commit', '--quiet', '-m', 'baseline').status, 0);
  const before = CATALOG_FILES.map(name => readFileSync(join(root, name)));
  const candidate = join(root, 'approved.json');
  const last = { ...event(80), deadline: '2099-12-31', entryUrl: 'https://form.naver.com/response/NeedsOriginal' };
  writeFileSync(candidate, JSON.stringify(full([...rows, last])));
  const failed = command(process.execPath, 'tools/sync-v5.mjs', candidate);
  assert.equal(failed.status, 1);
  assert.match(failed.stderr, /entryUrl/);
  for (const [index, name] of CATALOG_FILES.entries()) assert.ok(readFileSync(join(root, name)).equals(before[index]));
  writeFileSync(candidate, JSON.stringify(full([...rows, { ...last, entryUrl: null }])));
  const succeeded = command(process.execPath, 'tools/sync-v5.mjs', candidate);
  assert.equal(succeeded.status, 0, succeeded.stderr);
  assert.match(succeeded.stdout, /대기 1건/);
  assert.deepEqual(CATALOG_FILES.map(name => readCatalog(join(root, name)).events.length), [80, 80, 80, 80, 81]);
  assert.equal(command(process.execPath, 'tools/sync-v5.mjs', '--check').status, 0);
});

test('check accepts CRLF in all five files while rejecting changed values, invalid UTF-8 and BOM', () => {
  const root = mkdtempSync(join(tmpdir(), 's986-crlf-'));
  const command = (...args) => spawnSync(args[0], args.slice(1), { cwd: root, encoding: 'utf8', windowsHide: true });
  mkdirSync(join(root, 'tools'));
  for (const name of ['validate.mjs', 'catalog-policy.mjs', 'catalog-v5.mjs', 'sync-v5.mjs']) {
    copyFileSync(fileURLToPath(new URL(name, import.meta.url)), join(root, 'tools', name));
  }
  writeFileSync(join(root, 'feed-settings.json'), JSON.stringify({ company: true }));
  const rules = '참여 안내의 \\r\\n 문자를 그대로 유지해요.';
  const catalogs = buildCatalogs(full([{ ...event(0), deadline: '2099-12-31', rules }]), { now }).catalogs;
  for (const [index, catalog] of catalogs.entries()) writeFileSync(join(root, CATALOG_FILES[index]), JSON.stringify(catalog, null, 2) + '\n');
  assert.equal(command('git', 'init', '--quiet').status, 0);
  assert.equal(command('git', 'add', '.').status, 0);
  assert.equal(command('git', '-c', 'user.name=S986 test', '-c', 'user.email=s986@example.invalid', 'commit', '--quiet', '-m', 'LF baseline').status, 0);
  const crlf = CATALOG_FILES.map(name => Buffer.from(readFileSync(join(root, name), 'utf8').replace(/\n/g, '\r\n')));
  for (const [index, name] of CATALOG_FILES.entries()) writeFileSync(join(root, name), crlf[index]);
  const accepted = command(process.execPath, 'tools/sync-v5.mjs', '--check');
  assert.equal(accepted.status, 0, accepted.stderr);
  for (const [index, name] of CATALOG_FILES.entries()) {
    assert.ok(readFileSync(join(root, name)).equals(crlf[index]));
    assert.equal(readCatalog(join(root, name)).events[0].rules, rules);
  }
  const target = join(root, CATALOG_FILES[0]);
  const changed = JSON.parse(crlf[0].toString('utf8'));
  changed.events[0].rules += ' 실제 값 변경';
  writeFileSync(target, JSON.stringify(changed, null, 2).replace(/\n/g, '\r\n') + '\r\n');
  assert.equal(command(process.execPath, 'tools/sync-v5.mjs', '--check').status, 1);
  writeFileSync(target, Buffer.concat([crlf[0], Buffer.from([0xff])]));
  assert.equal(command(process.execPath, 'tools/sync-v5.mjs', '--check').status, 1);
  writeFileSync(target, Buffer.concat([Buffer.from([0xef, 0xbb, 0xbf]), crlf[0]]));
  assert.equal(command(process.execPath, 'tools/sync-v5.mjs', '--check').status, 1);
  writeFileSync(target, crlf[0].toString('utf8').replace(/\r\n/g, '\r'));
  assert.equal(command(process.execPath, 'tools/sync-v5.mjs', '--check').status, 1);
});
