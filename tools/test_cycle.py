from datetime import datetime
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cycle_publish import compose, configs
from cycle_verify import parse_review
from ledger import KST, ROOT, connect, public_events

SPEC = importlib.util.spec_from_file_location("run_cycle", ROOT / "tools" / "run-cycle.py")
cycle = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cycle)


class CycleTests(unittest.TestCase):
    def setUp(self):
        self.moment = datetime(2026, 11, 29, 20, tzinfo=KST)

    def test_existing_data_lifecycle(self):
        base = {"deadline": "2026-11-28", "deadlineTime": None, "announcementDate": None, "resultUrl": None}
        rows = {"closed-sns": dict(base, source="sns"),
                "waiting": dict(base, announcementDate="2026-12-08"),
                "announced": dict(base, resultUrl="https://example.go.kr/result", announcementDate="2026-10-01"),
                "old": dict(base, announcementDate="2026-09-30"),
                "clock-expired-sns": dict(base, source="sns", deadline="2026-11-29", deadlineTime="19:59"),
                "clock-active-sns": dict(base, source="sns", deadline="2026-11-29", deadlineTime="20:00")}
        removals, due = cycle.maintenance(rows, self.moment)
        self.assertEqual(set(removals), {"closed-sns", "clock-expired-sns", "old"})
        self.assertEqual(due, ["waiting"])

    def test_unmodified_catalogs_round_trip(self):
        baseline = configs(ROOT)
        self.assertEqual(compose(baseline, public_events(ROOT), {}, self.moment.isoformat()), baseline)

    def test_review_requires_all_events_and_correct_result(self):
        event = {"id": "event", "entryUrl": "https://example.go.kr/form"}
        for result in (
            {"state": "error", "events": []},
            {"state": "complete", "events": []},
            {"state": "complete", "events": [{"id": "event", "status": "OK_WITHOUT_ENTRY",
                                               "reason": "entry_url_unverified", "fields": ["deadline"]}]},
        ):
            with self.subTest(result=result), self.assertRaises(ValueError):
                parse_review(result, [event])
        verified = {"id": "event", "status": "OK_WITHOUT_ENTRY",
                    "reason": "entry_url_unverified", "fields": ["entryUrl"]}
        self.assertEqual(parse_review({"state": "complete", "events": [verified]}, [event]), {"event": verified})

    def test_review_failure_never_calls_publish_or_integrate(self):
        with tempfile.TemporaryDirectory() as temporary:
            private = Path(temporary)
            journal = private / "journal"
            with patch.object(cycle, "stage_and_review", side_effect=ValueError("verifier failed")), \
                    patch.object(cycle, "publisher") as publish, patch.object(cycle, "integrate") as integrate:
                with self.assertRaisesRegex(ValueError, "verifier failed"):
                    cycle.execute(ROOT, ROOT, private / "db", private, private, journal, "20261129-2000",
                                  "test", self.moment, {}, [], {})
                publish.assert_not_called()
                integrate.assert_not_called()
                self.assertFalse(journal.exists())

    def test_publish_failure_preserves_journal_without_linking(self):
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary) / "stage"
            stage.mkdir()
            db_path = stage.parent / "db"
            journal = stage.parent / "journal"
            (stage / "log").mkdir()
            prior = public_events(ROOT)
            first = next(iter(prior))
            with patch.object(cycle, "stage_and_review", return_value={}), \
                    patch.object(cycle, "configs", return_value=configs(ROOT)), \
                    patch.object(cycle, "public_events", return_value=prior), \
                    patch.object(cycle, "read_json", return_value={"company": True}), \
                    patch.object(cycle, "maintenance", return_value=({first: "마감"}, [])), \
                    patch.object(cycle, "integrate"), \
                    patch.object(cycle, "git", return_value="a" * 40), \
                    patch.object(cycle, "publisher", side_effect=ValueError("publish failed")):
                with self.assertRaisesRegex(ValueError, "publish failed"):
                    cycle.execute(ROOT, stage, db_path, stage.parent, stage.parent, journal, "20261129-2000",
                                  "test", self.moment, {}, [], {})
                self.assertTrue(journal.exists())
                with connect(db_path) as db:
                    self.assertEqual(db.execute("SELECT status FROM candidate WHERE feed_id=?", (first,)).fetchone()[0],
                                     "게시됨")
