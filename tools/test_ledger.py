from datetime import datetime
import io
import json
from pathlib import Path
import tempfile
import unittest

from ledger import add_rows, connect, expire, iso, KST, pending, read_lines, change_status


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
            self.assertTrue(add_rows(db, [official], moment)[0]["duplicate"])


if __name__ == "__main__":
    unittest.main()
