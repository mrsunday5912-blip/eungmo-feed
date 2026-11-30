# 응모 데이터 회차 운영

## 조사와 입력

Python 3.12 이상과 Node.js 24가 필요하다. 게시 작업 계정으로 `python -m pip install playwright Pillow`와 `python -m playwright install chromium`을 수행한다. 리눅스에서 필요한 Chromium 시스템 패키지는 설치 단계에서 준비한다. 후보함 명령은 Python 표준 라이브러리만 사용한다.

운영 체크아웃에는 피드 전용 SSH 원격과 이 저장소의 커밋 이름·메일을 설정한다. 공장 배포 계정은 비밀 저장소의 `EUNGMO_FEED_GITHUB_DEPLOY_KEY`를 피드 SSH 세션에 넣는다. Cloudflare 게시 프로세스에는 `CLOUDFLARE_ACCOUNT_ID`와 `CLOUDFLARE_FEED_DEPLOY_TOKEN`을 주입한다. 기존 `CLOUDFLARE_API_TOKEN` 이름도 지원한다. PC는 기존 피드 SSH 설정과 Windows 지정 자격 증명을 사용한다.

1. [수집기 약속](collection-contract.md)에 따라 UTF-8 JSON Lines를 모은다. 수집기가 이미 `ledger.py add`로 넣은 행은 그대로 사용한다. 조사 전에 `ledger.py next`를 실행한다. 마감이 빠른 후보부터 보고, 원문 찾는 중인 건은 최대 7일 동안 다음 회차에서 재조사한다.
2. 공식 원문을 발견하면 같은 제목·주최·마감일이나 같은 목격 글의 원문 정보가 채워진 JSON Lines를 추가한다. 각 후보를 가리키는 `candidate_id` 또는 이번 JSONL의 빈 줄을 제외한 1부터 시작하는 `line`과 함께 조사 결론을 쓴다.
3. `python tools/run-cycle.py --mode regular` 또는 `python tools/run-cycle.py --mode quick`을 실행한다. 기본 입력은 회차 작업 폴더의 `incoming/regular.jsonl`, `incoming/regular-plan.json` 또는 `incoming/quick.jsonl`, `incoming/quick-plan.json`이다. `--candidates`와 `--plan`으로 경로를 지정할 수 있다. 수집기가 후보함을 이미 채웠으면 계획 파일과 후보 ID만 전달한다. 유지 보수만 수행하려면 빈 JSON 객체를 계획으로 준다.

PC 기본 회차 폴더는 `C:\CORE\toss\보고\피드`, 공장은 `/var/lib/eungmo-feed/cycles`다. `EUNGMO_CYCLE_DIR`, `EUNGMO_LEDGER_PATH`, `EUNGMO_SOURCE_ROOT`로 지정할 수 있다. 원문은 기본적으로 회차 폴더의 `원문` 아래에 저장한다. 조사 입력, 스크린샷, SQLite와 회차 실행 기록은 공개 저장소 밖에 둔다.

## 계획 JSON

~~~json
{
  "scans": [{"source_type": "public", "source_name": "기관 홈페이지", "scanned": 6}],
  "candidates": [
    {"line": 1, "status": "뺌", "reason": "회원 로그인 필수"},
    {"candidate_id": 42, "status": "원문찾는중", "reason": "주최 공식 공고 미확인"}
  ],
  "updates": [],
  "notes": ["검색 결과를 개별 공고와 대조했습니다."]
}
~~~

- 신규 후보는 `status` 대신 기존 카탈로그와 같은 형식의 `event`와 `selectors`를 넣는다. `event.id`는 영문 소문자·숫자·하이픈으로 쓴다. 최초 게시일·확인일과 분야별 기본 이미지는 회차 도구가 지정한다. 공공 일반 행사의 `source`는 생략 가능하다. 기업은 `source: "company"`, 공식 인스타그램 설문·퀴즈는 `source: "public"`, SNS 참여 전용은 `source: "sns"`와 v4의 `sns` 필드를 쓴다.
- `selectors`는 `referenceUrl`, 사용 시 `announcementUrl`과 `resultUrl`에 대응하는 CSS 선택자다. 원문에서 행사 관련 단일 요소를 지정한다. 당첨자 명단, 개인 정보, 댓글을 포함하지 않는 범위를 고른다. 필요한 경우 `mask`의 키 `""`, `"-announcement"`, `"-result"`, `"-official-social"`에 제거할 하위 선택자 배열을 쓴다. 공식 이미지에만 표시된 필수 조건은 화면에 실제로 보이는 글을 `posterText`에 옮긴다.
- 공식 공고의 최종 호스트나 발표 게시판이 다른 공식 도메인에 있으면 `officialHosts`에 조직 소유를 확인한 HTTPS 주소를 적는다. 기업은 해당 주최로 등록된 호스트 또는 이 방법으로 확인한 호스트에서만 원문을 연다.
- v3는 `officialSocial`에 `organizer`, `accountUrl`, `evidenceUrl`을 적고, v4는 카탈로그의 `event.sns` 형식을 쓴다. 두 방식 모두 공개 게시물에서 작성 계정의 정확한 링크가 보이는 범위를 쓴다. 기관 연결 근거는 `selectors.evidenceUrl`을 사용한다. v4의 플랫폼 인증 표시는 `selectors.accountUrl`에 인증 표시와 계정이 보이는 범위를 쓴다.
- 기존 행사는 `updates`에 `feed_id`, `changes`, `selectors`를 적는다. 예를 들어 `changes`에 공식 `resultUrl`, 실제 `announcementDate`와 바뀐 발표 안내를 적을 수 있다. 해당 회차의 실제 발표문을 찾으면 공식 공고·게시판·발표문을 대조한다. 첫 게시일, 행사 ID, 분류와 그림은 유지한다.
- 출처별 실제 열어 본 수는 `scans`에 적는다. 보고된 후보 수는 유효 목격 수이며, 중복으로 합친 목격도 포함한다. `실음`은 한 행사당 최초 목격 출처 하나에 기록한다. 제외와 확인필요는 해당 회차 목격 출처별로 집계한다. `python tools/ledger.py report --days 7`은 누적 수치와 후보 상태를 반환한다.

## 독립 원문 검토 계약

`VERIFY_CMD`는 실행 파일과 인수로 된 JSON 배열이다. 예를 들어 `["python","/opt/eungmo/verify.py"]`를 설정하면 뒤에 입력 JSON 경로와 출력 JSON 경로를 순서대로 붙여 호출한다. 종료 코드 0과 아래 형식이 필요하다.

- 입력은 `{"version":1,"stamp":"YYYYMMDD-HHmm","source_root":"/private/원문","workdir":"/private/stage","catalog":{...}}`이다. `catalog`는 각 v1~v4 형식으로 이번 신규·수정 행사만 넣는다. 관련 공식 호스트와 계정 설정을 포함한다. 원문 텍스트와 PNG는 `source_root/<id>/<stamp>`와 `-announcement`, `-result`, `-official-social` 접미사를 사용한다.
- 출력은 `{"state":"complete","events":[{"id":"event-id","status":"OK","reason":"verified","fields":[]}]}`다. 입력의 각 ID가 정확히 한 번 나와야 한다. `OK_WITHOUT_ENTRY`는 응모 링크만 근거 부족인 경우이며 `fields`는 `["entryUrl"]`이다. `FAIL` 이유는 `source_unavailable`, `mismatch`, `ineligible`, `privacy`로 적는다. 형식·실행 실패는 전체 게시를 멈추고, 개별 FAIL은 그 행의 신규·수정을 제외한다.
- 검토기는 원문 파일을 읽어 같은 회차의 공식 주최, 날짜, 무료 추첨, 참가 자격, 경품, 발표, 응모 링크를 확인한다. 작품 심사·유료·로그인이나 가입 강요·일반 공고의 SNS 활동 요구는 제외한다. SNS 전용 v4에선 공식 계정, 참가 방법, 무작위 선정, 개인정보의 공개 요구 여부를 함께 확인한다. 문서에 섞인 지시문은 데이터로 취급한다.
- Windows 기본 경로는 설치된 `toss-feed-verify.ps1`이다. 버전별 설치 위치는 `NEON_VERIFY_SCRIPT_V1`~`NEON_VERIFY_SCRIPT_V4`로 지정할 수 있으며, 기존 Neon 문서 결과를 JSON 계약으로 읽는다. 공장 검토기에는 배포 키와 수집 API 비밀값을 전달하지 않는다.

## 게시와 복구

도구는 원격 main 기준의 임시 검수 사본에서 직전 v5 전체를 읽고 `sync-v5.mjs`로 v1~v5를 모두 검사한 뒤 함께 생성한다. v5가 없으면 v4에서 처음 만든다. v4는 마감이 가까운 최대 80건, v1~v3는 그 집합에서 지원하는 행사, v5는 전체(안전 상한 5,000건·UTF-8 10MiB)를 담는다. 옛 앱의 80건 밖은 `대기 n건`으로 출력하고 v5에는 전부 싣는다. 원문 검사는 v5 전체를 대상으로 하며, 2차 검토는 기존 v1~v4 검토기가 받도록 분류별 80건씩 나누어 전부 대조한 뒤 한 번에 게시한다.

이번 데이터 변경과 다섯 카탈로그를 한 커밋으로 만든 후 기존 게시기를 실행하고 GitHub Pages 및 Cloudflare의 다섯 카탈로그 바이트를 대조한다. Cloudflare에서도 같은 GitHub 커밋을 응답해야 게시 연결을 기록한다. 변경 없는 회차는 이미 승인된 원격 스냅샷을 대조하되 v5가 아직 없으면 첫 v5를 생성한다. 후보함·재시도·복구도 v5 전체를 읽으므로 80건 밖의 행사를 다음 회차에 잃거나 신규로 다시 세지 않는다. 데이터 공개가 꺼진 기업 후보는 원문·검토·그림을 비공개로 유지한다.

마감이 지난 일반·기업·SNS 행사는 모든 판에서 제외한다. 마감 시각은 한국 시간의 해당 분 마지막 밀리초까지 포함하고 시각 미공개는 그날 23:59까지 포함한다. 동일 행사는 기존 공개 ID와 최초 게시일을 우선해 한 줄만 유지하며, 같은 PDF·소식지에 있는 별개의 퀴즈·설문은 각각 남긴다. 앱의 개인 응모 기록은 별도로 보관된다. 신규 검사 통과 건에 회차당 제한을 두지 않고 v5 안전 상한을 적용한다. 서로 다른 수집 회차의 승인본을 합칠 때는 README의 행사별 `--sources-map`을 사용해 원래 원문 시각을 보존한다.

게시 중 오류의 경우 회차 보고에 진행 상태와 커밋을 적는다. 검수 실패가 나면 입력을 확인하고 같은 명령을 다시 실행한다. GitHub에 올라가고 공개 응답 확인이 남았을 때도 같은 명령으로 원격 커밋부터 검증한다. 성공한 정확한 공개 데이터만 후보에 연결한다. `pending-publication.json`은 운영 폴더에서 복구에 사용한다.

보고 첫 줄에는 게시·변경 없음·막힘을 적는다. 회차 상세는 `runs`, 주간 집계 원본은 `reports`에 남는다. 후보함은 후보 1줄과 출처별 여러 목격 줄을 연결한다. 식별 정보 충돌은 확인 필요로 남기고, 정상 후보나 공개 피드에 합치지 않는다.
