"""Maintain the private Eungmo feed candidate ledger with Python's standard library."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import unicodedata
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

ROOT = Path(__file__).resolve().parents[1]
KST = timezone(timedelta(hours=9))
DEFAULT = (Path(r"C:\CORE\toss\보고\피드\후보함\ledger.sqlite") if os.name == "nt"
           else Path("/var/lib/eungmo-feed/ledger/ledger.sqlite"))
SOURCES = {"public", "company", "aggregator", "search", "sns"}
STATES = {"새로", "원문찾는중", "검증중", "게시됨", "뺌", "확인필요", "마감지남"}
ACTIVE = {"새로", "원문찾는중", "검증중"}
TRACKING = re.compile(r"utm_.+|gclid|dclid|fbclid|msclkid|igsh(?:id)?|ttclid|yclid|srsltid|gbraid|wbraid|_ga|ref_src|ref_url|usp", re.I)
PREFIX = re.compile(r"^(?:\s*[\[<(【](?:이벤트|행사|응모|공지|event)[\])>】]\s*)+", re.I)
SHORT = {"bit.ly", "t.co", "tinyurl.com", "goo.gl", "naver.me", "forms.gle", "han.gl", "vo.la"}
ORGS = {"kosis": "국가통계포털", "국가통계포털kosis": "국가통계포털", "행안부": "행정안전부", "복지부": "보건복지부"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS candidate (
    id INTEGER PRIMARY KEY,
    official_url TEXT,
    title TEXT NOT NULL,
    organizer TEXT,
    deadline TEXT,
    announcement_date TEXT,
    entry_url TEXT,
    status TEXT NOT NULL,
    reason TEXT,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    search_since TEXT,
    retry_at TEXT,
    published_at TEXT,
    published_cycle TEXT,
    feed_id TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS sighting (
    id INTEGER PRIMARY KEY,
    candidate_id INTEGER NOT NULL REFERENCES candidate(id),
    source_type TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_url TEXT NOT NULL,
    official_url TEXT,
    title TEXT NOT NULL,
    found_at TEXT NOT NULL,
    snippet TEXT NOT NULL,
    cycle TEXT,
    duplicate INTEGER NOT NULL,
    status TEXT NOT NULL,
    reason TEXT,
    UNIQUE(candidate_id, source_type, source_name, source_url, found_at)
);
CREATE INDEX IF NOT EXISTS sighting_candidate ON sighting(candidate_id);
CREATE INDEX IF NOT EXISTS sighting_date ON sighting(found_at);
"""


def now():
    return datetime.now(KST)


def iso(moment):
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds")


def parse_time(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|[+-]\d\d:\d\d)", value):
        raise ValueError("found_at: ISO8601 with timezone required")
    return datetime.fromisoformat(value)


def parse_day(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("deadline: YYYY-MM-DD required")
    return date.fromisoformat(value)


def url_parts(value):
    if not value or len(value) > 2048 or "\\" in value or any(ord(ch) < 33 for ch in value.strip()):
        raise ValueError("invalid HTTP(S) URL")
    parts = urlsplit(value.strip())
    if parts.port is not None and parts.port == 0:
        raise ValueError("invalid URL port")
    if (parts.scheme not in {"http", "https"} or not parts.hostname or
            parts.username is not None or parts.password is not None or not re.fullmatch(
                r"[a-z0-9.-]+", parts.hostname.encode("idna").decode("ascii"))):
        raise ValueError("invalid HTTP(S) URL")
    return parts


def url_keys(value):
    if not value:
        return None, None
    parts = url_parts(value)
    host = re.sub(r"^(www|m)\.", "", parts.hostname.encode("idna").decode("ascii"))
    if parts.port is not None and (parts.scheme, parts.port) not in {("http", 80), ("https", 443)}:
        host = f"{host}:{parts.port}"
    path = quote(parts.path, safe="/%:@!$&'()*+,;=-._~").rstrip("/")
    path = re.sub(r"%[0-9a-fA-F]{2}", lambda match: match[0].upper(), path)
    items = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
             if not TRACKING.fullmatch(key)]
    # URLSearchParams sorts by key and preserves the order of repeated keys.
    query = urlencode(sorted(items, key=lambda item: item[0]))
    suffix = ("?" + query if query else "") + ("#" + parts.fragment if parts.fragment else "")
    return "https://" + host + path + suffix, "https://" + host + path.lower() + suffix


def short_url(value):
    return bool(value) and url_parts(value).hostname.removeprefix("www.") in SHORT


def normalized(value):
    value = PREFIX.sub("", unicodedata.normalize("NFKC", value).lower())
    return "".join(ch for ch in value
                   if not ch.isspace() and unicodedata.category(ch)[0] not in "PS"
                   and unicodedata.category(ch) != "Cf" and ch not in "\ufe0e\ufe0f")


def name_key(row):
    title = normalized(row["title"])
    org = normalized(row["organizer"] or "")
    return (title, ORGS.get(org, org)) if title and org else None


def different_dates(left, right):
    for key in ("deadline", "announcement_date"):
        a, b = left.get(key), right.get(key)
        if a and b:
            return a != b
    return False


def same_date(left, right):
    return any(left.get(key) and left[key] == right.get(key) for key in ("deadline", "announcement_date"))


def match_candidate(incoming, rows, explicit_id=None):
    """Apply TS-098 URL precedence and hold competing identities for review."""
    url = incoming["official_url"]
    exact, folded = url_keys(url)
    name = name_key(incoming)
    named = [row for row in rows if name and name == name_key(row)]

    def matching_urls(candidates, key, index):
        return [row for row in candidates if key and any(
            key == url_keys(value)[index] for value in (row["official_url"], row.get("entry_url")))];

    known = [row for row in rows if row.get('feed_id')] if short_url(url) else rows
    matches = matching_urls(known, exact, 0)
    if explicit_id:
        selected = [row for row in rows if row.get("feed_id") == explicit_id]
        if not selected:
            return None, "행사ID 없음"
        if any(row not in selected for row in matches):
            return None, "공고 주소와 행사ID 충돌"
        matches = selected
    if not matches and not short_url(url):
        matches = matching_urls(named, folded, 1)
    if len(matches) > 1:
        return None, "공고 주소가 여러 회차에 해당"
    if matches:
        row = matches[0]
        if different_dates(incoming, row):
            return None, "같은 공고 주소에 다른 일정"
        if not explicit_id and name and name_key(row) and row not in named:
            return None, "공고 주소와 제목 또는 주최 충돌"
        return row, None
    matches = [row for row in named if not different_dates(incoming, row)]
    if len(matches) > 1:
        return None, "제목과 주최가 같은 회차 여러 건"
    if matches:
        row = matches[0]
        if exact and not short_url(url) and any(value and url_keys(value)[0] != exact
                                                for value in (row["official_url"], row.get("entry_url"))):
            return None, "제목과 주최는 같지만 공고 주소가 다름"
        if not same_date(incoming, row):
            return None, "제목과 주최가 같고 일정 대조 불가"
        return row, None
    if short_url(url):
        return None, "단축 주소 원문 미확인"
    return None, None


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def path_for_db(value):
    path = Path(value).resolve()
    # The bootstrap feed may be in the current checkout, but the ledger never is.
    for parent in (*path.parents, path):
        if (parent / ".git").exists():
            raise ValueError("ledger must be outside a Git checkout")
    return path


@contextmanager
def connect(path):
    path = path_for_db(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=30)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(SCHEMA)
        with db:
            db.execute("BEGIN IMMEDIATE")
            columns = {row['name'] for row in db.execute('PRAGMA table_info(candidate)')}
            for column in ('published_at', 'published_cycle'):
                if column not in columns:
                    db.execute('ALTER TABLE candidate ADD COLUMN ' + column + ' TEXT')
            yield db


def public_events(root):
    events = {}
    names = ("catalog-v5.json",) if (root / "catalog-v5.json").is_file() else (
        "catalog.json", "catalog-v2.json", "catalog-v3.json", "catalog-v4.json")
    for name in names:
        path = root / name
        if path.exists():
            for entry in read_json(path)["events"]:
                events[entry["id"]] = entry
    return events


def seed(db, events, when):
    if db.execute("SELECT 1 FROM candidate LIMIT 1").fetchone():
        return 0
    for feed_id, event in events.items():
        first = iso(datetime.combine(parse_day(event["firstPublishedOn"]), datetime.min.time(), KST))
        db.execute("""INSERT INTO candidate
            (official_url,title,organizer,deadline,announcement_date,entry_url,status,first_seen,last_seen,feed_id)
            VALUES(?,?,?,?,?,?,'게시됨',?,?,?)""", (
            event["referenceUrl"], event["title"], event["organizer"], event["deadline"],
            event.get("announcementDate"), event.get("entryUrl"), first, when, feed_id))
    return len(events)


def validate_sighting(row):
    if not isinstance(row, dict):
        raise ValueError("JSON object required")
    required = {"source_type", "source_name", "source_url", "official_url", "title",
                "organizer", "deadline", "found_at", "snippet"}
    if missing := required - row.keys():
        raise ValueError("missing fields: " + ", ".join(sorted(missing)))
    for key in ("source_type", "source_name", "source_url", "title", "found_at"):
        if not isinstance(row[key], str) or not row[key].strip():
            raise ValueError(key + ": nonempty string required")
    if row["source_type"] not in SOURCES or not isinstance(row["snippet"], str):
        raise ValueError("invalid source_type or snippet")
    for key in ("official_url", "organizer", "deadline"):
        if row[key] is not None and (not isinstance(row[key], str) or not row[key].strip()):
            raise ValueError(key + ": null or nonempty string required")
    result = {key: row[key].strip() if isinstance(row[key], str) else row[key] for key in required}
    url_parts(result["source_url"])
    if result["official_url"]:
        url_parts(result["official_url"])
    if result["deadline"]:
        parse_day(result["deadline"])
    result["found_at"] = iso(parse_time(result["found_at"]))
    return result


def read_lines(stream):
    rows, errors = [], []
    for number, line in enumerate(stream, 1):
        if not line.strip():
            continue
        try:
            rows.append(validate_sighting(json.loads(line.lstrip("\ufeff"))))
        except (ValueError, UnicodeError) as error:
            errors.append({"line": number, "error": str(error)})
    return rows, errors


def add_rows(db, incoming, moment, cycle=None):
    # Keep provisional identities apart from confirmed candidates until a human
    # supplies the evidence that resolves each conflict.
    all_rows = [dict(row) for row in db.execute("SELECT * FROM candidate")]
    eligible = [row for row in all_rows if row["status"] != "확인필요"]
    review = {(url_keys(row["official_url"])[0], name_key(row), row["deadline"], row["reason"]): row
              for row in all_rows if row["status"] == "확인필요"}
    seen = set()
    results = []
    for item in incoming:
        official = item["official_url"]
        identity = dict(item, official_url=official, announcement_date=None)
        matched, reason = match_candidate(identity, eligible)
        found = item["found_at"]
        review_key = (url_keys(official)[0], name_key(identity), item["deadline"], reason)
        if reason:
            matched = review.get(review_key)
        elif not matched:
            # A repeat from the exact same source post can be recognized without
            # assuming its title is a globally unique identity.
            matches = db.execute("""SELECT DISTINCT candidate_id FROM sighting
                WHERE source_type=? AND source_name=? AND source_url=? AND title=?""",
                (item["source_type"], item["source_name"], item["source_url"], item["title"])).fetchall()
            if len(matches) == 1:
                matched = next((row for row in all_rows if row['id'] == matches[0][0]
                                and not different_dates(identity, row)
                                and (not official or not row['official_url'] or short_url(row['official_url']))
                                and (not name_key(identity) or not name_key(row) or name_key(identity) == name_key(row))), None)
        if matched is None:
            status = "확인필요" if reason else "새로" if official and not short_url(official) else "원문찾는중"
            cursor = db.execute("""INSERT INTO candidate
                (official_url,title,organizer,deadline,status,reason,first_seen,last_seen,search_since)
                VALUES (?,?,?,?,?,?,?,?,?)""", (official, item["title"], item["organizer"],
                item["deadline"], status, reason, found, found, iso(moment) if status == "원문찾는중" else None))
            candidate_id = cursor.lastrowid
            record = dict(identity, id=candidate_id, status=status, reason=reason, first_seen=found,
                          last_seen=found, search_since=None, retry_at=None, feed_id=None)
            all_rows.append(record)
            if reason:
                review[review_key] = record
            else:
                eligible.append(record)
        else:
            candidate_id = matched["id"]
            seen_key = (candidate_id, item["source_type"], item["source_name"], item["source_url"], found)
            if (*seen_key, official) in seen or db.execute("""SELECT 1 FROM sighting WHERE candidate_id=?
                AND source_type=? AND source_name=? AND source_url=? AND found_at=? AND official_url IS ?""",
                    (*seen_key, official)).fetchone():
                results.append({"id": candidate_id, "duplicate": True, "recorded": False})
                continue
            status, reason = matched["status"], matched["reason"]
            new_official = official and not short_url(official) and not db.execute(
                "SELECT 1 FROM sighting WHERE candidate_id=? AND official_url=?",
                (candidate_id, official)).fetchone()
            if status == "원문찾는중" and official and not short_url(official):
                status, reason = "새로", None
            elif status == "뺌" and new_official and (not matched["official_url"] or short_url(matched["official_url"])):
                status, reason = "새로", None
            canonical = matched["official_url"]
            if not canonical or (short_url(canonical) and official and not short_url(official)):
                canonical = official
            organizer = matched["organizer"] or item["organizer"]
            deadline = matched["deadline"] or item["deadline"]
            db.execute("""UPDATE candidate SET official_url=?,organizer=?,deadline=?,status=?,reason=?,
                first_seen=min(first_seen,?),last_seen=max(last_seen,?),
                retry_at=CASE WHEN status<>? THEN NULL ELSE retry_at END WHERE id=?""",
                (canonical, organizer, deadline, status, reason, found, found, status, candidate_id))
            matched.update(official_url=canonical, organizer=organizer, deadline=deadline,
                           status=status, reason=reason)
        duplicate = matched is not None
        db.execute("""INSERT INTO sighting
            (candidate_id,source_type,source_name,source_url,official_url,title,found_at,snippet,cycle,duplicate,status,reason)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(candidate_id,source_type,source_name,source_url,found_at) DO UPDATE
            SET official_url=excluded.official_url,status=excluded.status,reason=excluded.reason
            WHERE sighting.official_url IS NULL""", (candidate_id, item["source_type"], item["source_name"],
            item["source_url"], official, item["title"], found, item["snippet"], cycle, duplicate, status, reason))
        seen.add((candidate_id, item["source_type"], item["source_name"], item["source_url"], found, official))
        results.append({"id": candidate_id, "duplicate": duplicate, "recorded": True})
    return results


def pending(db, moment):
    return [dict(row) for row in db.execute("""SELECT * FROM candidate
        WHERE status IN ('새로','원문찾는중','검증중')
          AND (retry_at IS NULL OR retry_at<=?) AND (deadline IS NULL OR deadline>=?)
        ORDER BY deadline IS NULL, deadline, first_seen, id""", (iso(moment), moment.date().isoformat()))]


def change_status(db, candidate_id, status, reason, moment, cycle=None):
    row = db.execute("SELECT * FROM candidate WHERE id=?", (candidate_id,)).fetchone()
    if row is None:
        raise ValueError(f"unknown candidate {candidate_id}")
    if status not in STATES - {"게시됨"} or row["feed_id"]:
        raise ValueError("published entries are managed by link and the publication cycle")
    if row['status'] in {'뺌', '마감지남'} and row['status'] != status:
        raise ValueError('closed candidates remain closed until an eligible new official sighting')
    if status in {"뺌", "확인필요"} and not reason:
        raise ValueError("a reason is required")
    since = row["search_since"] if row["status"] == "원문찾는중" else None
    retry = None
    if status == "원문찾는중":
        since = since or iso(moment)
        if moment >= datetime.fromisoformat(since) + timedelta(days=7):
            status, reason = "뺌", "7일 동안 공식 원문 미발견"
        else:
            retry = min(iso(moment + timedelta(microseconds=1)), iso(datetime.fromisoformat(since) + timedelta(days=7)))
    db.execute("""UPDATE candidate SET status=?,reason=?,search_since=?,retry_at=? WHERE id=?""",
               (status, reason, since, retry, candidate_id))
    update_sightings(db, candidate_id, status, reason, cycle)


def update_sightings(db, candidate_id, status, reason, cycle):
    if cycle:
        db.execute("UPDATE sighting SET status=?,reason=? WHERE candidate_id=? AND cycle=?",
                   (status, reason, candidate_id, cycle))
    else:
        db.execute("""UPDATE sighting SET status=?,reason=? WHERE candidate_id=? AND cycle IS NULL""",
                   (status, reason, candidate_id))


def link(db, candidate_id, feed_id, moment, cycle=None):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", feed_id):
        raise ValueError("invalid feed event ID")
    row = db.execute("SELECT status,feed_id FROM candidate WHERE id=?", (candidate_id,)).fetchone()
    if row is None or row["feed_id"] not in {None, feed_id} or row["status"] not in {"검증중", "게시됨"}:
        raise ValueError("link requires a verified candidate and a consistent feed event ID")
    db.execute("""UPDATE candidate SET status='게시됨',reason=NULL,retry_at=NULL,feed_id=?,
        published_at=coalesce(published_at,?),published_cycle=coalesce(published_cycle,?) WHERE id=?""",
        (feed_id, iso(moment), cycle, candidate_id))
    update_sightings(db, candidate_id, '게시됨', None, cycle)


def expire(db, moment, cycle=None):
    ids = [row[0] for row in db.execute("""SELECT id FROM candidate WHERE feed_id IS NULL
        AND status IN ('새로','원문찾는중','검증중','확인필요') AND deadline < ?""",
        (moment.date().isoformat(),))]
    for candidate_id in ids:
        change_status(db, candidate_id, "마감지남", "접수 마감일 경과", moment, cycle)
    stale = [row[0] for row in db.execute("""SELECT id FROM candidate WHERE status='원문찾는중'
        AND search_since<=?""", (iso(moment - timedelta(days=7)),))]
    for candidate_id in stale:
        change_status(db, candidate_id, "뺌", "7일 동안 공식 원문 미발견", moment, cycle)
    return len(ids) + len(stale)


def source_report(db, since=None, cycle=None):
    rows = db.execute("""SELECT * FROM sighting
        WHERE (? IS NULL OR found_at>=?) AND (? IS NULL OR cycle=?)""",
        (since, since, cycle, cycle))
    counts = defaultdict(Counter)
    for row in rows:
        count = counts[row["source_type"], row["source_name"]]
        count["후보"] += 1
        count["중복"] += row["duplicate"]
        if row["status"] == "뺌":
            count["뺌 · " + row["reason"]] += 1
        elif row["status"] == "원문찾는중":
            count["원문 못 찾음"] += 1
        elif row["status"] == "확인필요":
            count["확인필요"] += 1
    for row in db.execute("""SELECT s.source_type,s.source_name FROM candidate c JOIN sighting s ON
        s.id=(SELECT x.id FROM sighting x WHERE x.candidate_id=c.id ORDER BY x.found_at,x.id LIMIT 1)
        WHERE c.published_at IS NOT NULL AND (? IS NULL OR c.published_at>=?)
        AND (? IS NULL OR c.published_cycle=?)""", (since, since, cycle, cycle)):
        counts[row['source_type'], row['source_name']]['실음'] += 1
    return [{"source_type": kind, "source_name": name, **count}
            for (kind, name), count in sorted(counts.items())]


def weekly_report(db, work, since):
    sources = {(row["source_type"], row["source_name"]): row for row in source_report(db, since)}
    for path in (work / "reports").glob("*.json"):
        packet = read_json(path)
        if packet["stamp"] < since:
            continue
        for scan in packet["scans"]:
            key = scan["source_type"], scan["source_name"]
            row = sources.setdefault(key, {"source_type": key[0], "source_name": key[1]})
            row["훑은 수"] = row.get("훑은 수", 0) + scan["scanned"]
    return [sources[key] for key in sorted(sources)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=os.environ.get("EUNGMO_LEDGER_PATH", DEFAULT))
    actions = parser.add_subparsers(dest="action", required=True)
    add = actions.add_parser("add", help="Read UTF-8 JSONL from a file or stdin")
    add.add_argument("file", nargs="?", default="-")
    add.add_argument("--cycle")
    actions.add_parser("next")
    actions.add_parser("expire")
    status = actions.add_parser("set-status")
    status.add_argument("id", type=int)
    status.add_argument("status", choices=sorted(STATES - {"게시됨"}))
    status.add_argument("--reason")
    connect_event = actions.add_parser("link")
    connect_event.add_argument("id", type=int)
    connect_event.add_argument("feed_id")
    report = actions.add_parser("report")
    report.add_argument("--days", type=int, default=1)
    args = parser.parse_args()
    moment = now()
    errors = []
    try:
        with connect(args.db) as db:
            seeded = seed(db, public_events(ROOT), iso(moment))
            if args.action == "add":
                if args.file == "-":
                    rows, errors = read_lines(sys.stdin)
                else:
                    with open(args.file, encoding="utf-8-sig") as stream:
                        rows, errors = read_lines(stream)
                result = {"seeded": seeded, "results": add_rows(db, rows, moment, args.cycle), "errors": errors}
            elif args.action == "next":
                expire(db, moment)
                result = pending(db, moment)
            elif args.action == "expire":
                result = {"expired": expire(db, moment)}
            elif args.action == "set-status":
                change_status(db, args.id, args.status, args.reason, moment)
                result = {"id": args.id, "status": db.execute("SELECT status FROM candidate WHERE id=?", (args.id,)).fetchone()[0]}
            elif args.action == "link":
                link(db, args.id, args.feed_id, moment)
                result = {"id": args.id, "feed_id": args.feed_id}
            else:
                if args.days < 1:
                    raise ValueError("--days must be positive")
                database = path_for_db(args.db)
                default_work = database.parent.parent if os.name == "nt" else database.parent.parent / "cycles"
                work = path_for_db(os.environ.get("EUNGMO_CYCLE_DIR", default_work))
                result = {"sources": weekly_report(db, work, iso(moment - timedelta(days=args.days))),
                          "states": dict(db.execute("SELECT status,count(*) FROM candidate GROUP BY status"))}
        print(json.dumps(result, ensure_ascii=False))
        return 2 if errors else 0
    except (OSError, sqlite3.Error, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    sys.exit(main())
