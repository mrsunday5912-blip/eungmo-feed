"""Ingest, review, publish and report one Eungmo feed cycle."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from uuid import uuid4

from cycle_evidence import capture_event, host, official_host
from cycle_publish import (check_live, checkout, compose, configs, git, hashes, integrate,
                           layer, publisher, run, slot_expired, sync_remote, validate_drafts, copy_images)
from cycle_verify import review, write_json
from ledger import (DEFAULT, ROOT, SOURCES, add_rows, change_status, connect, expire, iso,
                    link, match_candidate, now, parse_day, path_for_db, pending, public_events,
                    read_json, read_lines, seed, source_report, url_keys)

EVENT_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


@contextmanager
def cycle_lock(path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        try:
            if os.name == "nt":
                import msvcrt
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError("another feed cycle is running") from error
        yield


def read_plan(path):
    plan = read_json(path) if path else {}
    if not isinstance(plan, dict) or set(plan) - {"scans", "candidates", "updates", "notes"}:
        raise ValueError("invalid plan object")
    for key in ("scans", "candidates", "updates"):
        if not isinstance(plan.get(key, []), list) or any(not isinstance(row, dict) for row in plan.get(key, [])):
            raise ValueError(f"plan {key} must contain objects")
    scans = set()
    for row in plan.get("scans", []):
        key = row.get("source_type"), row.get("source_name")
        if (key[0] not in SOURCES or not isinstance(key[1], str) or not key[1].strip()
                or type(row.get("scanned")) is not int or row["scanned"] < 0 or key in scans):
            raise ValueError("scan requires distinct source_type, source_name, and nonnegative scanned")
        scans.add(key)
    if not isinstance(plan.get("notes", []), list) or any(not isinstance(line, str) for line in plan.get("notes", [])):
        raise ValueError("plan notes must be a list of strings")
    return plan


def maintenance(events, moment):
    removals = {}
    check = []
    for feed_id, event in events.items():
        if not slot_expired(event, moment):
            continue
        removals[feed_id] = "SNS 접수 마감" if event.get("source") == "sns" else "접수 마감"
        if not event.get("resultUrl") and not event.get("source") == "sns":
            check.append(feed_id)
    return removals, check


def feed_identity(event):
    return {"official_url": event["referenceUrl"], "title": event["title"], "organizer": event["organizer"],
            "deadline": event["deadline"], "announcement_date": event.get("announcementDate"),
            "entry_url": event.get("entryUrl"), "feed_id": event["id"]}


def bootstrap(db, prior, moment):
    if seed(db, prior, iso(moment)):
        return
    for event in prior.values():
        fields = (event["referenceUrl"], event.get("entryUrl"), event["title"], event["organizer"],
                  event["deadline"], event.get("announcementDate"))
        if db.execute("SELECT 1 FROM candidate WHERE feed_id=?", (event["id"],)).fetchone():
            db.execute("""UPDATE candidate SET official_url=?,entry_url=?,title=?,organizer=?,deadline=?,
                announcement_date=?,status='게시됨',reason=NULL WHERE feed_id=?""", (*fields, event["id"]))
            continue
        rows = [dict(row) for row in db.execute("SELECT * FROM candidate WHERE status<>'확인필요'")]
        matched, reason = match_candidate(feed_identity(event), rows)
        if matched and not matched["feed_id"] and not reason:
            db.execute("""UPDATE candidate SET official_url=?,entry_url=?,title=?,organizer=?,deadline=?,
                announcement_date=?,status='게시됨',reason=NULL,feed_id=? WHERE id=?""",
                (*fields, event["id"], matched["id"]))
        else:
            db.execute("""INSERT INTO candidate
                (official_url,entry_url,title,organizer,deadline,announcement_date,status,first_seen,last_seen,feed_id)
                VALUES (?,?,?,?,?,?,'게시됨',?,?,?)""", (*fields, iso(moment), iso(moment), event["id"]))


def candidate_ref(row, ids):
    if "candidate_id" in row and "line" in row:
        raise ValueError("use one of candidate_id and line")
    if "line" in row:
        number = row["line"]
        if type(number) is not int or not 1 <= number <= len(ids):
            raise ValueError("candidate line is outside the nonblank JSONL input")
        return ids[number - 1]
    if type(row.get("candidate_id")) is not int:
        raise ValueError("candidate decision needs candidate_id or line")
    return row["candidate_id"]


def prepare(db, plan, ids, current, moment, cycle, company_enabled):
    queue = {row["id"]: row for row in pending(db, moment)}
    sent = set()
    proposals = {}
    private_companies = []
    for row in plan.get("candidates", []):
        candidate_id = candidate_ref(row, ids)
        if candidate_id in sent:
            raise ValueError(f"candidate {candidate_id} has repeated decisions")
        sent.add(candidate_id)
        if candidate_id not in queue:
            status = db.execute("SELECT status FROM candidate WHERE id=?", (candidate_id,)).fetchone()
            if status and status[0] in {"게시됨", "마감지남", "확인필요", "뺌", "원문찾는중"}:
                continue
            raise ValueError(f"candidate {candidate_id} is not ready for this cycle")
        candidate = queue[candidate_id]
        if "event" not in row:
            status = row.get("status")
            if status not in {"원문찾는중", "뺌", "확인필요"}:
                raise ValueError("candidate requires an event or a research decision")
            change_status(db, candidate_id, status, row.get("reason"), moment, cycle)
            continue
        event = row["event"].copy()
        feed_id = event.get("id")
        if not isinstance(feed_id, str) or not EVENT_ID.fullmatch(feed_id):
            raise ValueError("invalid public event ID")
        if feed_id in current or feed_id in proposals or db.execute(
                "SELECT 1 FROM candidate WHERE feed_id=?", (feed_id,)).fetchone():
            raise ValueError(f"feed ID already used: {feed_id}")
        if (not candidate["official_url"] or host(event["referenceUrl"]) != host(candidate["official_url"]) or
                url_keys(event["referenceUrl"])[0] != url_keys(candidate["official_url"])[0]):
            raise ValueError(f"candidate {candidate_id} does not point to that official notice")
        if event.get("startDate") and parse_day(event["startDate"]) > moment.date():
            continue
        if not event.get("deadline") or slot_expired(event, moment):
            raise ValueError(f"new event {feed_id} must have a confirmed open deadline")
        others = [dict(item) for item in db.execute(
            "SELECT * FROM candidate WHERE id<>? AND status<>'확인필요'", (candidate_id,))]
        others.extend(feed_identity(change["event"]) for change in proposals.values()
                      if change.get("candidate_id") != candidate_id)
        identity = feed_identity(event)
        matched, conflict = match_candidate(identity, [candidate])
        another, another_conflict = match_candidate(identity, others)
        if not matched or conflict or another or another_conflict:
            change_status(db, candidate_id, "확인필요",
                          conflict or another_conflict or "정리한 공고가 기존 행사 또는 후보와 충돌", moment, cycle)
            continue
        event["firstPublishedOn"] = moment.date().isoformat()
        event["verifiedAt"] = moment.date().isoformat()
        reason = None
        if layer(event) == 'company' and not company_enabled:
            reason = '기업 공개 스위치 꺼짐'
            private_companies.append(feed_id)
        change_status(db, candidate_id, '검증중', reason, moment, cycle)
        proposals[feed_id] = dict(row, event=event, candidate_id=candidate_id)
    for row in plan.get("updates", []):
        feed_id, changes = row.get("feed_id"), row.get("changes")
        allowed = {"title", "prize", "startDate", "deadline", "deadlineTime", "announcementDate",
                   "announcementMethod", "rules", "announcementUrl", "resultUrl", "entryUrl"}
        if feed_id not in current or feed_id in proposals or not isinstance(changes, dict) or set(changes) - allowed:
            raise ValueError("invalid update for an existing event")
        before = current[feed_id]
        if all(before.get(field) == value for field, value in changes.items()):
            continue
        if changes.get("resultUrl") and not changes.get("announcementDate") and not before.get("announcementDate"):
            raise ValueError("a result URL needs the official announcement date")
        event = {**before, **changes, 'verifiedAt': moment.date().isoformat()}
        proposals[feed_id] = dict(row, event=event, candidate_id=None)
    return proposals, private_companies


def approved_hosts(catalogs, item):
    event = item["event"]
    group = layer(event)
    homes = catalogs["company"]["companyHosts"].get(event["organizer"], []) if group == "company" else []
    eligible = set(homes) | {official_host(url) for url in item.get("officialHosts", [])}
    if group == "public":
        eligible.add(official_host(event["referenceUrl"]))
    elif group == "instagram":
        eligible.add(official_host(item["officialSocial"]["evidenceUrl"]))
    elif group == "sns" and event["sns"]["evidenceKind"] == "official-site":
        eligible.add(official_host(event["sns"]["evidenceUrl"]))
    for field in ("announcementUrl", "resultUrl"):
        if event.get(field) and official_host(event[field]) not in eligible:
            raise ValueError(f"{event['id']}: {field} requires a confirmed organizer host")
    if group == "company" and official_host(event["referenceUrl"]) not in eligible:
        raise ValueError("company notice requires the organizer's documented HTTPS host")
    return eligible


def stage_and_review(root, audit, catalog, events, proposals, source_root, stamp, moment):
    options = ["--sources", str(source_root), stamp]
    if proposals:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as playwright, playwright.chromium.launch(headless=True) as browser:
            for feed_id, item in proposals.items():
                event = item["event"]
                group = layer(event)
                if group == 'instagram' and 'officialSocial' not in item:
                    proof = next((row for row in catalog['full']['officialSocial']
                                  if event['referenceUrl'] in row['postUrls']), None)
                    if proof:
                        item['officialSocial'] = {key: proof[key] for key in ('organizer', 'accountUrl', 'evidenceUrl')}
                    else:
                        raise ValueError('official Instagram account evidence is required')
                capture_event(browser, event, group, item, approved_hosts(catalog, item), source_root, stamp)
                if item["candidate_id"] is not None:
                    proof = (source_root / feed_id / f"{stamp}-official-social.png"
                             if group == "sns" and event["sns"]["evidenceKind"] == "platform-verification" else None)
                    copy_images(root, event, proof)
    drafts = compose(catalog, {**events, **{key: item["event"] for key, item in proposals.items()}},
                     proposals, moment.isoformat(timespec="seconds"))
    validate_drafts(root, audit, drafts, options)
    answers = {}
    for group, candidate in drafts.items():
        if group == "full":
            continue
        candidate = {**candidate, "officialHosts": drafts["full"]["officialHosts"]}
        if group != "public":
            candidate["companyHosts"] = drafts["full"]["companyHosts"]
        if group in {"instagram", "sns"}:
            candidate["officialSocial"] = drafts["full"]["officialSocial"]
        review_events = [item["event"] for item in proposals.values() if layer(item["event"]) == group]
        if not review_events:
            continue
        if group == "public":
            review_events = [{key: val for key, val in event.items() if key != "source"} for event in review_events]
        for offset in range(0, len(review_events), 80):
            request = {"version": 1, "stamp": stamp, "source_root": str(source_root), "workdir": str(root),
                       "catalog": {**candidate, "events": review_events[offset:offset + 80]}}
            batch = audit / f"review-{group}-{offset // 80 + 1}"
            batch.mkdir(exist_ok=True)
            answers.update(review(request, batch))
    return answers


def path_if_present(explicit, default):
    return path_for_db(explicit) if explicit else default if default.is_file() else None


def report(work, db_path, audit, cycle, stamp, mode, plan, details):
    with connect(db_path) as db:
        sources = source_report(db, cycle=cycle)
        details["research_pending"] = db.execute("""SELECT count(*) FROM candidate
            WHERE status IN ('새로','원문찾는중','검증중')""").fetchone()[0]
    data = {(row["source_type"], row["source_name"]): row for row in sources}
    for row in plan.get("scans", []):
        key = row["source_type"], row["source_name"]
        item = data.setdefault(key, {"source_type": key[0], "source_name": key[1]})
        item["훑은 수"] = row["scanned"]
    report_root = work / "reports"
    report_root.mkdir(exist_ok=True)
    write_json(report_root / f"{cycle}.json", {"stamp": iso(now()), "scans": plan.get("scans", []), **details})
    target = work / f"{stamp}.md"
    if target.exists():
        target = work / f"{cycle}.md"
    lines = [details["headline"], "", f"# 응모노트 {mode} 회차", "",
             "| 출처 | 훑은 수 | 후보 | 중복 | 원문 못 찾음 | 뺌 | 확인필요 | 실음 |",
             "| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: |"]
    for _, row in sorted(data.items()):
        reasons = ", ".join(f"{k[4:]} {v}" for k, v in row.items() if k.startswith("뺌 · "))
        name = row["source_name"].replace("|", "\\|").replace("\n", " ")
        numbers = [row.get(key, 0) for key in ("후보", "중복", "원문 못 찾음", "확인필요", "실음")]
        cells = [row.get("훑은 수", "미집계"), *numbers[:3], reasons or "0", *numbers[3:]]
        lines.append(f"| {name} ({row['source_type']}) | " + " | ".join(map(str, cells)) + " |")
    lines.extend(["", f"- 검사 기록 폴더 {audit}"])
    for key, label in (("revision", "게시 커밋 및 반영 확인"), ("changes", "신규·수정·내림"),
                       ("verification", "행사별 2차 판정"), ("awaiting_results", "발표 확인 대상"),
                       ("private", "기업 공개 대기"), ("research_pending", "다음 회차 후보")):
        if details.get(key):
            value = details[key]
            lines.append(f"- {label} " + (value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)))
    if plan.get("notes"):
        lines.extend(["", *("- " + note for note in plan["notes"])])
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def finish(db_path, journal, data):
    with connect(db_path) as db:
        for candidate_id, feed_id in data["links"]:
            link(db, candidate_id, feed_id, now(), data["cycle"])
        for feed_id, reason in data["removals"].items():
            db.execute("UPDATE candidate SET status='마감지남',reason=? WHERE feed_id=?", (reason, feed_id))
    journal.unlink(missing_ok=True)


def recover(root, stage, db_path, journal):
    if not journal.exists():
        return
    data = read_json(journal)
    pushed = run(root, "git", "merge-base", "--is-ancestor", data["revision"], "origin/main", check=False)
    if pushed.returncode == 0:
        revision = publisher(stage, False)
        check_live(revision, hashes(stage))
        actual = public_events(stage)
        data["links"] = [(candidate, feed_id) for candidate, feed_id in data["links"]
                         if feed_id in actual and actual[feed_id] == data["entries"][feed_id]]
        data["removals"] = {key: value for key, value in data["removals"].items() if key not in actual}
        finish(db_path, journal, data)
    else:
        # The previous commit never reached main. An input can be restaged.
        journal.unlink()


def execute(root, stage, db_path, source_root, audit, journal, stamp, cycle, moment, plan, sightings, details):
    recover(root, stage, db_path, journal)
    catalog = configs(stage)
    prior = public_events(stage)
    company_enabled = read_json(stage / "feed-settings.json")["company"]
    if not isinstance(company_enabled, bool):
        raise ValueError("feed-settings company must be Boolean")
    with connect(db_path) as db:
        bootstrap(db, prior, moment)
        db.execute("UPDATE sighting SET cycle=? WHERE cycle IS NULL", (cycle,))
        ids = [row["id"] for row in add_rows(db, sightings, moment, cycle)]
        expire(db, moment, cycle)
        proposals, private_companies = prepare(db, plan, ids, prior, moment, cycle, company_enabled)
        details["private"] = private_companies
    removals, _ = maintenance(prior, moment)
    draft_events = {key: value for key, value in prior.items() if key not in removals or key in proposals}
    answers = stage_and_review(stage, audit, catalog, draft_events, proposals, source_root, stamp, moment)
    details["verification"] = answers
    approved = {}
    with connect(db_path) as db:
        for feed_id, row in answers.items():
            proposal = proposals[feed_id]
            candidate_id = proposal["candidate_id"]
            if row["status"] == "FAIL":
                if candidate_id is not None:
                    status = "원문찾는중" if row["reason"] == "source_unavailable" else "뺌" if row["reason"] == "ineligible" else "확인필요"
                    change_status(db, candidate_id, status, row["reason"], moment, cycle)
                continue
            if row["status"] == "OK_WITHOUT_ENTRY":
                proposal["event"]["entryUrl"] = None
            approved[feed_id] = proposal
    final = {**prior, **{key: item["event"] for key, item in approved.items()}}
    publish_time = now()
    closed_new = [key for key, item in approved.items()
                  if item["candidate_id"] is not None and slot_expired(item["event"], publish_time)]
    if closed_new:
        raise ValueError("deadline passed during review: " + ", ".join(closed_new))
    removals, checks = maintenance(final, publish_time)
    details["awaiting_results"] = checks
    if not company_enabled:
        removals.update({key: "기업 공개 스위치 꺼짐" for key, event in final.items() if layer(event) == "company"})
    for key in removals:
        final.pop(key)
    approved_public = {key: item for key, item in approved.items() if key in final}
    drafts = compose(catalog, final, approved_public, publish_time.isoformat(timespec="seconds"))
    final = {event["id"]: event for event in drafts["full"]["events"]}
    approved_public = {key: item for key, item in approved_public.items() if key in final}
    counts = {"신규": [key for key in final if key not in prior],
              "수정": [key for key in final if key in prior and final[key] != prior[key]],
              "내림": [key for key in prior if key not in final]}
    details["changes"] = {key: {feed_id: {"title": (final.get(feed_id) or prior[feed_id])["title"],
                                         "organizer": (final.get(feed_id) or prior[feed_id])["organizer"],
                                         "url": (final.get(feed_id) or prior[feed_id])["referenceUrl"]}
                               for feed_id in ids} for key, ids in counts.items()}
    if not any(counts.values()) and (stage / "catalog-v5.json").is_file():
        revision = publisher(stage, False)
        check_live(revision, hashes(stage))
        details.update(headline="바뀐 것 없음 · GitHub와 Cloudflare 응답 확인", revision=revision)
        return
    options = ["--sources", str(source_root), stamp]
    integrate(stage, audit, catalog, drafts, options, company_enabled)
    images = []
    for feed_id in counts["신규"]:
        item = proposals[feed_id]["event"]
        images.extend(item["image"][size] for size in ("wide", "square"))
        if item.get("sns", {}).get("evidenceKind") == "platform-verification":
            images.append(f"images/{feed_id}-verification.webp")
    line = " · ".join(f"{key} {len(value)}" for key, value in counts.items())
    log = f"log/{stamp[:4]}-{stamp[4:6]}.md"
    with (stage / log).open("a", encoding="utf-8") as stream:
        stream.write(f"\n- {moment:%Y-%m-%d %H:%M} KST · {line}\n")
    git(stage, "add", "--", "catalog.json", "catalog-v2.json", "catalog-v3.json",
        "catalog-v4.json", "catalog-v5.json", "history", log, *images)
    git(stage, "diff", "--cached", "--check")
    git(stage, "commit", "-m", f"feed: {moment:%Y-%m-%d %H:%M} KST · {line}")
    revision = git(stage, "rev-parse", "HEAD")
    published = public_events(stage)
    details["pending_revision"] = revision
    data = {"revision": revision, "cycle": cycle, "removals": removals,
            "links": [(item["candidate_id"], feed_id) for feed_id, item in approved_public.items()
                      if item["candidate_id"] is not None],
            "entries": {key: published[key] for key in approved_public}}
    write_json(journal, data)
    if publisher(stage, True) != revision:
        raise ValueError("the publisher confirmed a different GitHub commit")
    check_live(revision, hashes(stage))
    finish(db_path, journal, data)
    details.update(headline=f"게시함 · {line} · GitHub와 Cloudflare 응답 확인", revision=revision)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["regular", "quick"], required=True)
    parser.add_argument("--candidates", help="UTF-8 collector JSONL")
    parser.add_argument("--plan", help="private JSON containing research decisions, scans and result updates")
    parser.add_argument("--db", default=os.environ.get("EUNGMO_LEDGER_PATH", DEFAULT))
    args = parser.parse_args()
    moment = now()
    stamp = moment.strftime("%Y%m%d-%H%M")
    cycle = stamp + "-" + args.mode + "-" + uuid4().hex[:8]
    try:
        db_path = path_for_db(args.db)
        default_work = db_path.parent.parent if os.name == "nt" else db_path.parent.parent / "cycles"
        work = path_for_db(os.environ.get("EUNGMO_CYCLE_DIR", default_work))
        source_root = path_for_db(os.environ.get("EUNGMO_SOURCE_ROOT", work / "원문"))
        audit = work / "runs" / cycle
        audit.mkdir(mode=0o700, parents=True)
        journal = db_path.parent / "pending-publication.json"
        incoming = work / "incoming"
        plan = {}
        details = {}
        result = 0
        with cycle_lock(db_path.with_suffix(".cycle.lock")):
            try:
                plan_file = path_if_present(args.plan, incoming / f"{args.mode}-plan.json")
                candidate_file = path_if_present(args.candidates, incoming / f"{args.mode}.jsonl")
                if not plan_file and not candidate_file and not journal.exists():
                    raise ValueError("no input files for this cycle")
                plan = read_plan(plan_file)
                sightings, errors = ([], [])
                if candidate_file:
                    with candidate_file.open(encoding="utf-8-sig") as source:
                        sightings, errors = read_lines(source)
                if errors:
                    write_json(audit / "input-errors.json", errors)
                    raise ValueError(f"{len(errors)} invalid JSONL rows · see input-errors.json")
                sync_remote(ROOT)
                with checkout(ROOT, audit / "stage") as stage:
                    execute(ROOT, stage, db_path, source_root, audit, journal, stamp, cycle,
                            moment, plan, sightings, details)
            except Exception as error:
                result = 1
                if not isinstance(error, (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError)):
                    write_json(audit / "failure.json", {"type": type(error).__name__, "reason": str(error)})
                    message = f"{type(error).__name__} · failure.json 참조"
                else:
                    message = str(error)
                headline = "막힘 · " + message.splitlines()[0]
                if data := details.get("pending_revision"):
                    headline += f" · 반영 미확인 커밋 {data}"
                details["headline"] = headline
            target = report(work, db_path, audit, cycle, stamp, args.mode, plan, details)
        print(details["headline"])
        print(target)
        return result
    except (OSError, ValueError, sqlite3.Error) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
