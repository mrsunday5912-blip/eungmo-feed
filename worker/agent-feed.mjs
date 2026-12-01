// A projection of this deployment's v5 asset. No independent publication cycle.
const sourceLabels = { public: '공공기관', company: '기업', sns: 'SNS' };
const methods = { follow: '팔로우', like: '좋아요', comment: '댓글', subscribe: '구독',
  watch: '시청', tag: '친구 태그', share: '공유' };

export function agentCatalog(catalog, now = Date.now()) {
  if (catalog?.format !== 'eungmo-toss-v5' || !Array.isArray(catalog.events) || catalog.events.length > 100_000) {
    throw new Error('CATALOG_UNAVAILABLE');
  }
  const local = new Date(now + 9 * 3_600_000).toISOString().slice(0, 19);
  const today = local.slice(0, 10);
  const active = catalog.events.filter(event => event.deadline &&
    (!event.startDate || event.startDate <= today) &&
    (event.deadline > today || (event.deadline === today && (!event.deadlineTime || event.deadlineTime >= local.slice(11, 16)))));
  active.sort((a, b) => {
    const left = a.deadline + 'T' + (a.deadlineTime ?? '23:59');
    const right = b.deadline + 'T' + (b.deadlineTime ?? '23:59');
    return left < right ? -1 : left > right ? 1 : a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
  });
  return {
    format: 'eungmo-agent-v1', updatedAt: catalog.updatedAt,
    안내: '응모노트 행사 목록이에요. 응모한 결과를 응모노트 앱 「내 응모」에 남기려면 토스 앱 응모노트 › 에이전트 연결에서 연결 문구를 받아 주세요.',
    응모안내: '사용자가 직접 요청하면 시간과 상관없이 지금 받아 응모해도 됩니다. 조건·마감·응모 주소를 확인하고 실제 참여가 어려운 조건은 사용자에게 알려 주세요. 한 번에 10~15건씩 진행해도 됩니다. 이미 연결된 에이전트는 전달함의 새 행사·ACK·결과 전송을 사용해 중복 응모를 피하세요.',
    행사수: active.length,
    행사: active.map(event => ({
      행사ID: event.id, 행사명: event.title, 주최기관: event.organizer,
      분류: sourceLabels[event.source ?? 'public'],
      마감일: event.deadlineTime ? event.deadline + 'T' + event.deadlineTime + ':00+09:00' : event.deadline,
      참여방법: [event.sns?.methods.map(method => methods[method]).join(' · ') ?? '', event.rules,
        event.sns?.commentTopic && !event.rules.includes(event.sns.commentTopic)
          ? '댓글 주제 ' + event.sns.commentTopic : ''].filter(Boolean).join(' · '),
      공식공고URL: event.referenceUrl, 응모URL: event.entryUrl ?? event.referenceUrl,
    })),
  };
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname !== '/agent.json') return env.ASSETS.fetch(request);
    const headers = { 'Content-Type': 'application/json; charset=utf-8',
      'Access-Control-Allow-Origin': '*', 'Cache-Control': 'public, max-age=60, must-revalidate' };
    if (request.method === 'OPTIONS') return new Response(null, { status: 204,
      headers: { ...headers, 'Access-Control-Allow-Methods': 'GET, HEAD, OPTIONS' } });
    if (!['GET', 'HEAD'].includes(request.method)) return new Response(null, { status: 405,
      headers: { ...headers, Allow: 'GET, HEAD, OPTIONS' } });
    try {
      // A new request excludes user headers, credentials, query strings and redirects.
      const asset = await env.ASSETS.fetch(new Request(new URL('/catalog-v5.json', url)));
      if (!asset.ok) throw new Error('CATALOG_UNAVAILABLE');
      const result = agentCatalog(await asset.json());
      return new Response(request.method === 'HEAD' ? null : JSON.stringify(result), { headers });
    } catch {
      return Response.json({ 안내: '잠시 후 행사 목록을 다시 받아 주세요.' }, { status: 503,
        headers: { ...headers, 'Cache-Control': 'no-store', 'Retry-After': '60' } });
    }
  },
};
