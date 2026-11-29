from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import tempfile
import unittest

from ledger import add_rows, connect, expire, iso, KST, pending, read_lines, change_status, source_report, link


class LedgerTests(unittest.TestCase):
    def test_contract(self):
        moment = datetime(2026, 11, 29, 20, tzinfo=KST)
        event = {"source_type": "search", "source_name": "검색", "source_url": "https://example.org/list",
                 "official_url": None, "title": "독자 퀴즈", "organizer": "주최", "deadline": "2026-12-01",
                 "found_at": iso(moment), "snippet": ""}
        rows, errors = read_lines(io.StringIO(json.dumps(event) + "\n{bad\n"))
        self.assertEqual([error["line"] for error in errors], [2])
        with tempfile.TemporaryDirectory() as temporary, connect(Path(temporary) / "ledger.sqlite") as db:
            result, = add_rows(db, rows, moment)
            self.assertTrue(result["recorded"])
            self.assertFalse(add_rows(db, rows, moment)[0]["recorded"])
            self.assertEqual(pending(db, moment)[0]["id"], result["id"])
            change_status(db, result["id"], "뺌", "원문 미확인", moment)
            self.assertFalse(pending(db, moment))
            official = dict(rows[0], official_url="https://example.org/quiz")
            self.assertTrue(add_rows(db, [official], moment)[0]['duplicate'])
            self.assertEqual(pending(db, moment)[0]['status'], '새로')


    def test_next_cycle_and_seven_day_expiry(self):
        moment = datetime(2026, 11, 29, 20, tzinfo=KST)
        event = {"source_type": "aggregator", "source_name": "모음", "source_url": "https://example.org/a",
                 "official_url": None, "title": "설문", "organizer": None, "deadline": None,
                 "found_at": iso(moment), "snippet": ""}
        with tempfile.TemporaryDirectory() as temporary, connect(Path(temporary) / "ledger.sqlite") as db:
            first, = add_rows(db, [event], moment, "test")
            candidate = first["id"]
            for days in (0, 1, 6):
                current = moment + timedelta(days=days)
                change_status(db, candidate, "원문찾는중", "공고 미확인", current, "test")
                self.assertFalse(pending(db, current))
                self.assertEqual(pending(db, current + timedelta(minutes=1))[0]["id"], candidate)
            expired = moment + timedelta(days=7)
            self.assertEqual(expire(db, expired, "test"), 1)
            self.assertEqual(source_report(db, cycle="test")[0]["뺌 · 7일 동안 공식 원문 미발견"], 1)
            self.assertFalse(pending(db, expired))
            with self.assertRaises(ValueError):
                change_status(db, candidate, "새로", None, expired)
            rediscovered = dict(event, found_at=iso(expired), official_url="https://office.go.kr/notice")
            self.assertEqual(add_rows(db, [rediscovered], expired, "new")[0]["id"], candidate)
            change_status(db, candidate, "검증중", None, expired, "new")
            link(db, candidate, "official-survey", expired, "new")
            self.assertEqual(source_report(db, cycle="new")[0]["실음"], 1)

    def test_kst_deadline_expires_after_end_of_day(self):
        moment = datetime(2026, 11, 29, 23, 59, tzinfo=KST)
        event = {"source_type": "public", "source_name": "기관", "source_url": "https://example.org/a",
                 "official_url": None, "title": "설문", "organizer": "기관", "deadline": "2026-11-29",
                 "found_at": iso(moment), "snippet": ""}
        with tempfile.TemporaryDirectory() as temporary, connect(Path(temporary) / "ledger.sqlite") as db:
            add_rows(db, [event], moment)
            self.assertEqual(expire(db, moment), 0)
            self.assertEqual(expire(db, moment + timedelta(minutes=1)), 1)
            self.assertFalse(pending(db, moment + timedelta(minutes=1)))


if __name__ == "__main__":
    unittest.main()
