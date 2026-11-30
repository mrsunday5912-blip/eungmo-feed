"""Build approved public snapshots in an isolated checkout and confirm publication."""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.error import URLError
from urllib.request import Request, urlopen
import time

from cycle_evidence import host, official_host
from cycle_verify import write_json
from ledger import read_json

FILES = {"public": "catalog.json", "company": "catalog-v2.json",
         "instagram": "catalog-v3.json", "sns": "catalog-v4.json", "full": "catalog-v5.json"}
REMOTE = "git@github.com:mrsunday5912-blip/eungmo-feed.git"
PAGES = "https://mrsunday5912-blip.github.io/eungmo-feed"
CLOUDFLARE = "https://eungmo-feed.eungmo-note.workers.dev"


def run(root, *command, timeout=90, check=True):
    result = subprocess.run(command, cwd=root, encoding="utf-8", errors="replace", capture_output=True,
                            timeout=timeout)
    if check and result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise ValueError(f"{Path(command[0]).name} {command[1]} failed ({result.returncode})"
                         + (f" · {detail}" if detail else ""))
    return result


def git(root, *args, **options):
    return run(root, "git", *args, **options).stdout.strip()


@contextmanager
def checkout(root, stage):
    git(root, "worktree", "add", "--detach", str(stage), "origin/main")
    try:
        yield stage
    finally:
        # The path was created above by this invocation in its private audit
        # directory, and changes are reconstructed from retained input.
        git(root, "worktree", "remove", "--force", str(stage))


def sync_remote(root):
    if git(root, "remote", "get-url", "origin") != REMOTE or git(
            root, "remote", "get-url", "--push", "origin") != REMOTE:
        raise ValueError("origin must be the Eungmo feed SSH repository")
    if os.name == "nt":
        configured = git(root, "config", "--local", "--get", "core.sshCommand")
        if "toss_feed_ed25519" not in configured or "IdentitiesOnly=yes" not in configured:
            raise ValueError("the feed-specific SSH key must be set in core.sshCommand")
        os.environ["GIT_SSH_COMMAND"] = configured
    git(root, "fetch", "--quiet", "origin", "refs/heads/main:refs/remotes/origin/main")
    return git(root, "rev-parse", "origin/main")


def layer(event):
    if event.get("source") in {"company", "sns"}:
        return event["source"]
    address = event.get("referenceUrl")
    if address and host(address).removeprefix("www.") == "instagram.com":
        return "instagram"
    return "public"


def slot_expired(event, moment):
    deadline = event.get("deadline")
    if deadline is None:
        return False
    day, clock = moment.strftime("%Y-%m-%d"), moment.strftime("%H:%M")
    return deadline < day or (deadline == day and bool(event.get("deadlineTime")) and event["deadlineTime"] < clock)


def copy_images(root, event, proof):
    from PIL import Image
    category = event["category"]
    if category not in {"quiz", "survey", "event"}:
        raise ValueError("unsupported event category")
    paths = {}
    for kind, size in {"wide": (1080, 405), "square": (240, 240)}.items():
        source = root / "images" / f"category-{category}-{kind}.webp"
        with Image.open(source) as picture:
            if picture.format != "WEBP" or picture.size != size or source.stat().st_size > 150 * 1024:
                raise ValueError(f"invalid image template {source.name}")
            picture.verify()
        paths[kind] = f"images/{event['id']}-{kind}.webp"
        (root / paths[kind]).write_bytes(source.read_bytes())
    event["image"] = {**paths, "kind": "ai", "credit": "AI 이미지", "sourceUrl": None, "license": None}
    if proof:
        target = root / "images" / f"{event['id']}-verification.webp"
        with Image.open(proof) as photo:
            photo.save(target, format="WEBP", quality=82)
        if target.stat().st_size > 150 * 1024:
            raise ValueError("platform verification image exceeds 150 KiB")


def configs(root):
    result = {group: read_json(root / name) for group, name in FILES.items() if (root / name).is_file()}
    if "full" not in result:
        result["full"] = dict(result["sns"], format="eungmo-toss-v5")
    return result


def compose(baseline, events, metadata, updated):
    by_group = {name: [] for name in FILES}
    for event in events.values():
        by_group[layer(event)].append(event)
    public_events = [{key: value for key, value in event.items() if key != "source"} for event in by_group["public"]]
    full = baseline["full"]
    public = {**baseline["public"], "officialHosts": list(full["officialHosts"]), "events": public_events}
    company_hosts = dict(full.get("companyHosts", {}))
    accounts = {row["accountUrl"]: {**row, "postUrls": list(row["postUrls"])}
                for row in full.get("officialSocial", [])}
    for feed_id, item in metadata.items():
        event = events[feed_id]
        group = layer(event)
        if group == "public":
            for url in (event["referenceUrl"], event.get("announcementUrl"), event.get("resultUrl"),
                        *item.get("officialHosts", [])):
                if url:
                    name = official_host(url)
                    if name not in public["officialHosts"]:
                        public["officialHosts"] = [*public["officialHosts"], name]
        elif group == "company" and item.get("officialHosts"):
            org = event["organizer"]
            company_hosts[org] = list(dict.fromkeys([
                *company_hosts.get(org, []), *map(official_host, item["officialHosts"])]))
        elif group == "instagram":
            proof = item["officialSocial"]
            previous = accounts.get(proof["accountUrl"], {})
            for key in ("organizer", "evidenceUrl"):
                if previous.get(key, proof[key]) != proof[key]:
                    raise ValueError("the existing official social account evidence would change")
            accounts[proof["accountUrl"]] = {**proof, "platform": "instagram",
                "postUrls": list(dict.fromkeys([*previous.get("postUrls", []), event["referenceUrl"]]))}
    company_hosts = {org: hosts for org, hosts in company_hosts.items()
                     if any(event["organizer"] == org for event in by_group["company"])}
    v2_events = [dict(event, source="public") for event in by_group["public"]] + by_group["company"]
    v2 = {**baseline["company"], "officialHosts": public["officialHosts"],
          "companyHosts": company_hosts, "events": v2_events}
    posts = {event["referenceUrl"] for event in by_group["instagram"]}
    social = [{**row, "postUrls": [post for post in row["postUrls"] if post in posts]}
              for row in accounts.values()]
    social = [row for row in social if row["postUrls"]]
    v3_hosts = list(dict.fromkeys([*v2["officialHosts"], *(official_host(row["evidenceUrl"]) for row in social)]))
    v3 = {**baseline["instagram"], "officialHosts": v3_hosts, "companyHosts": company_hosts,
          "officialSocial": social, "events": v2_events + by_group["instagram"]}
    v4 = {**baseline["sns"], "officialHosts": v3_hosts, "companyHosts": company_hosts,
          "officialSocial": social, "events": v3["events"] + by_group["sns"]}
    approved = {**v4, "format": "eungmo-toss-v5", "updatedAt": full["updatedAt"]}
    project = Path(__file__).resolve().parents[1]
    script = ("import {readFileSync} from 'node:fs';"
              "import {buildCatalogs} from './tools/catalog-v5.mjs';"
              "const input=JSON.parse(readFileSync(0,'utf8'));"
              "console.log(JSON.stringify(buildCatalogs(input.catalog,{now:Date.parse(input.updated),previous:input.previous}).catalogs));")
    result = subprocess.run(["node", "--input-type=module", "-e", script], cwd=project,
                            input=json.dumps({"catalog": approved, "updated": updated, "previous": full}),
                            text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=90)
    if result.returncode:
        raise ValueError("v1~v5 composition failed · " + result.stderr.strip())
    drafts = dict(zip(FILES, json.loads(result.stdout)))
    changed = any({**catalog, "updatedAt": None} != {**baseline[group], "updatedAt": None}
                  for group, catalog in drafts.items())
    latest = max(updated, *(catalog["updatedAt"] for catalog in baseline.values()))
    for group, catalog in drafts.items():
        catalog["updatedAt"] = latest if changed else baseline[group]["updatedAt"]
    return drafts


def validate_drafts(root, audit, drafts, options):
    for group, catalog in drafts.items():
        path = audit / f"draft-{group}.json"
        write_json(path, catalog)
        version = f"--{catalog['format'][-2:]}"
        run(root, "node", "tools/validate.mjs", "--cycle-draft",
            *([] if group == "public" else [version]), *options, str(path))
        if group in {"public", "company"}:
            run(root, "node", "tools/diff.mjs", *([] if group == "public" else ["--v2"]),
                *options, str(path))


def integrate(root, audit, baseline, drafts, options, company_enabled):
    approved = audit / "approved-full.json"
    write_json(approved, drafts["full"])
    print(run(root, "node", "tools/sync-v5.mjs", *options, str(approved)).stdout.strip(), flush=True)
    if drafts["public"] != baseline["public"]:
        run(root, "node", "tools/snapshot.mjs", *options)
    run(root, "node", "tools/sync-v5.mjs", "--check", *options)
    actual = configs(root)
    for group in drafts:
        if {**actual[group], "updatedAt": None} != {**drafts[group], "updatedAt": None}:
            raise ValueError(f"generated {group} events and approval draft differ")


def public_bytes(url):
    request = Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "eungmo-feed-cycle/1.0"})
    with urlopen(request, timeout=10) as response:
        result = response.read(10 * 1024 * 1024 + 1)
        if len(result) > 10 * 1024 * 1024:
            raise ValueError("published catalog exceeds 10 MiB")
        return result


def hashes(root):
    return {name: hashlib.sha256((root / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for name in FILES.values()}


def check_live(revision, expected, seconds=180):
    until = time.monotonic() + seconds
    problems = []
    while True:
        problems.clear()
        for origin in (CLOUDFLARE, PAGES):
            try:
                for name, digest in expected.items():
                    if hashlib.sha256(public_bytes(f"{origin}/{name}?revision={revision}")).hexdigest() != digest:
                        problems.append(f"{origin}/{name} bytes differ")
                if origin == CLOUDFLARE:
                    deployed = public_bytes(f"{origin}/feed-revision.txt")
                    if deployed.strip().decode("ascii") != revision:
                        problems.append(f"{origin} revision differs")
            except (OSError, URLError, UnicodeError):
                problems.append(f"{origin} could not be checked")
        if not problems:
            return
        if time.monotonic() >= until:
            raise ValueError("publication not confirmed · " + " · ".join(problems))
        time.sleep(5)


def publisher(root, push):
    output = run(root, sys.executable, "-X", "utf8", "tools/publish-cloudflare.py",
                 *(["--push"] if push else []), timeout=420).stdout
    if not (match := re.search(r"Cloudflare (?:already )?serves ([a-f0-9]{40})(?:[. ]|$)", output)):
        raise ValueError("Cloudflare publisher did not confirm a commit")
    return match[1]
