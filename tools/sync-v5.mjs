import { randomUUID } from 'node:crypto';
import { readFileSync, renameSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { buildCatalogs, CATALOG_FILES } from './catalog-v5.mjs';
import { checkSnsAssets, checkV4Base, readCandidate, readCatalog, readPrevious, repoRoot,
  runCli, takeSourceArgs, validateCatalog, validationBaseline } from './validate.mjs';

if (process.argv[1] && fileURLToPath(import.meta.url) === resolve(process.argv[1])) runCli(() => {
  const args = process.argv.slice(2);
  const check = args[0] === '--check';
  if (check) args.shift();
  const sources = takeSourceArgs(args);
  if (args.length > 1 || args[0]?.startsWith('-') || (!check && args.length !== 1)) {
    throw new Error('사용법: node tools/sync-v5.mjs [--check] [--sources 원문폴더 YYYYMMDD-HHmm|--sources-map 원문대응.json] <승인 전체-v5.json>');
  }
  const input = readCandidate(args[0], 'v5');
  const previousFull = readPrevious('v5')?.catalog ?? readPrevious('v4')?.catalog;
  const { catalogs, expired, duplicates, waiting, legacyExcluded } = buildCatalogs(input, { previous: previousFull });
  if (!readCatalog(resolve(repoRoot, 'feed-settings.json')).company && catalogs[4].events.some(event => event.source === 'company')) {
    throw new Error('기업 행사 공개가 꺼져 있습니다. 승인 전체 목록에서 기업 행사를 빼세요.');
  }
  for (const [index, catalog] of catalogs.entries()) {
    const version = index === 0 ? false : 'v' + (index + 1);
    validateCatalog(catalog, validationBaseline(version, previousFull), { sources });
  }
  checkV4Base(catalogs[3], catalogs[2]);
  checkSnsAssets(catalogs[4]);
  const files = catalogs.map((catalog, index) => ({ path: resolve(repoRoot, CATALOG_FILES[index]),
    json: JSON.stringify(catalog, null, 2) + '\n' }));
  if (check) {
    const decoder = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true });
    for (const file of files) {
      const actual = decoder.decode(readFileSync(file.path)).replace(/\r\n/g, '\n');
      if (actual !== file.json) throw new Error(file.path + ': 전체 승인본 생성 결과와 다릅니다.');
    }
  } else {
    const staged = files.map(file => ({ ...file, temporary: file.path + '.' + randomUUID() + '.tmp' }));
    for (const file of staged) writeFileSync(file.temporary, file.json, { flag: 'wx' });
    for (const file of staged) renameSync(file.temporary, file.path);
  }
  console.log('v1~v5 검사 통과 · ' + catalogs.map((catalog, index) => `v${index + 1} ${catalog.events.length}건`).join(' · ')
    + ` · 옛 앱 제외 ${legacyExcluded}건(v5 전용) · 옛 앱 대기 ${waiting}건(v5 전체 수록) · 마감 제외 ${expired}건 · 중복 제외 ${duplicates}건`);
});
