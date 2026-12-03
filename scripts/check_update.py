#!/usr/bin/env python3
"""Report a newer upstream commit without changing the installed skill."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import suppress
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "diagram-production"
API_URL = "https://api.github.com/repos/{repo}"
DEFAULT_REPO = "sandrewzq/diagram-production"
DEFAULT_TTL = 86400
NETWORK_TIMEOUT = 4.0
COMMIT_ID = re.compile(r"[0-9a-f]{40}")


def env_flag(name: str) -> bool:
    return (os.environ.get(name) or "").strip().lower() in {"1", "true", "yes", "on"}


def local_commit(where: Path, checkout: bool) -> str | None:
    try:
        if checkout:
            result = subprocess.run(
                ["git", "-C", str(where), "rev-parse", "--verify", "HEAD^{commit}"],
                capture_output=True, text=True, check=True, timeout=2,
            )
            value = result.stdout.strip()
        else:
            value = (where / "REVISION").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return None
    return value if COMMIT_ID.fullmatch(value) else None


def read_cache(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def write_cache(path: Path, payload: dict) -> None:
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(payload, stream)
        temporary.replace(path)
    except OSError:
        pass
    finally:
        if temporary is not None:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)


def fetch_json(url: str) -> dict | list | None:
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "diagram-production-update-check",
    })
    try:
        with urllib.request.urlopen(request, timeout=NETWORK_TIMEOUT) as response:
            return json.load(response)
    except (OSError, ValueError):
        return None


def upstream_check(repo: str, local: str) -> tuple[str, bool] | None:
    api = API_URL.format(repo=repo)
    commits = fetch_json(f"{api}/commits?per_page=1")
    if not isinstance(commits, list) or not commits or not isinstance(commits[0], dict):
        return None
    remote = commits[0].get("sha")
    if not isinstance(remote, str) or not COMMIT_ID.fullmatch(remote):
        return None
    if local == remote:
        return remote, False

    # The second page retains comparison status without the potentially large file diff.
    comparison = fetch_json(f"{api}/compare/{local}...{remote}?per_page=1&page=2")
    if not isinstance(comparison, dict):
        return None
    status = comparison.get("status")
    if status not in ("ahead", "behind", "diverged", "identical"):
        return None
    return remote, status == "ahead"


def resolve(repo: str, local: str, ttl: int, cache_file: Path) -> dict:
    cache = read_cache(cache_file)
    checked = cache.get("checked_at")
    remote = cache.get("remote")
    if (ttl and cache.get("local") == local and isinstance(checked, (int, float))
            and 0 <= time.time() - checked < ttl
            and isinstance(remote, str) and COMMIT_ID.fullmatch(remote)
            and isinstance(cache.get("available"), bool)):
        return cache

    check = upstream_check(repo, local)
    if check is None:
        return {}
    remote, available = check
    fresh = {
        "local": local, "remote": remote, "available": available,
        "checked_at": time.time(), "notified": cache.get("notified"),
    }
    write_cache(cache_file, fresh)
    return fresh


def main(argv: list[str]) -> int:
    quiet = "--quiet" in argv or "-q" in argv
    always = "--always" in argv
    ttl = DEFAULT_TTL
    repo = os.environ.get("DIAGRAM_PRODUCTION_REPO") or DEFAULT_REPO
    for argument in argv:
        if argument.startswith("--ttl="):
            with suppress(ValueError):
                ttl = max(0, int(argument.split("=", 1)[1]))
        elif argument.startswith("--repo="):
            repo = argument.split("=", 1)[1].strip() or DEFAULT_REPO
    if "--help" in argv or "-h" in argv:
        print("usage: check_update.py [--quiet] [--always] [--ttl=SECONDS] [--repo=OWNER/NAME]")
        print("Reports newer upstream commits. Leaves the installed skill untouched.")
        return 0
    if env_flag("DIAGRAM_PRODUCTION_NO_UPDATE_CHECK") or not re.fullmatch(r"[\w-]+/[\w.-]+", repo, re.ASCII):
        return 0

    where = Path(os.environ.get("DIAGRAM_PRODUCTION_DIR") or ROOT).expanduser().resolve()
    checkout = (where / ".git").exists()
    local = local_commit(where, checkout)
    if local is None:
        return 0

    key = hashlib.sha256(f"{repo}\n{where}".encode("utf-8")).hexdigest()[:24]
    cache_file = CACHE_DIR / f"commits-{key}.json"
    state = resolve(repo, local, ttl, cache_file)
    if not state.get("available") or quiet:
        return 0
    remote = state["remote"]
    if state.get("notified") == remote and not always:
        return 0

    write_cache(cache_file, {**state, "notified": remote})
    print(f"diagram-production has an upstream update ({local[:12]} -> {remote[:12]}).")
    print(f"  changes: https://github.com/{repo}/compare/{local}...{remote}")
    if checkout:
        print(f"  Git: run git pull --ff-only in {where} if the checkout tracks the upstream branch.")
    print(f"  ZIP: download https://github.com/{repo}/archive/{remote}.zip and replace this copy.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
