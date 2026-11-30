from datetime import datetime
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cycle_publish import compose, configs, slot_expired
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
        self.assertEqual(set(removals), {"closed-sns", "clock-expired-sns", "waiting", "announced", "old"})
        self.assertEqual(due, ["waiting", "old"])

    def test_unmodified_catalogs_round_trip(self):
        baseline = configs(ROOT)
        prior = public_events(ROOT)
        result = compose(baseline, prior, {}, self.moment.isoformat())
        expected = {key for key, row in prior.items() if not slot_expired(row, self.moment)}
        self.assertEqual({row["id"] for row in result["full"]["events"]}, expected)
        self.assertTrue(all(len(result[group]["events"]) <= 80 for group in ("public", "company", "instagram", "sns")))
        canonical = {row["id"]: row for row in result["full"]["events"]}
        self.assertEqual(compose(result, canonical, {}, self.moment.isoformat()), result)

    def test_all_rows_survive_the_next_cycle_beyond_the_legacy_limit(self):
        baseline = configs(ROOT)
        template = next(row for row in baseline["full"]["events"] if row.get("source") == "public"
                        and "instagram.com" not in row["referenceUrl"])
        rows = {f"test-event-{index}": {**template, "id": f"test-event-{index}", "title": f"시험 행사 {index}",
                "referenceUrl": template["referenceUrl"].split("?")[0] + f"?test_event={index}",
                "deadline": "2026-12-31", "entryUrl": None} for index in range(120)}
        for row in rows.values():
            row.pop("image", None)
        first = compose(baseline, rows, {}, self.moment.isoformat())
        self.assertEqual(len(first["sns"]["events"]), 80)
        self.assertEqual(len(first["full"]["events"]), 120)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for group, name in (("sns", "catalog-v4.json"), ("full", "catalog-v5.json")):
                (root / name).write_text(json.dumps(first[group]), encoding="utf-8")
            restored = public_events(root)
            self.assertEqual(len(restored), 120)
            second = compose(first, restored, {}, "2026-11-30T10:00:00+09:00")
        self.assertEqual(second, first)

    def test_a_no_change_cycle_creates_a_missing_v5_and_stages_all_five(self):
        source = configs(ROOT)
        moment = datetime(2026, 11, 29, 20, tzinfo=KST)
        row = next(row for row in source["full"]["events"] if row.get("source") == "public"
                   and "instagram.com" not in row["referenceUrl"] and not slot_expired(row, moment))
        initial = compose(source, {row["id"]: row}, {}, moment.isoformat())
        prior = {row["id"]: initial["full"]["events"][0]}
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary)
            (stage / "log").mkdir()
            with patch.object(cycle, "configs", return_value=initial), \
                    patch.object(cycle, "public_events", return_value=prior), \
                    patch.object(cycle, "read_json", return_value={"company": True}), \
                    patch.object(cycle, "now", return_value=moment), \
                    patch.object(cycle, "stage_and_review", return_value={}), \
                    patch.object(cycle, "integrate") as integrate, \
                    patch.object(cycle, "git", return_value="a" * 40) as git, \
                    patch.object(cycle, "publisher", return_value="a" * 40), \
                    patch.object(cycle, "hashes", return_value={}), patch.object(cycle, "check_live"):
                cycle.execute(ROOT, stage, stage / "db", stage, stage, stage / "journal", "20261129-2000",
                              "test", moment, {}, [], {})
                integrate.assert_called_once()
                staged = next(call.args for call in git.call_args_list if call.args[1] == "add")
                self.assertIn("catalog-v5.json", staged)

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
