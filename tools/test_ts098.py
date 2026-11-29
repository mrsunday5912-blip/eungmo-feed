"""The feed identity cases from the TS-098 case table."""

from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import tempfile
import unittest

from ledger import add_rows, connect, iso, KST, match_candidate, read_lines

URL = "https://library.example.go.kr/Notice/Reading?event=2026"
FORM = "https://form.naver.com/response/winter2026"
TITLE = "Winter 독서 퀴즈"
ORG = "국가통계포털(KOSIS)"
DATE = "2026-12-15"
NEXT = "2026-12-31"


def row(url=URL, title=TITLE, organizer=ORG, deadline=DATE, **extras):
    return dict(official_url=url, title=title, organizer=organizer, deadline=deadline, **extras)


def observation(**values):
    moment = datetime(2026, 11, 29, tzinfo=KST)
    return {"source_type": "search", "source_name": "검색", "source_url": "https://search.example/list/1",
            "found_at": iso(moment), "snippet": "", **row(), **values}


class MatchingCases(unittest.TestCase):
    def test_url_and_name_cases(self):
        published = row(feed_id="reading-winter", entry_url=FORM)
        second = row(url=URL.replace("2026", "2027"), deadline=NEXT, feed_id="reading-winter-second")
        lowercase = row(url=URL.replace("Notice/Reading", "notice/reading"), title="다른 행사",
                        organizer="다른 기관", feed_id="lowercase-reading")
        variants = [
            ("표준 공고 URL", URL),
            ("http 스킴", URL.replace("https:", "http:")),
            ("http 기본 포트 :80", URL.replace("https:", "http:").replace(".kr/", ".kr:80/")),
            ("HTTPS 대문자", URL.replace("https:", "HTTPS:")),
            ("도메인 대문자", URL.replace("library.example.go.kr", "LIBRARY.Example.GO.KR")),
            ("끝 슬래시", URL.replace("Reading?", "Reading/?")),
            ("www 호스트", URL.replace("://", "://www.")),
            ("m 호스트", URL.replace("://", "://m.")),
            ("공백을 두른 URL", "  " + URL + " "),
            ("경로 대소문자와 같은 이름·기관", lowercase["official_url"]),
            ("utm_source·UTM_MEDIUM", URL + "&utm_source=a&UTM_MEDIUM=b"),
            ("fbclid", URL + "&fbclid=a"),
            ("gclid·msclkid", URL + "&gclid=a&msclkid=b"),
            ("igsh·ttclid·wbraid", URL + "&igsh=a&ttclid=b&wbraid=c"),
            ("쿼리 순서 역전", URL.replace("?event=2026", "?utm_source=a&event=2026")),
            ("정확한 피드 응모 링크", FORM),
        ]
        for case, address in variants:
            with self.subTest(case=case):
                self.assertEqual(match_candidate(row(url=address), [published]), (published, None))
        sorted_ref = row(url=URL + "&board=community", feed_id="reading-winter")
        with self.subTest(case="쿼리 순서 역전 · 식별 쿼리 두 개"):
            incoming = row(url=URL.replace("?event=2026", "?board=community&event=2026"))
            self.assertEqual(match_candidate(incoming, [sorted_ref]), (sorted_ref, None))
        with self.subTest(case="경로 대소문자와 별도 실제 공고"):
            self.assertEqual(match_candidate(lowercase, [published, lowercase]), (lowercase, None))
        names = [
            ("제목 앞뒤 공백", " " + TITLE + " ", ORG),
            ("제목 겹친 공백", "Winter    독서   퀴즈", ORG),
            ("제목 머리말 [이벤트]", "[이벤트] " + TITLE, ORG),
            ("제목 괄호", "Winter (독서 퀴즈)", ORG),
            ("제목 이모지·변형 선택자", TITLE + " ☀️", ORG),
            ("전각 영어와 대괄호", "［이벤트］Ｗｉｎｔｅｒ 독서 퀴즈", ORG),
            ("KOSIS 기관 약칭", TITLE, "KOSIS"),
        ]
        for case, title, org in names:
            with self.subTest(case=case):
                self.assertEqual(match_candidate(row(None, title, org), [published]), (published, None))
        ministry = row(organizer="행정안전부", feed_id="reading-winter")
        with self.subTest(case="행안부 기관 약칭"):
            self.assertEqual(match_candidate(row(None, organizer="행안부"), [ministry]), (ministry, None))
        short = "https://bit.ly/reading"
        matches = [
            ("단축 URL과 확인된 행사ID", row(short, deadline=None), [published], "reading-winter", published),
            ("단축 URL과 같은 공식 일정·이름·기관", row(short), [published], None, published),
            ("서로 다른 기관", row(None, organizer="다른 기관"), [published], None, None),
            ("같은 제목·날짜가 다른 두 회차", row(None, deadline=NEXT), [published, second], None, second),
            ("같은 제목이지만 다른 마감일의 피드 밖 두 회차", row(None, deadline=NEXT), [row(None)], None, None),
            ("1차·2차 제목 보존", row(None, title=TITLE + " 2차"), [row(None, title=TITLE + " 1차")], None, None),
            ("피드 행사ID만 있음", row(None, "", None, None), [published], "reading-winter", published),
            ("기관·날짜 공란·정확한 공고 URL", row(URL, organizer=None, deadline=None), [published], None, published),
        ]
        for case, incoming, candidates, explicit, expected in matches:
            with self.subTest(case=case):
                self.assertEqual(match_candidate(incoming, candidates, explicit), (expected, None))
        holds = [
            ("식별 쿼리 값 변경", row(URL.replace("2026", "42")), [published], None),
            ("의미 있는 ref 값", row(URL + "&ref=42"), [published], None),
            ("미확인 단축 URL", row(short, deadline=None), [published], None),
            ("같은 제목·일정 공란인 두 회차", row(None, deadline=None), [published, second], None),
            ("한 URL을 재사용한 두 회차", row(URL, deadline=None), [published, {**second, "official_url": URL}], None),
            ("URL과 다른 피드 행사ID", row(), [published, second], "reading-winter-second"),
            ("현재 피드에 없는 ID", row(), [published], "missing"),
            ("직접 고친 낙첨 및 주소 충돌 혼합", row(), [published, second], "reading-winter-second"),
        ]
        for case, incoming, candidates, explicit in holds:
            with self.subTest(case=case):
                candidate, issue = match_candidate(incoming, candidates, explicit)
                self.assertIsNone(candidate)
                self.assertTrue(issue)

    def test_repeated_records_and_bad_input(self):
        moment = datetime(2026, 11, 29, tzinfo=KST)
        for case, invalid in [("2026.12.15 날짜 형식", observation(deadline="2026.12.15")),
                              ("존재하지 않는 날짜", observation(deadline="2026-02-31")),
                              ("날짜 오류 한 줄과 정상 한 줄", observation(deadline="2026-99-01")),
                              ("JSON 객체가 아닌 줄과 정상 줄", "행사")]:
            with self.subTest(case=case):
                rows, errors = read_lines(io.StringIO("\n".join(map(json.dumps, [invalid, observation()]))))
                self.assertEqual(len(rows), 1)
                self.assertEqual([error["line"] for error in errors], [1])
        for case, other in [
            ("같은 묶음에 동일한 행사 두 줄", observation()),
            ("동일 코드의 두 에이전트와 별도 묶음", observation(source_name="두 번째 수집기")),
            ("피드 밖 행사 다음 날 재전송", observation(found_at=iso(moment + timedelta(days=1)))),
        ]:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temporary, connect(
                    Path(temporary) / "ledger.sqlite") as db:
                first, repeat = add_rows(db, [observation(), other], moment)
                self.assertEqual(first["id"], repeat["id"])
                self.assertTrue(repeat["duplicate"])
                self.assertEqual(db.execute("SELECT count(*) FROM candidate").fetchone()[0], 1)
