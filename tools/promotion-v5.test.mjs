import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';

const names = ['catalog.json', 'catalog-v2.json', 'catalog-v3.json', 'catalog-v4.json', 'catalog-v5.json'];
const row = index => ({ id: 'promotion-' + index, source: 'public', title: '승격 시험 ' + index,
  organizer: '예시 기관', prize: '상품권', startDate: '2026-11-01', deadline: '2099-12-01', deadlineTime: null,
  announcementDate: null, announcementMethod: '개별 안내', rules: '참여 후 추첨해요.',
  firstPublishedOn: '2026-11-30', verifiedAt: '2026-11-30', referenceUrl: 'https://example.go.kr/notice?id=' + index,
  announcementUrl: null, resultUrl: null, category: 'quiz' });

test('published v5 waiting rows promote without recapture across sync, validate, diff, snapshot and cycle integration', () => {
  const root = mkdtempSync(join(tmpdir(), 's986-promotion-'));
  const run = (...args) => spawnSync(args[0], args.slice(1), { cwd: root, encoding: 'utf8', windowsHide: true,
    env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' } });
  const pass = (...args) => {
    const result = run(...args);
    assert.equal(result.status, 0, args.join(' ') + '\n' + result.stdout + result.stderr);
    return result.stdout;
  };
  mkdirSync(join(root, 'tools'));
  mkdirSync(join(root, 'images'));
  for (const name of ['validate.mjs', 'catalog-policy.mjs', 'catalog-v5.mjs', 'sync-v5.mjs', 'diff.mjs', 'snapshot.mjs',
    'cycle_publish.py', 'cycle_evidence.py', 'cycle_verify.py', 'ledger.py']) {
    copyFileSync(fileURLToPath(new URL(name, import.meta.url)), join(root, 'tools', name));
  }
  const sourceRoot = join(root, 'original-sources');
  mkdirSync(sourceRoot);
  const stamp = '20261130-1800';
  const captured = (event, body, suffix = '', url = event.referenceUrl) => {
    mkdirSync(join(sourceRoot, event.id), { recursive: true });
    writeFileSync(join(sourceRoot, event.id, stamp + suffix + '.txt'),
      `URL: ${url}\nOpenedAt: 2026-11-30T18:00:00+09:00\nFinalURL: ${url}\n\n${body}`);
    writeFileSync(join(sourceRoot, event.id, stamp + suffix + '.png'), 'fixture');
  };
  const ordinary = { ...row(80), deadline: '2099-12-31', entryUrl: 'https://form.naver.com/response/AlreadyVerified' };
  const company = { ...row(81), source: 'company', organizer: '예시 기업', deadline: '2099-12-31',
    referenceUrl: 'https://brand.example.com/notice?id=81' };
  const account = 'https://www.instagram.com/example_agency/';
  const evidence = 'https://example.go.kr/social';
  const instagram = { ...row(82), deadline: '2099-12-31', referenceUrl: 'https://www.instagram.com/p/PromotionQuiz/' };
  const sns = { ...row(83), deadline: '2099-12-31', source: 'sns', category: 'event',
    referenceUrl: 'https://www.instagram.com/p/PromotionDraw/',
    image: { wide: 'images/promotion-83-wide.webp', square: 'images/promotion-83-square.webp', kind: 'ai', credit: 'AI 이미지' },
    sns: { platform: 'instagram', accountName: '예시 기관', accountUrl: account, evidenceKind: 'official-site',
      evidenceUrl: evidence, methods: ['comment'], commentTopic: '응원', winnerCount: 1 } };
  captured(ordinary, ordinary.entryUrl);
  captured(company, company.rules);
  captured(instagram, '게시 계정: ' + account + '\n퀴즈 원문');
  captured(instagram, account, '-official-social', evidence);
  captured(sns, '게시 계정: ' + account + '\n댓글 참여 후 추첨해요.');
  captured(sns, '공식 연결 계정: ' + account, '-official-social', evidence);
  for (const path of Object.values(sns.image).filter(value => value.startsWith('images/'))) writeFileSync(join(root, path), 'fixture');
  const initial = { format: 'eungmo-toss-v5', review: 'ai-double-checked', updatedAt: '2026-12-01T10:00:00+09:00',
    officialHosts: ['example.go.kr'], companyHosts: { '예시 기업': ['brand.example.com'] },
    officialSocial: [{ organizer: instagram.organizer, platform: 'instagram', accountUrl: account,
      evidenceUrl: evidence, postUrls: [instagram.referenceUrl] }],
    events: [...Array.from({ length: 80 }, (_, index) => row(index)), ordinary, company, instagram, sns] };
  writeFileSync(join(root, 'approved.json'), JSON.stringify(initial));
  writeFileSync(join(root, 'feed-settings.json'), '{"company":true}\n');
  pass('git', 'init', '--quiet');
  pass(process.execPath, 'tools/sync-v5.mjs', '--sources', sourceRoot, stamp, 'approved.json');
  assert.deepEqual(names.map(name => JSON.parse(readFileSync(join(root, name))).events.length), [80, 80, 80, 80, 84]);
  const previousRaw = readFileSync(join(root, 'catalog.json'));
  const previous = Object.fromEntries(['public', 'company', 'instagram', 'sns', 'full'].map((group, index) =>
    [group, JSON.parse(readFileSync(join(root, names[index])))]));
  writeFileSync(join(root, 'baseline.json'), JSON.stringify(previous));
  pass('git', 'add', '--', ...names, 'feed-settings.json', 'images');
  pass('git', '-c', 'user.name=S986 test', '-c', 'user.email=s986@example.invalid', 'commit', '--quiet', '-m', 'publish verified v5 waiting pool');
  const next = { ...initial, events: initial.events.filter(event => !['promotion-0', 'promotion-1', 'promotion-2', 'promotion-3'].includes(event.id)) };
  writeFileSync(join(root, 'approved-next.json'), JSON.stringify(next));
  const emptyRoot = join(root, 'new-cycle-sources');
  mkdirSync(emptyRoot);
  const newSources = ['--sources', emptyRoot, '20261201-1000'];
  pass(process.execPath, 'tools/sync-v5.mjs', ...newSources, 'approved-next.json');
  assert.deepEqual(names.map(name => JSON.parse(readFileSync(join(root, name))).events.length), [77, 78, 79, 80, 80]);
  for (const version of [[], ['--v2'], ['--v3'], ['--v4'], ['--v5']]) {
    pass(process.execPath, 'tools/validate.mjs', ...version, ...newSources);
    pass(process.execPath, 'tools/validate.mjs', '--cycle-draft', ...version, ...newSources);
  }
  const difference = pass(process.execPath, 'tools/diff.mjs', ...newSources);
  assert.match(difference, /신규 1/);
  assert.match(difference, /promotion-80/);
  pass(process.execPath, 'tools/diff.mjs', '--v2', ...newSources);
  pass(process.execPath, 'tools/snapshot.mjs', ...newSources);
  const snapshot = readdirSync(join(root, 'history')).find(name => name.endsWith('.json'));
  assert.ok(readFileSync(join(root, 'history', snapshot)).equals(previousRaw));
  pass(process.execPath, 'tools/sync-v5.mjs', '--check', ...newSources);
  pass('python', '-B', '-X', 'utf8', '-c',
    'import json,sys;from pathlib import Path;sys.path.insert(0,"tools");from cycle_publish import configs,validate_drafts,integrate;r=Path.cwd();a=r/"audit";a.mkdir();b=json.loads((r/"baseline.json").read_text());d=configs(r);o=["--sources",str(r/"new-cycle-sources"),"20261201-1000"];validate_drafts(r,a,d,o);integrate(r,a,b,d,o,True);print("cycle validate_drafts + integrate passed")');
  const beforeFailures = names.map(name => readFileSync(join(root, name)));
  for (const target of [ordinary, company, instagram, sns]) {
    const changed = { ...next, events: next.events.map(event => event.id === target.id ? { ...event,
      ...(target.id === ordinary.id ? { entryUrl: ordinary.entryUrl + 'Changed' } : { rules: '바뀐 원문을 다시 확인해요.' }) } : event) };
    writeFileSync(join(root, 'changed.json'), JSON.stringify(changed));
    const rejected = run(process.execPath, 'tools/sync-v5.mjs', ...newSources, 'changed.json');
    assert.equal(rejected.status, 1, target.id + ': changed events still need evidence');
  }
  const added = { ...row(90), deadline: '2099-12-31', entryUrl: 'https://form.naver.com/response/NewUnverified' };
  writeFileSync(join(root, 'changed.json'), JSON.stringify({ ...next, events: [...next.events, added] }));
  assert.equal(run(process.execPath, 'tools/sync-v5.mjs', ...newSources, 'changed.json').status, 1);
  writeFileSync(join(root, 'changed.json'), JSON.stringify({ ...next, events: next.events.map(event => event.id === ordinary.id ? { ...event, id: 'replacement-id' } : event) }));
  assert.equal(run(process.execPath, 'tools/sync-v5.mjs', ...newSources, 'changed.json').status, 1);
  for (const [index, name] of names.entries()) assert.ok(readFileSync(join(root, name)).equals(beforeFailures[index]));
  pass('git', 'add', '--', ...names, 'history');
  pass('git', '-c', 'user.name=S986 test', '-c', 'user.email=s986@example.invalid', 'commit', '--quiet', '-m', 'promote existing waiting rows without recapture');
  console.log('Promotion fixture: ' + root + ' · two commits · four source kinds · all CLI and cycle paths · changed/new/ID replacement rejected');
});
