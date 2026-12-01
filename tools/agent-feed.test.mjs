import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import worker, { agentCatalog } from '../worker/agent-feed.mjs';

const now = Date.parse('2026-12-01T14:00:00+09:00');
const fixture = JSON.parse(readFileSync(new URL('../catalog-v5.json', import.meta.url)));
const item = { id:'synthetic', title:'합성 행사', organizer:'합성 기관', source:'public', rules:'무료 설문 참여',
  referenceUrl:'https://www.nl.go.kr/notice', entryUrl:null, startDate:null, deadline:'2026-12-01', deadlineTime:null };
const catalog = events => ({ ...fixture, events });
test('실제 v5 접수 중 건수·필수 사실·정렬·크기를 독립 대조한다', () => {
  const sampleNow = Date.parse(fixture.updatedAt);
  const local = new Date(sampleNow + 9 * 3_600_000).toISOString();
  const today = local.slice(0,10), minute = local.slice(11,16);
  const result = agentCatalog(fixture, sampleNow);
  const eligible = fixture.events.filter(e => e.deadline && (!e.startDate || e.startDate <= today) &&
    (e.deadline > today || (e.deadline === today && (!e.deadlineTime || e.deadlineTime >= minute))));
  assert.equal(result.행사수, eligible.length);
  assert.deepEqual(new Set(result.행사.map(e => e.행사ID)), new Set(eligible.map(e => e.id)));
  const order = e => e.마감일.length === 10 ? e.마감일 + 'T23:59:00+09:00' : e.마감일;
  for (let i = 1; i < result.행사.length; i++) assert.ok(order(result.행사[i - 1]) <= order(result.행사[i]));
  const source = new Map(eligible.map(e => [e.id, e]));
  for (const row of result.행사) {
    const e = source.get(row.행사ID);
    assert.deepEqual(Object.keys(row).sort(), ['행사ID','행사명','주최기관','분류','마감일','참여방법','공식공고URL','응모URL'].sort());
    for (const value of Object.values(row)) assert.equal(typeof value, 'string');
    assert.equal(row.행사명, e.title); assert.equal(row.주최기관, e.organizer);
    assert.ok(row.참여방법.includes(e.rules));
    if (e.sns?.commentTopic) assert.ok(row.참여방법.includes(e.sns.commentTopic));
    assert.equal(row.공식공고URL, e.referenceUrl); assert.equal(row.응모URL, e.entryUrl ?? e.referenceUrl);
  }
  const sourceBytes = Buffer.byteLength(JSON.stringify(catalog(eligible)));
  const compactBytes = Buffer.byteLength(JSON.stringify(result));
  if (eligible.length) assert.ok(compactBytes < sourceBytes);
  console.log(JSON.stringify({ active: result.행사수, sourceBytes, compactBytes, missingRequired: 0 }));
});
test('오늘 마감 시각의 끝 분·자정·예정·미정을 v5와 동일하게 처리한다', () => {
  const data = catalog([
    { ...item, id: 'end', deadlineTime: '14:00' }, { ...item, id: 'past', deadlineTime: '13:59' },
    { ...item, id: 'future', startDate: '2026-12-02' }, { ...item, id: 'unknown', deadline: null },
    { ...item, id: 'tomorrow', deadline: '2026-12-02' }, { ...item, id: 'yesterday', deadline: '2026-11-30' },
  ]);
  assert.deepEqual(agentCatalog(data, now + 59_999).행사.map(e => e.행사ID), ['end','tomorrow']);
  assert.deepEqual(agentCatalog(data, now + 60_000).행사.map(e => e.행사ID), ['tomorrow']);
  assert.deepEqual(agentCatalog(catalog([item]), Date.parse('2026-12-01T23:59:59.999+09:00')).행사.map(e=>e.행사ID),[item.id]);
  assert.equal(agentCatalog(catalog([item]), Date.parse('2026-12-02T00:00:00+09:00')).행사수,0);
});
test('같은 마감은 ID 순이고 URL·SNS 방법과 댓글 조건을 보존한다', () => {
  const row = { ...item, rules: '가입·본인인증 필요', entryUrl: 'https://www.nl.go.kr/entry',
    sns: { methods:['follow','like','comment'], commentTopic:'좋아하는 책 제목' } };
  const result = agentCatalog(catalog([{ ...row,id:'b' },{ ...row,id:'a' }]),now);
  assert.deepEqual(result.행사.map(e=>e.행사ID),['a','b']);
  assert.match(result.행사[0].참여방법,/팔로우 · 좋아요 · 댓글/);
  assert.match(result.행사[0].참여방법,/가입·본인인증 필요/);
  assert.match(result.행사[0].참여방법,/좋아하는 책 제목/);
});
test('공개 GET은 같은 배포의 v5를 자격 증명 없는 새 요청으로만 읽고 짧게 캐시한다', async () => {
  const requests=[];
  const env={ ASSETS:{fetch:async r=>{ requests.push(r); return Response.json(catalog([{...item,deadline:'2099-12-31'}])); }} };
  const response=await worker.fetch(new Request('https://feed.invalid/agent.json?ignored=1',
    {headers:{Authorization:'Bearer synthetic',Cookie:'synthetic=1'}}),env);
  assert.equal(response.status,200); assert.equal((await response.json()).행사수,1);
  assert.equal(requests.length,1); assert.equal(requests[0].url,'https://feed.invalid/catalog-v5.json');
  assert.equal([...requests[0].headers].length,0);
  assert.equal(response.headers.get('Access-Control-Allow-Origin'),'*');
  assert.match(response.headers.get('Cache-Control'),/max-age=60/);
});
test('v5 교체가 다음 호출에 바로 반영되고 예전 앱 자산 응답은 그대로 전달한다', async () => {
  let data=catalog([{...item,deadline:'2099-12-31'}]);
  const env={ASSETS:{fetch:async()=>Response.json(data)}};
  assert.equal((await (await worker.fetch(new Request('https://feed.invalid/agent.json'),env)).json()).행사수,1);
  data=catalog([]);
  assert.equal((await (await worker.fetch(new Request('https://feed.invalid/agent.json'),env)).json()).행사수,0);
  const exact=new Response('unchanged-v1-v5',{headers:{'X-Original':'yes'}});
  assert.equal(await worker.fetch(new Request('https://feed.invalid/catalog-v4.json'),{ASSETS:{fetch:async()=>exact}}),exact);
});
test('HEAD·OPTIONS·405와 v5 없음·손상은 개인정보 없는 응답을 낸다', async () => {
  const env={ASSETS:{fetch:async()=>Response.json(catalog([]))}};
  for(const method of ['HEAD','OPTIONS']) {
    const r=await worker.fetch(new Request('https://feed.invalid/agent.json',{method}),env);
    assert.equal(r.status,method==='HEAD'?200:204); assert.equal(await r.text(),'');
  }
  assert.equal((await worker.fetch(new Request('https://feed.invalid/agent.json',{method:'POST'}),env)).status,405);
  for(const value of [{format:'other',events:[]},null]) {
    const r=await worker.fetch(new Request('https://feed.invalid/agent.json'),{ASSETS:{fetch:async()=>Response.json(value)}});
    assert.equal(r.status,503); assert.equal(r.headers.get('Cache-Control'),'no-store');
    assert.ok(!(await r.text()).includes('오류'));
  }
});
