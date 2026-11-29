"""Capture the public, non-personal parts of official notices for review."""

from pathlib import Path
import re

from ledger import now, path_for_db, short_url, url_parts

SOCIAL = {"instagram.com", "www.instagram.com", "youtube.com", "www.youtube.com", "youtu.be"}
CLUE_HOSTS = {"suto.co.kr", "eventhouse.kr", "wevity.com", "linkareer.com", "thinkcontest.com",
              "all-con.co.kr", "gyeongpummoa.com", "ppomppu.co.kr", "clien.net", "bobaedream.co.kr",
              "naver.com", "blog.naver.com", "cafe.naver.com", "google.com", "daum.net", "bing.com",
              "threads.com", "threads.net", "x.com", "facebook.com", "tiktok.com"}
RESTRICTED = re.compile(r"(?:^|/)(?:login|signin|sign-in|signup|auth|register|response)(?:[./]|$)", re.I)
REDACT = r"(?:[\w.%+-]+@[\w.-]+\.[A-Za-z]{2,}|\b(?:\+82[\s-]?)?0\d{1,2}[\s.-]\d{3,4}[\s.-]\d{4}\b|\b01\d{8,9}\b|\b\d{6}[- ]?[1-8]\d{6}\b)"
PERSONAL_LABEL = r"(?:담당자|작성자|등록자|성명|이름|닉네임|아이디|연락처|쿠폰번호)\s*[:：]\s*[^\n]+"


def host(value):
    parts = url_parts(value)
    name = parts.hostname.lower()
    if (parts.scheme != 'https' or parts.port not in (None, 443) or '.' not in name
            or re.fullmatch(r'[0-9.]+', name) or name.endswith(('.local', '.localhost', '.internal'))):
        raise ValueError("official evidence requires HTTPS on the standard port")
    return name


def official_host(value):
    name = host(value)
    base = name.removeprefix("www.").removeprefix("m.")
    if short_url(value) or base in SOCIAL or any(base == item or base.endswith('.' + item)
                                                for item in CLUE_HOSTS | {'google.co.kr', 'forms.google.com'}):
        raise ValueError("a collection, search or social page is not a website notice")
    return name


def capture_specs(event, group, metadata, hosts):
    fields = {"referenceUrl": "", "announcementUrl": "-announcement", "resultUrl": "-result"}
    specs = []
    selectors = metadata.get("selectors", {})
    for field, suffix in fields.items():
        if not (url := event.get(field)):
            continue
        origins = hosts
        if field == "referenceUrl" and group in {"instagram", "sns"}:
            origins = {host(url), host(event["sns"]["accountUrl"] if group == "sns"
                                       else metadata["officialSocial"]["accountUrl"])}
            if not origins <= SOCIAL:
                raise ValueError("unsupported social permalink")
            if host(url).endswith("instagram.com"):
                # The public embed contains the caption without loading the comment thread.
                url = url.rstrip("/") + "/embed/captioned/"
        selector = selectors.get(field)
        if not isinstance(selector, str) or not selector or selector.strip().lower() in {"*", "body", "html"}:
            raise ValueError(f"{event['id']}: select the official {field} content without personal information")
        specs.append((url, origins, selector, suffix))
    if group in {"instagram", "sns"}:
        proof = metadata["officialSocial"] if group == "instagram" else event["sns"]
        if group == "sns" and proof["evidenceKind"] == "platform-verification":
            if not selectors.get("accountUrl"):
                raise ValueError("select the verified platform account header")
            specs.append((proof["accountUrl"], {host(proof["accountUrl"])},
                          selectors["accountUrl"], "-official-social"))
        else:
            evidence = proof["evidenceUrl"]
            if official_host(evidence) not in hosts or not selectors.get("evidenceUrl"):
                raise ValueError("select the exact account link on the organizer's website")
            specs.append((evidence, hosts, selectors["evidenceUrl"], "-official-social"))
    return specs


def capture_event(browser, event, group, metadata, hosts, source_root, stamp):
    specs = capture_specs(event, group, metadata, hosts)
    directory = path_for_db(source_root / event["id"])
    if directory.parent != source_root.resolve():
        raise ValueError('the evidence directory moved outside the evidence root')
    directory.mkdir(parents=True, exist_ok=True)
    for url, origins, selector, suffix in specs:
        stem = directory / (stamp + suffix)
        text, screenshot, final = capture_notice(
            browser, url, origins, selector, metadata.get("mask", {}).get(suffix, []))
        if suffix == "-official-social":
            proof = metadata.get("officialSocial") or event["sns"]
            account = proof["accountUrl"]
            if proof.get("evidenceKind") != "platform-verification" and account not in text.split():
                raise ValueError("official website capture does not contain the exact account link")
            kind = proof.get('evidenceKind')
            if kind == 'platform-verification':
                if not re.search(r'Verified|인증됨|인증된', text, re.I):
                    raise ValueError('platform account capture has no visible verification label')
                text = '인증 표시 계정: ' + account + '\n' + text
            elif group == 'sns':
                text = '공식 연결 계정: ' + account + '\n' + text
        if not suffix and group in {'instagram', 'sns'}:
            proof = metadata.get('officialSocial') or event['sns']
            account = proof['accountUrl']
            if account not in text.split():
                raise ValueError('the public post capture must contain the exact author account link')
            text = '게시 계정: ' + account + '\n' + text
        if not suffix and metadata.get("posterText"):
            poster = re.sub(REDACT, "[비공개]", metadata["posterText"])
            text += "\n\n공식 공고 화면에 표시된 포스터 글\n" + re.sub(PERSONAL_LABEL, "[비공개]", poster)
        Path(str(stem) + ".png").write_bytes(screenshot)
        opened = now().isoformat(timespec="seconds")
        Path(str(stem) + ".txt").write_text(
            f"URL: {url}\nOpenedAt: {opened}\nFinalURL: {final}\n\n{text}\n", encoding="utf-8")


def capture_notice(browser, url, origins, selector, masks):
    def allowed(candidate):
        try:
            return host(candidate) in origins and not RESTRICTED.search(url_parts(candidate).path)
        except ValueError:
            return False

    if not allowed(url):
        raise ValueError("official source is outside the documented host or is an entry/login page")
    context = browser.new_context(accept_downloads=False, service_workers="block",
                                  locale="ko-KR", viewport={"width": 1180, "height": 1000})
    try:
        page = context.new_page()

        def route_request(route):
            request = route.request
            if not request.url.startswith('https://') or request.method not in {'GET', 'HEAD'} or (request.is_navigation_request()
                    and (request.frame != page.main_frame or not allowed(request.url))):
                route.abort()
            else:
                route.continue_()

        context.route("**/*", route_request)
        response = page.goto(url, wait_until="domcontentloaded", timeout=35000)
        if not response or not response.ok or not allowed(page.url):
            raise ValueError("official notice did not open on an approved HTTPS host")
        area = page.locator(selector)
        area.first.wait_for(state="visible", timeout=12000)
        if area.count() != 1:
            raise ValueError("official notice selector must match exactly one visible element")
        # Remove selected winner lists/comments, and redact contact values in both
        # the saved page area and the saved plain text.
        area.evaluate(r"""(element, {masks, pattern, labels}) => {
            for (const selector of masks) element.querySelectorAll(selector).forEach(node => node.remove());
            element.querySelectorAll('input, textarea, [contenteditable], iframe, #comments, [data-comment-id]').forEach(node => node.remove());
            for (const table of element.querySelectorAll('table')) {
                if ([...table.querySelectorAll('th')].some(th => /^(당첨자\s*명단|성명|이름|닉네임|휴대전화번호|쿠폰번호)$/.test(th.innerText.trim())))
                    table.remove();
            }
            const redact = new RegExp(pattern, 'giu');
            const personal = new RegExp(labels, 'gu');
            for (const row of element.querySelectorAll('tr')) {
                if (/^(담당자|작성자|등록자|성명|이름|닉네임|아이디|연락처|쿠폰번호)$/.test(row.cells[0]?.innerText.trim()))
                    row.remove();
            }
            const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
            while (walker.nextNode()) {
                const node = walker.currentNode;
                node.textContent = node.textContent.replace(redact, '[비공개]').replace(personal, '[비공개]');
            }
        }""", {"masks": masks, "pattern": REDACT, "labels": PERSONAL_LABEL})
        # Preserve the button label and destination for the reviewer, without
        # navigating to the destination.
        links = area.locator("a:visible[href]").evaluate_all(r"""nodes => nodes.flatMap(a =>
            a.protocol === 'https:' && !a.username && !a.password
                ? [(a.innerText.trim() || a.getAttribute('aria-label') || '링크') + ' ' + a.href] : [])""")
        body = area.inner_text().strip()
        if not body:
            raise ValueError("empty public notice body")
        links = [link for link in links if not re.search(REDACT, link, re.I)
                 and not re.search(r"[?&](?:name|email|phone|mobile|token|password)=", link, re.I)]
        text = "\n".join([body, *links])
        if len(text) > 150000:
            raise ValueError("select a smaller official notice area")
        screenshot = area.screenshot(timeout=12000, animations="disabled")
        if not allowed(page.url):
            raise ValueError("notice navigated outside its official host while capturing")
        return text, screenshot, page.url
    finally:
        context.close()
