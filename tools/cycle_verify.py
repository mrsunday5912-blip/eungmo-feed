"""Versioned second-review protocol and the installed Windows Neon adapter."""

import json
import os
from pathlib import Path
import re
import subprocess

from ledger import read_json

WINDOWS_TOOLS = Path(r"C:\Users\admin\OneDrive\Desktop\vscode바로가기\토스인앱\_tools")
WINDOWS_SOCIAL = Path(r"C:\CORE\toss\보고\피드\20261129-보충\실행기-수정")


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + ".part")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def review_environment():
    env = os.environ.copy()
    blocked = ("CLOUDFLARE_", "EUNGMO_FEED_GITHUB_", "TELEGRAM_", "AWS_")
    for key in list(env):
        if key.startswith(blocked) or key in {"GIT_SSH_COMMAND", "GITHUB_TOKEN", "GH_TOKEN", "X_BEARER",
                                               "IG_TOKEN", "THREADS_TOKEN", "YOUTUBE_KEY"}:
            del env[key]
    return env


def neon_command(request, audit, output):
    version = request["catalog"]["format"][-2:]
    fallback = (WINDOWS_SOCIAL / version if version in {"v3", "v4"} else WINDOWS_TOOLS) / "toss-feed-verify.ps1"
    script = Path(os.environ.get("NEON_VERIFY_SCRIPT_" + version.upper(),
                                 os.environ.get("NEON_VERIFY_SCRIPT", fallback)))
    if os.name != "nt" or not script.is_file():
        raise ValueError(f"no verifier configured for {version}; set VERIFY_CMD")
    catalog_path = audit / f"neon-{version}-events.json"
    markdown = audit / f"neon-{version}.md"
    write_json(catalog_path, request["catalog"])
    command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
               "-Events", str(catalog_path), "-Stamp", request["stamp"], "-Out", str(markdown),
               "-SourceRoot", request["source_root"], "-Workdir", request["workdir"]]
    result = subprocess.run(command, cwd=audit, env=review_environment(), capture_output=True,
                            encoding="utf-8", errors="replace", timeout=1200)
    if markdown.is_file():
        match = re.search(r"(?ms)^~~~json\s*?\n(.*?)^~~~\s*$", markdown.read_text(encoding="utf-8-sig"))
        if match:
            write_json(output, json.loads(match[1]))
    if result.returncode:
        reason = read_json(output).get("reason") if output.exists() else result.returncode
        raise ValueError(f"Neon {version} stopped: {reason} (see {markdown.name})")


def review(request, audit):
    version = request["catalog"]["format"][-2:]
    input_path = audit / f"review-{version}-input.json"
    output = audit / f"review-{version}-output.json"
    write_json(input_path, request)
    output.unlink(missing_ok=True)
    if setting := os.environ.get("VERIFY_CMD"):
        argv = json.loads(setting)
        if not isinstance(argv, list) or not argv or any(not isinstance(arg, str) or not arg for arg in argv):
            raise ValueError("VERIFY_CMD must be a JSON array of executable and arguments")
        result = subprocess.run([*argv, str(input_path), str(output)], cwd=audit, env=review_environment(),
                                capture_output=True, timeout=1200)
        if result.returncode:
            raise ValueError(f"VERIFY_CMD stopped with status {result.returncode} ({version})")
    else:
        neon_command(request, audit, output)
    return parse_review(read_json(output), request["catalog"]["events"])


def parse_review(result, events):
    if not isinstance(result, dict) or result.get("state") != "complete" or not isinstance(result.get("events"), list):
        raise ValueError("verifier output must have state=complete and events")
    wanted = {event["id"]: event for event in events}
    answers = {}
    for row in result["events"]:
        if not isinstance(row, dict) or row.get("id") not in wanted or row["id"] in answers:
            raise ValueError("verifier output has an unexpected or repeated event ID")
        status = row.get("status")
        if status not in {"OK", "OK_WITHOUT_ENTRY", "FAIL"} or not isinstance(row.get("reason"), str) or not row["reason"]:
            raise ValueError("verifier output is missing a supported status or reason")
        fields = row.get("fields")
        if not isinstance(fields, list) or any(not isinstance(field, str) for field in fields):
            raise ValueError("verifier output has invalid fields")
        if status == "OK_WITHOUT_ENTRY" and (fields != ["entryUrl"] or not wanted[row["id"]].get("entryUrl")):
            raise ValueError("OK_WITHOUT_ENTRY requires a nonempty entry URL and that field alone")
        if status == "OK" and (fields or row["reason"] != "verified"):
            raise ValueError("OK requires reason=verified and no failed fields")
        if status == "OK_WITHOUT_ENTRY" and row["reason"] != "entry_url_unverified":
            raise ValueError("OK_WITHOUT_ENTRY requires reason=entry_url_unverified")
        if status == "FAIL" and row["reason"] not in {"source_unavailable", "mismatch", "ineligible", "privacy"}:
            raise ValueError("FAIL has an unsupported reason")
        answers[row["id"]] = row
    if answers.keys() != wanted.keys():
        raise ValueError("verifier output is missing expected event IDs")
    return answers
