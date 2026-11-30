import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtempSync, mkdirSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { validateCatalog } from './validate.mjs';
import { buildCatalogs } from './catalog-v5.mjs';

const now = Date.parse('2026-12-01T07:00:00+09:00');
const base = { id: 'policy-example', title: '예시 무료 행사', organizer: '예시 기관', prize: '상품권 10명',
  rules: '퀴즈에 참여해요.', startDate: '2026-11-25', deadline: '2026-12-05', deadlineTime: null,
  announcementDate: null, announcementMethod: '개별 안내', firstPublishedOn: '2026-12-01', verifiedAt: '2026-12-01',
  referenceUrl: 'https://example.go.kr/notice/1', announcementUrl: null, resultUrl: null, entryUrl: null,
  category: 'event', source: 'public' };
const full = events => ({ format: 'eungmo-toss-v5', review: 'ai-double-checked', updatedAt: '2026-12-01T07:00:00+09:00',
  officialHosts: ['example.go.kr', 'www.epeople.go.kr'], companyHosts: {}, officialSocial: [], events });
const social = (platform = 'youtube') => ({ ...base, source: 'sns',
  referenceUrl: 'https://www.youtube.com/watch?v=D2fNbfn_zs4',
  image: { wide: 'images/policy-example-wide.webp', square: 'images/policy-example-square.webp', kind: 'ai', credit: 'AI 이미지' },
  sns: { platform, accountName: '예시 기관', accountUrl: 'https://www.youtube.com/channel/UCSQ0lVqv57JVw1lOdJ2vTVA',
    evidenceKind: 'official-site', evidenceUrl: 'https://example.go.kr/', methods: ['comment'], commentTopic: '응원', winnerCount: 10 } });
function captured(event, body, proof = true) {
  const root = mkdtempSync(join(tmpdir(), 's991-policy-'));
  const dir = join(root, event.id); mkdirSync(dir);
  const stamp = '20261201-0700';
  const write = (suffix, url, text) => {
    writeFileSync(join(dir, stamp + suffix + '.txt'), `URL: ${url}\nOpenedAt: 2026-12-01T07:00:00+09:00\nFinalURL: ${url}\n\n${text}`);
    writeFileSync(join(dir, stamp + suffix + '.png'), Buffer.from('synthetic-test-image'));
  };
  write('', event.referenceUrl, event.sns ? `게시 계정: ${event.sns.accountUrl}\n${body}` : body);
  if (event.sns && proof) write('-official-social', event.sns.evidenceUrl, `공식 연결 계정: ${event.sns.accountUrl}`);
  return { sources: { root, stamp, date: '2026-12-01' }, now };
}
const validateSocial = (text, event = social()) => validateCatalog(full([event]), null, captured(event, text));

test('free company membership, login, subscription and social conditions remain visible and pass', () => {
  for (const rules of ['카카오 회원가입이 필요해요.', '로그인 후 참여해요.', '뉴스레터 구독이 필수예요.', '채널 팔로우 후 댓글 작성이 필수예요.']) {
    const event = { ...base, source: 'company', organizer: '예시 회사', referenceUrl: 'https://company.example/notice/1', rules };
    const catalog = { ...full([event]), companyHosts: { '예시 회사': ['company.example'] } };
    for (const format of ['eungmo-toss-v2', 'eungmo-toss-v3', 'eungmo-toss-v4', 'eungmo-toss-v5']) {
      const draft = { ...catalog, format }; if (format === 'eungmo-toss-v2') delete draft.officialSocial;
      validateCatalog(draft, null, captured(event, rules));
      assert.equal(draft.events[0].rules, rules);
    }
  }
});

test('company paid participation and gambling remain blocked in text and captured notices', () => {
  for (const bad of ['참가비 1000원', '구매 필수', '결제를 해야 참여해요.', '유료 회원가입 후 참여', '유료 구독이 필수예요.', '유료 채널 구독 후 참여', '유료 멤버십 가입 후 참여', '스포츠 토토 베팅']) {
    const event = { ...base, source: 'company', organizer: '예시 회사', referenceUrl: 'https://company.example/notice/1' };
    const catalog = { ...full([event]), companyHosts: { '예시 회사': ['company.example'] } };
    assert.throws(() => validateCatalog({ ...catalog, events: [{ ...event, rules: bad }] }, null, { schemaOnly: true }), /참가비|구매|결제|사행성/);
    assert.throws(() => validateCatalog(catalog, null, captured(event, bad)), /참가비|구매|결제|사행성/);
  }
  const event = { ...base, source: 'company', organizer: '예시 회사', referenceUrl: 'https://company.example/notice/1', rules: '회원가입 후 참여해요.' };
  for (const path of ['login', 'signin', 'signup', 'checkout', 'redirect']) {
    assert.throws(() => validateCatalog({ ...full([{ ...event, entryUrl: `https://company.example/${path}` }]),
      companyHosts: { '예시 회사': ['company.example'] } }, null, { schemaOnly: true }), /entryUrl/);
  }
});

test('product name and winner account maintenance text pass the original full notice path', () => {
  validateSocial('호빵 이름과 이유를 댓글로 남겨주세요!');
  validateSocial('참여 시 기재한 아이디 및 댓글은 이벤트 종료 및 발표일까지 유지해야 하며, 당첨자 개인정보 취합 도중 아이디 변경 혹은 삭제, 비공개 처리 시 당첨자 목록에서 제외될 수 있습니다.');
});

test('real public personal information requests remain blocked even beside benign clauses', () => {
  for (const bad of ['이름과 이유를 댓글로 남겨주세요.', '본인 이름을 댓글로 남겨주세요.', '성명을 댓글에 적어주세요.',
    '댓글에 연락처를 남겨요.', '전화번호를 댓글에 입력해요.', '댓글에 개인정보를 공개해 주세요.',
    '이메일을 댓글로 제출하세요.', '주소를 댓글에 작성해 주세요.', 'comment with your phone']) {
    for (const prefix of ['', '호빵 이름과 이유를 댓글로 남겨주세요!\n', '당첨자 개인정보 취합 도중 아이디 변경 혹은 삭제, 비공개 시 제외됩니다.\n']) {
      assert.throws(() => validateSocial(prefix + bad), /개인정보/);
    }
  }
  for (const bad of ['구매 후 댓글 참여', '유료 회원가입 후 댓글', '유료 구독 후 댓글', '유료 채널 구독 후 댓글', '유료 멤버십 가입 후 댓글', '앱 설치 후 댓글']) assert.throws(() => validateSocial(bad));
  const company = { ...base, source: 'company', organizer: '예시 회사', referenceUrl: 'https://company.example/notice/1', rules: '성명을 댓글에 적어주세요.' };
  assert.throws(() => validateCatalog({ ...full([company]), companyHosts: { '예시 회사': ['company.example'] } }, null, { schemaOnly: true }), /개인정보/);
});

test('only the public epeople vote detail endpoint is accepted in v5, legacy always rejects it', () => {
  const url = 'https://www.epeople.go.kr/api/thk/vote/selectVoteDetail.npaid?ideaRegNo=1AE-2611-0001070';
  const event = { ...base, referenceUrl: url };
  validateCatalog(full([event]), null, captured(event, '국토안전관리원 무료 투표 공고'));
  const moved = captured(event, '로그인 화면');
  const file = join(moved.sources.root, event.id, moved.sources.stamp + '.txt');
  for (const final of ['https://www.epeople.go.kr/nep/login/login.npaid', 'https://www.epeople.go.kr/notice/other']) {
    writeFileSync(file, `URL: ${url}\nOpenedAt: 2026-12-01T07:00:00+09:00\nFinalURL: ${final}\n\n로그인 화면`);
    assert.throws(() => validateCatalog(full([event]), null, moved), /원문/);
  }
  assert.throws(() => validateCatalog(full([event]), null, { now }), /원문/);
  for (const format of ['eungmo-toss-v1', 'eungmo-toss-v2', 'eungmo-toss-v3', 'eungmo-toss-v4']) {
    const draft = { ...full([event]), format };
    if (format === 'eungmo-toss-v1') { delete draft.companyHosts; delete draft.officialSocial; draft.events = draft.events.map(({ source, ...e }) => e); }
    if (format === 'eungmo-toss-v2') delete draft.officialSocial;
    assert.throws(() => validateCatalog(draft, null, { schemaOnly: true }));
  }
  for (const referenceUrl of [url.replace('www.epeople.go.kr', 'example.go.kr'), url.replace('selectVoteDetail', 'submitVote'), url + '&next=login', url + '#login', 'https://example.go.kr/vote/current']) {
    assert.throws(() => validateCatalog(full([{ ...event, referenceUrl }]), null, { schemaOnly: true }));
  }
});

test('v5-only X and Naver blog require canonical matching account posts and official-site capture', () => {
  for (const [platform, accountUrl, referenceUrl] of [
    ['x', 'https://x.com/example_org', 'https://x.com/example_org/status/1234567890123456789'],
    ['naver-blog', 'https://blog.naver.com/example_org', 'https://blog.naver.com/example_org/224494711762'],
  ]) {
    const event = { ...social(platform), referenceUrl, sns: { ...social(platform).sns, accountUrl } };
    validateSocial('응원 댓글로 무료 참여', event);
    assert.throws(() => validateCatalog(full([event]), null, { now }), /원문/);
    assert.throws(() => validateCatalog(full([event]), null, captured(event, '무료 댓글 행사', false)), /원문/);
    for (const change of [{ accountUrl: accountUrl.replace('example_org', 'other_org') }, { evidenceKind: 'platform-verification', evidenceUrl: `https://mrsunday5912-blip.github.io/eungmo-feed/images/${event.id}-verification.webp` }]) {
      assert.throws(() => validateCatalog(full([{ ...event, sns: { ...event.sns, ...change } }]), null, { schemaOnly: true }));
    }
    for (const format of ['eungmo-toss-v4']) assert.throws(() => validateCatalog({ ...full([event]), format }, null, { schemaOnly: true }));
    for (const bad of [referenceUrl + '?utm_source=share', referenceUrl.replace('/example_org/', '/other_org/'), referenceUrl.replace('https:', 'http:')]) {
      assert.throws(() => validateCatalog(full([{ ...event, referenceUrl: bad }]), null, { schemaOnly: true }));
    }
    for (const owner of ['redirect', 'out', 'url']) {
      const bad = { ...event, referenceUrl: referenceUrl.replace('example_org', owner), sns: { ...event.sns, accountUrl: accountUrl.replace('example_org', owner) } };
      assert.throws(() => validateCatalog(full([bad]), null, { schemaOnly: true }));
    }
  }
});

test('v5 publisher excludes unsupported rows before filling all 80 legacy slots and reports separate counts', () => {
  const regular = Array.from({ length: 81 }, (_, index) => ({ ...base, id: `ordinary-${index}`, title: `일반 행사 ${index}`, referenceUrl: `https://example.go.kr/notice/${index}` }));
  const vote = { ...base, id: 'v5-vote', title: '공공 투표 공고', deadline: '2026-12-01', referenceUrl: 'https://www.epeople.go.kr/api/thk/vote/selectVoteDetail.npaid?ideaRegNo=1AE-2611-0001070' };
  const x = { ...social('x'), deadline: '2026-12-01', referenceUrl: 'https://x.com/example_org/status/1234567890123456789', sns: { ...social('x').sns, accountUrl: 'https://x.com/example_org' } };
  const result = buildCatalogs(full([vote, ...regular, x]), { now });
  assert.equal(result.catalogs[4].events.length, 83);
  assert.deepEqual(result.catalogs.slice(0, 4).map(c => c.events.length), [80, 80, 80, 80]);
  assert.equal(result.legacyExcluded, 2);
  assert.equal(result.waiting, 1);
  for (const catalog of result.catalogs.slice(0, 4)) assert.ok(catalog.events.every(e => e.id !== vote.id && e.id !== x.id));
});
