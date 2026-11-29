# 응모 후보 수집기 연결

수집기는 행사 하나를 발견한 기록마다 UTF-8 JSON Lines 한 줄을 쓴다. 같은 행사를 다른 곳에서 보면 각 목격을 한 줄씩 전달한다.

~~~json
{"source_type":"search","source_name":"구글","source_url":"https://example.org/list/123","official_url":null,"title":"독자 퀴즈","organizer":null,"deadline":null,"found_at":"2026-11-29T20:20:00+09:00","snippet":"공식 원문 확인이 필요한 독자 퀴즈"}
~~~

- `source_type`은 `public`, `company`, `aggregator`, `search`, `sns` 중 하나다. `source_name`에 검색 엔진·사이트·기관 이름을, `source_url`에 실제 목격 주소를 적는다.
- `official_url`은 주최 공식 공고 후보 주소다. 아직 모르면 `null`이다. 모음 사이트를 공고 주소에 넣지 않는다. 주소는 HTTP(S) 형식이고 공개 판단은 HTTPS 공식 원문으로 한다.
- `title`은 발견한 제목이다. `organizer`와 `deadline`은 각각 확인한 주최와 `YYYY-MM-DD` 접수 마감일이다. 모르면 `null`이다.
- `found_at`은 시간대가 포함된 ISO 8601 시각이다. 동일한 파일을 재시도할 때 처음 시각을 유지한다.
- `snippet`에는 자체 작성한 짧은 단서를 적는다. 빈 문자열도 받는다. 개인정보를 적지 않는다.

~~~sh
python tools/ledger.py add sightings.jsonl
python tools/ledger.py add - < sightings.jsonl
python tools/ledger.py next
python tools/ledger.py set-status 42 원문찾는중
python tools/ledger.py set-status 42 뺌 --reason '회원 가입 필수'
python tools/ledger.py link 42 official-event-id
python tools/ledger.py expire
python tools/ledger.py report --days 7
~~~

`add`는 결과 JSON의 `results`에 후보 `id`, `duplicate`, `recorded`를 넣으며, 잘못된 입력은 `errors`에 줄 번호와 이유를 넣는다. 형식 오류가 있는 실행은 코드 2를 반환하고 올바른 줄은 저장한다. 전체 작업 실패는 코드 1이다. `next`는 처리 가능한 후보 JSON 배열을 반환한다.

DB 경로는 `EUNGMO_LEDGER_PATH` 또는 명령 앞의 `--db 경로`로 정한다. PC 기본값은 `C:\CORE\toss\보고\피드\후보함\ledger.sqlite`, 공장 기본값은 `/var/lib/eungmo-feed/ledger/ledger.sqlite`다. 실행하는 저장소의 공개 피드에 있는 행사를 새 DB에 처음 가져온다. 후보함은 공개 저장소 밖에 둔다.
