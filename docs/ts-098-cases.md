| 사례 | 기대 | 실제 | 고친 판정 |
| --- | --- | --- | --- |
| 표준 공고 URL | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | URL로 피드 맞춤 |
| http 스킴 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | HTTPS로 통일 |
| http 기본 포트 :80 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 기본 포트 정리 |
| HTTPS 대문자 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 스킴 대소문자 흡수 |
| 도메인 대문자 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 도메인 대소문자 흡수 |
| 끝 슬래시 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 경로 끝 슬래시 흡수 |
| www 호스트 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 호스트 변형 흡수 |
| m 호스트 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 모바일 호스트 변형 흡수 |
| 공백을 두른 URL | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 입력 앞뒤 공백 제거 |
| 경로 대소문자와 같은 이름·기관 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 이름·기관 확인 후 경로 변형 흡수 |
| 경로 대소문자와 별도 실제 공고 | 피드 lowercase-reading · 총 1 | 피드 lowercase-reading · 총 1 | 정확히 일치하는 경로 우선 |
| utm_source·UTM_MEDIUM | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 추적 쿼리 제거 |
| fbclid | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 추적 쿼리 제거 |
| gclid·msclkid | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 추적 쿼리 제거 |
| igsh·ttclid·wbraid | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 추적 쿼리 제거 |
| 쿼리 순서 역전 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 순서만 다른 쿼리 흡수 |
| 식별 쿼리 값 변경 | 확인 필요 행사 맞추기 · 총 0 | 확인 필요 행사 맞추기 · 총 0 | 회차 쿼리를 보존하고 충돌 보류 |
| 의미 있는 ref 값 | 확인 필요 행사 맞추기 · 총 0 | 확인 필요 행사 맞추기 · 총 0 | 참조 번호를 행사 구분에 유지 |
| 정확한 피드 응모 링크 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 공고 URL과 응모 URL 모두 이용 |
| 미확인 단축 URL | 확인 필요 URL · 총 0 | 확인 필요 URL · 총 0 | 리디렉션 추측 보류 |
| 단축 URL과 확인된 행사ID | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 피드 ID로 공고 확인 |
| 단축 URL과 같은 공식 일정·이름·기관 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 정확한 일정과 이름·기관으로 확인 |
| 제목 앞뒤 공백 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 공백 정규화 |
| 제목 겹친 공백 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 공백 정규화 |
| 제목 머리말 [이벤트] | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 지정된 머리말 제거 |
| 제목 괄호 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 괄호 기호를 정규화 |
| 제목 이모지·변형 선택자 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 이모지와 선택자 무시 |
| 전각 영어와 대괄호 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | NFKC 정규화 |
| KOSIS 기관 약칭 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 등록된 기관 약칭 대조 |
| 행안부 기관 약칭 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 등록된 기관 약칭 대조 |
| 서로 다른 기관 | 직접 추가 · 총 1 | 직접 추가 · 총 1 | 별개 기관 행사 직접 추가 |
| 같은 묶음에 동일한 행사 두 줄 | 피드 reading-winter / 그대로 · 총 1 | 피드 reading-winter / 그대로 · 총 1 | 하나로 합치고 뒤 행은 이미 반영 |
| 같은 제목·날짜가 다른 두 회차 | 피드 reading-winter-second · 총 1 | 피드 reading-winter-second · 총 1 | 마감일이 일치하는 두 번째 피드 선택 |
| 같은 제목·일정 공란인 두 회차 | 확인 필요 행사 맞추기 · 총 0 | 확인 필요 행사 맞추기 · 총 0 | 여러 후보 자동 반영 보류 |
| 한 URL을 재사용한 두 회차 | 확인 필요 행사 맞추기 · 총 0 | 확인 필요 행사 맞추기 · 총 0 | 여러 피드 공고 보류 |
| 같은 제목이지만 다른 마감일의 피드 밖 두 회차 | 직접 추가 / 직접 추가 · 총 2 | 직접 추가 / 직접 추가 · 총 2 | 마감일이 다른 두 기록 생성 |
| 1차·2차 제목 보존 | 직접 추가 / 직접 추가 · 총 2 | 직접 추가 / 직접 추가 · 총 2 | 두 회차 숫자를 이름에서 유지 |
| URL과 다른 피드 행사ID | 확인 필요 행사 맞추기 · 총 0 | 확인 필요 행사 맞추기 · 총 0 | 식별 정보가 충돌하면 보류 |
| 피드 행사ID만 있음 | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 피드 ID로 바로 맞춤 |
| 현재 피드에 없는 ID | 확인 필요 행사ID · 총 0 | 확인 필요 행사ID · 총 0 | 없는 ID 보류 |
| 피드 밖 주최기관 공란·공고 없음 | 오류 주최기관 · 총 0 | 오류 주최기관 · 총 0 | 주최기관 오류 표시 |
| 피드 밖 마감일·발표일 모두 공란·공고 없음 | 오류 날짜 · 총 0 | 오류 날짜 · 총 0 | 날짜 오류 표시 |
| 기관·날짜 공란·정확한 공고 URL | 피드 reading-winter · 총 1 | 피드 reading-winter · 총 1 | 공고 URL로 식별하고 빈 값 유지 |
| 2026.12.15 날짜 형식 | 오류 발표일 · 총 0 | 오류 발표일 · 총 0 | 날짜 형식 오류 표시 |
| 존재하지 않는 날짜 | 오류 발표일 · 총 0 | 오류 발표일 · 총 0 | 달력 날짜 검증 |
| 상태 오타 | 오류 상태 · 총 0 | 오류 상태 · 총 0 | 오타가 있는 줄만 오류 표시 |
| 상태 공란 | 오류 상태 · 총 0 | 오류 상태 · 총 0 | 누락을 응모완료로 추정하지 않음 |
| 날짜 오류 한 줄과 정상 한 줄 | 오류 발표일 / 피드 reading-winter · 총 1 | 오류 발표일 / 피드 reading-winter · 총 1 | 정상 1건 저장 대상 |
| JSON 객체가 아닌 줄과 정상 줄 | 오류 행사 정보 / 피드 reading-winter · 총 1 | 오류 행사 정보 / 피드 reading-winter · 총 1 | 잘못된 객체만 오류 처리 |
| 피드 밖 당첨 결과만 전송 | 직접 추가 won · 총 1 | 직접 추가 won · 총 1 | 새 당첨 기록 생성 |
| 피드 밖 낙첨 결과만 전송 | 직접 추가 lost · 총 1 | 직접 추가 lost · 총 1 | 새 낙첨 기록 생성 |
| 하나의 묶음에 낙첨과 당첨 충돌 | 직접 추가 lost / 오류 상태 · 총 1 | 직접 추가 lost / 오류 상태 · 총 1 | 첫 결과만 반영하고 상태 오류 |
| 동일 코드의 두 에이전트와 별도 묶음 | 피드 reading-winter / 그대로 · 총 1 | 피드 reading-winter / 그대로 · 총 1 | 재전송 1건 유지 |
| 피드 밖 행사 다음 날 재전송 | 직접 추가 / 직접 추가 · 총 1 | 직접 추가 / 직접 추가 · 총 1 | 같은 공고로 합치고 비어 있던 응모일만 채움 |
| 다른 묶음에서 낙첨→당첨 정정 | 직접 추가 lost / 직접 추가 won 확인 필요 · 총 1 | 직접 추가 lost / 직접 추가 won 확인 필요 · 총 1 | 사용자 확인을 보여 주고 반영 시 당첨으로 갱신 |
| 직접 고친 낙첨 및 주소 충돌 혼합 | 그대로 / 확인 필요 행사 맞추기 · 총 1 · ACK 0 | 그대로 / 확인 필요 행사 맞추기 · 총 1 · ACK 0 | 직접 수정 보호와 묶음 보류 |
