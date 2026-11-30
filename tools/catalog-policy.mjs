// This public notice endpoint contains the organizer's announcement, before login.
export function isPublicVoteNoticeUrl(value) {
  return typeof value === 'string' && /^https:\/\/www\.epeople\.go\.kr\/api\/thk\/vote\/selectVoteDetail\.npaid\?ideaRegNo=1AE-\d{4}-\d{7}$/.test(value);
}

export function extendedSnsAccount(platform, value) {
  if (typeof value !== 'string') return null;
  if (platform === 'x') return /^https:\/\/x\.com\/([A-Za-z0-9_]{1,15})$/.exec(value)?.[1]?.toLowerCase() ?? null;
  if (platform === 'naver-blog') return /^https:\/\/blog\.naver\.com\/([a-z][a-z0-9_-]{3,19})$/.exec(value)?.[1] ?? null;
  return null;
}

export function isExtendedSnsPost(platform, value, accountUrl) {
  const owner = extendedSnsAccount(platform, accountUrl);
  if (!owner || typeof value !== 'string') return false;
  const post = platform === 'x'
    ? /^https:\/\/x\.com\/([A-Za-z0-9_]{1,15})\/status\/([1-9]\d{0,19})$/.exec(value)
    : /^https:\/\/blog\.naver\.com\/([a-z][a-z0-9_-]{3,19})\/([1-9]\d{0,19})$/.exec(value);
  return Boolean(post && post[1].toLowerCase() === owner && !['home', 'intent', 'search', 'explore', 'settings', 'messages', 'notifications', 'compose', 'i', 'redirect', 'out', 'url'].includes(owner));
}

export function isLegacyCompatibleEvent(event) {
  return !isPublicVoteNoticeUrl(event.referenceUrl) &&
    (event.source !== 'sns' || event.sns?.platform === 'instagram' || event.sns?.platform === 'youtube');
}
