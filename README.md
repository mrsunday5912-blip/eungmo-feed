# 응모노트 공고 피드

**v5 = 전체 행사, v1~v4 = 옛 앱용 최대 80건입니다.** [catalog-v5.json](https://eungmo-feed.eungmo-note.workers.dev/catalog-v5.json)은 v4와 같은 필드에 `format: "eungmo-toss-v5"`를 사용합니다. 일반·기업·SNS를 합해 안전 상한 5,000건, UTF-8 파일 10MiB까지 받습니다. 마감이 지난 행사는 모든 판에서 제외하고, 같은 행사는 중복을 제거합니다. 같은 소식지·PDF에 실린 별개의 퀴즈와 설문은 각각 유지합니다.

전체 승인본을 한 번에 `tools/sync-v5.mjs`에 넣습니다. 출시 앱이 받지 못하는 행사를 먼저 빼고 v4는 마감이 가까운 80건을 고릅니다. v1~v3는 그 집합에서 각 판이 지원하는 행사를 담아 `v1 ⊂ v2 ⊂ v3 ⊂ v4 ⊂ v5`를 유지합니다. 도구는 `옛 앱 제외 n건(v5 전용)`과 `옛 앱 대기 n건(v5 전체 수록)`을 구분해 출력합니다. 같은 마감이면 ID 순, 시각 미공개는 그날 23:59까지, 마감일 미공개는 마지막 순서입니다. 게시할 때마다 **직전 v5 전체를 출발점으로** 신규·수정·내림을 반영해야 80건 밖의 행사도 다음 회차에 남습니다.

v5 전용: 국민생각함의 공개 투표 상세 공고 `https://www.epeople.go.kr/api/thk/vote/selectVoteDetail.npaid?ideaRegNo=1AE-XXXX-XXXXXXX`와 아래 X·네이버 블로그 SNS 형식입니다. 일반 `/vote/`·로그인·제출·리디렉션 경로는 공고 주소로 허용하지 않습니다. 새 투표 공고도 해당 회차의 원문 TXT·PNG와 Neon 사실 대조가 필요합니다. 게시 도구가 v1~v4에서 자동 제외하며, 새 앱 PR30의 검증된 v5 판독기가 필요합니다.

응모노트의 [catalog.json](https://mrsunday5912-blip.github.io/eungmo-feed/catalog.json)은 대한민국 정부, 지방자치단체, 공공기관, 공기업이 직접 주최하는 무료 행사를 싣습니다. 새 앱이 읽는 [catalog-v2.json](https://mrsunday5912-blip.github.io/eungmo-feed/catalog-v2.json)은 같은 공공기관 목록과, 공개가 승인되면 기업·브랜드의 공식 무료 행사를 담습니다. 공고에서 확인한 응모 링크는 앱의 응모 버튼에 사용하며, 링크가 비어 있으면 공고를 엽니다. 개인 이름, 연락처, 당첨자 명단, 쿠폰 번호는 수집하거나 싣지 않습니다.

오류를 발견하면 [이 저장소의 이슈](https://github.com/mrsunday5912-blip/eungmo-feed/issues/new)에 행사 제목, 정정할 항목, 확인 가능한 공식 공고 주소를 적어 주세요. 이슈는 공개되므로 개인정보를 적지 마세요.

게시할 커밋을 만든 뒤 `python -X utf8 tools/publish-cloudflare.py --push`를 실행합니다. 이 명령은 GitHub `main`에 올린 공개 스냅샷을 [Cloudflare 정적 피드](https://eungmo-feed.eungmo-note.workers.dev/catalog-v5.json)에도 배포하고 반영된 커밋을 출력합니다. 이미 푸시한 뒤 Cloudflare 배포가 실패했거나 이번 회차의 변경이 없으면 `--push` 없이 실행해 원격 `main`을 대조하고 필요한 경우 배포합니다. Node.js 24와 Python 3이 필요합니다. Windows 게시기는 지정 자격 증명에서 계정과 토큰을 읽습니다. 다른 게시 환경에서는 `CLOUDFLARE_ACCOUNT_ID`와 `CLOUDFLARE_API_TOKEN`을 실행 프로세스의 비밀 환경에 주입합니다. 설치가 금지된 환경에서는 기존 `wrangler@4.169.0` 캐시를 확인하고 `npm_config_offline=true`를 설정한 프로세스에서 실행합니다.

## 게재 기준

에이전트용 공개 짧은 목록은 [agent.json](https://eungmo-feed.eungmo-note.workers.dev/agent.json)입니다. Worker가 같은 배포의 `catalog-v5.json` 자산에서 접수 중인 행사만 마감 순으로 만들어 응모에 필요한 8개 칸을 보냅니다. 사진·긴 설명·발표·경품 정보는 제외하며 조건·응모 주소는 보존합니다. 캐시는 60초입니다. `sync-v5`와 다섯 카탈로그 게시 순서는 그대로이며 별도 목록 파일 생성·회차가 없습니다. GitHub Pages에는 이 동적 경로가 없으므로 위 Worker 주소를 사용합니다.

공공기관과 기업·브랜드 모두 공식 공고에서 확인한 무료 추첨·퀴즈·설문·투표·간단 참여 경품 응모를 게재합니다. 로그인·회원가입·본인인증·뉴스레터/채널 구독·팔로우·댓글 조건과 짧은 명칭·문구·의견 제출, 우수 의견 선정, 선정 방식 미기재 자체는 제외 이유가 아닙니다. 조건을 `rules`에 그대로 표시합니다(대표님 2026-12-01 지시). 참가비·구매·결제가 필수인 행사, 영상·사진·디자인·수기 등 작품을 제작·제출하는 공모전, 사행성, 개인정보 공개 댓글 요구, 공식 원문 미확인은 계속 제외합니다. 상품의 이름을 쓰는 댓글과 당첨자 정보 취합 중 아이디 유지 안내는 개인정보 공개 요구로 보지 않습니다.

## 갱신

정기·빠른확인 회차는 [후보함과 게시 운영](docs/feed-cycle.md)을 따릅니다. 수집기 입력은 [JSON Lines 연결 계약](docs/collection-contract.md)에 맞춥니다.

Node.js 22 이상과 Git으로 저장소에서 아래 순서대로 진행합니다.

1. 직전 `catalog-v5.json` 전체에서 초안을 만듭니다. v5가 처음 생기는 회차에는 기존 v4 전체를 가져옵니다. 기존 행사의 `id`와 `firstPublishedOn`을 유지합니다. 공개되지 않은 날짜, 시각, 주소는 `null`로 적습니다. `referenceUrl`은 공고문, `announcementUrl`은 발표 확인 게시판, `resultUrl`은 실제 발표문 주소입니다. 선택 필드 `entryUrl`에는 해당 회차의 공식 공고에 표시된 HTTPS 응모 주소만 적습니다. 개인정보와 추적 매개변수는 금지합니다. 선택 필드 `category`는 `quiz`(퀴즈), `survey`(설문), `event`(추첨·투표·간단 참여) 중 하나여야 합니다. `contest`와 같은 공모전 분류는 검증에서 거부합니다.
2. Playwright로 행사별 공고 본문과 화면을 지정 원문 폴더에 저장합니다. `node tools/validate.mjs --cycle-draft --v5 --sources "<원문 루트>" <수집시각> <후보.json>`으로 전체를 검사합니다. 새로 넣거나 변경한 외부 응모 주소는 공고 본문에 그대로 있어야 합니다. 서로 다른 회차의 승인본을 합치면 아래 `--sources-map`을 사용합니다. 원문 시각을 이번 시각으로 바꾸지 않습니다.
3. 변경 목록과 수집 시각을 `toss-feed-verify.ps1`의 `-Events`와 `-Stamp`에 전달합니다. 종료 코드 0과 `state=complete`를 확인합니다. `OK`는 그대로 반영하고, `OK_WITHOUT_ENTRY`는 응모 주소를 비운 뒤 행사 정보를 반영합니다. 원문 누락이나 `FAIL`이면 신규는 제외하고 수정은 직전 값으로 돌립니다. Neon 실행이나 결과 형식에 오류가 있으면 게시를 중단합니다.
4. 승인된 전체 목록을 `node tools/sync-v5.mjs --sources "<원문 루트>" <수집시각> <승인전체-v5.json>`으로 반영합니다. 도구가 v1~v5를 전부 검사한 뒤 다섯 파일을 함께 씁니다. 일반 행사도 옛 판의 80건 밖까지 원문 검사를 받습니다. `node tools/sync-v5.mjs --check`에 같은 원문 옵션을 붙여 다시 확인하고 `node tools/snapshot.mjs`에도 같은 원문 옵션을 붙여 직전 v1을 보관합니다. `catalog.json`, `catalog-v2.json`, `catalog-v3.json`, `catalog-v4.json`, `catalog-v5.json`과 그림·기록을 **한 커밋**으로 게시합니다. 도구 자체는 커밋·푸시·배포하지 않습니다.

다른 회차의 원문을 합칠 때는 저장소 밖 UTF-8 JSON에 행사별 위치를 적습니다. `root/<행사id>/<stamp>.txt`·`.png`와 필요한 `-official-social` 원문을 사용합니다. 새 행사·변경 행사에는 해당 원문이 필요하며 기존 행사도 원문 대응표에 함께 적을 수 있습니다.

```json
{
  "event-id": { "root": "C:/private/sources", "stamp": "20261130-1800" }
}
```

```text
node tools/sync-v5.mjs --sources-map C:/private/sources-map.json C:/private/approved-v5.json
node tools/sync-v5.mjs --check --sources-map C:/private/sources-map.json
```

`sync-v2.mjs`, `sync-v3.mjs`, `sync-v4.mjs`는 옛 판만 다루는 유지 도구입니다. v5 게시 회차에 이 도구들을 이어 실행하거나 v4의 80건을 전체 승인본으로 사용하지 않습니다. 정기 도구 `run-cycle.py`도 같은 v5 생성기를 사용하고, 후보함·복구·공개 대조는 v5 전체를 기준으로 처리합니다.

## 분류 피드

- v2에서는 모든 행사에 `source`가 필요합니다. `public` 행사는 v1과 같은 원본을 쓰고, `company` 행사는 주최사에 등록된 공식 HTTPS 상세 공고가 필요합니다. `companyHosts`에는 주최사 이름별 정확한 공식 호스트 배열을 넣습니다. 기업 행사도 가입·로그인·구독·SNS 참여 조건을 그대로 표시하고 무료 여부와 개인정보 공개 요구를 검사합니다. 참가비·구매·결제 필수·사행성은 금지합니다.
- 기업 변경은 공개 저장소 밖 v2 후보에서 `validate.mjs --v2`와 `diff.mjs --changes-json --v2`에 기존 `--sources` 인수를 붙여 검사하고 Neon에서 원문을 대조합니다.
- `node tools/sync-v2.mjs --sources "<원문 루트>" <수집시각>`으로 공공기관 목록을 동기화합니다. `feed-settings.json`의 `company`가 켜진 후에만 Neon 승인 v2 후보 경로를 마지막 인수로 붙여 기업 변경을 반영합니다. 스위치가 꺼져 있으면 기업 행사와 호스트가 공개 v2에서 빠집니다. 게시 직전 동일한 명령에 첫 인수 `--check`를 붙이고 후보 경로를 생략해 공개 파일을 확인합니다.

## 행사 이미지

v5의 SNS 추가 형식은 기존 `source: "sns"`와 `sns` 필드를 사용합니다. `platform: "x"`는 `https://x.com/<계정>/status/<숫자>`와 `https://x.com/<계정>`, `platform: "naver-blog"`는 `https://blog.naver.com/<계정>/<숫자>`와 `https://blog.naver.com/<계정>`만 받습니다. 글과 계정이 같아야 하며 추적 매개변수·리디렉션·모바일 별칭은 받지 않습니다. X의 RT는 `methods: ["share"]`, 블로그 이웃은 `follow`로 표시하고 전체 조건은 `rules`에 적습니다. 두 플랫폼 모두 `evidenceKind: "official-site"`와 주최 공식 누리집의 계정 연결 TXT·PNG, 해당 게시물 TXT·PNG가 필요합니다. 플랫폼 인증 표시만으로는 허용하지 않습니다. 원문 첫 줄 `게시 계정: <accountUrl>`과 공식 근거의 `공식 연결 계정: <accountUrl>` 계약은 기존 SNS와 같습니다. 원문·공식성·무료성이 미확인인 후보를 이 형식만으로 게시하지 않습니다.

- 선택 필드 `image`에 `wide`, `square`, `kind`, `credit`을 넣습니다. `wide`와 `square`는 각각 `images/<행사id>-wide.webp`(1080×405)와 `images/<행사id>-square.webp`(240×240)입니다. WebP 두 파일을 각각 150KB 이하로 저장하고 다시 열어 확인합니다.
- 신규 행사는 `category`에 따라 `images/category-quiz-*.webp`, `images/category-survey-*.webp`, `images/category-event-*.webp` 중 해당하는 가로·정사각 기본 그림을 행사 ID별 파일로 복사합니다. `image.kind`는 `ai`, `image.credit`은 `AI 이미지`로 적고 `sourceUrl`과 `license`는 생략하거나 `null`로 둡니다. 기존 행사 사진은 유지합니다.
- `image`는 선택 필드입니다. `kind`에 `official`을 쓰는 데이터의 경우 `sourceUrl`은 `officialHosts`에 등록된 HTTPS 원본 주소, `license`는 `KOGL-1`이어야 합니다. `credit`에는 기관과 이용 조건을 적습니다.
