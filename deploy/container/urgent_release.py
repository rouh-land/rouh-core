#!/usr/bin/env python3
"""The urgent release at GitHub: made, tested whole, and tied to main (rouh/urgent_release.py has the why and the rules).

Run by .github/workflows/urgent-release.yml in a full checkout of main, with GH_TOKEN and the remote "main-push". Each
run looks where things stand and does the next step, so it does not matter which run does it or how often:

1. which repairs on main ask to go out alone and are not in the release rouh.land serves (its signature checked);
2. that release with only those on it, on the branch urgent/<commit>, and Tests on main started on it;
3. those passed: the merge that ties it to main. The Creator Rouh signs and publishes it (rouh/code_release.py).

It ends with a failure, whose words the Creator Rouh's self-repair reads, when a repair cannot go out this way.
Nothing here signs or publishes. Standard library, git, gh and openssl.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import mac_release  # noqa: E402
from rouh import urgent_release as ur  # noqa: E402

REPO = HERE.parents[1]
MAIN = "refs/remotes/origin/main"
TESTS = "main-tests.yml"
#: A test run that failed is run once more, whole, on the same commit; one GitHub put aside is started again.
MOST_FAILED, MOST_STARTED = 2, 6
#: How long the Creator Rouh has to publish one that passed.
PUBLISH_WITHIN = 2 * 3600


def git(*args: str) -> str:
    r = subprocess.run(["git", *args], cwd=str(REPO), capture_output=True, text=True)
    if r.returncode:
        raise ValueError(f"git {args[0]} failed: {(r.stderr or r.stdout).strip()[-300:]}")
    return r.stdout.strip()


def gh(*args: str) -> str:
    r = subprocess.run(["gh", *args], cwd=str(REPO), capture_output=True, text=True)
    if r.returncode:
        raise ValueError(f"gh {args[0]} failed: {(r.stderr or r.stdout).strip()[-300:]}")
    return r.stdout


def released() -> str:
    """The commit of the release every Rouh is offered, its signature checked."""
    doc = mac_release._get("/mac/code/release.json")
    row = mac_release.check_code_release(doc.get("signed") or {})
    if row["commit"] != doc.get("commit"):
        raise ValueError("rouh.land's release and its signature name different commits")
    return row["commit"]


def runs(commit: str) -> list[dict]:
    """Tests on main of this very commit on its branch, newest first."""
    doc = json.loads(gh("api", f"repos/{{owner}}/{{repo}}/actions/workflows/{TESTS}/runs?head_sha={commit}&per_page=50"))
    return [r for r in doc.get("workflow_runs") or []
            if r.get("head_sha") == commit and str(r.get("head_branch") or "").startswith(ur.BRANCH)]


def failed(why: str) -> int:
    print(f"::error title=Urgent release::{why}")
    return 1


def tie(release: str, repairs: list[str], urgent: str) -> str:
    """The merge pushed to main, over whatever lands meanwhile. Never forced."""
    for _ in range(6):
        git("fetch", "-q", "origin", "+refs/heads/main:" + MAIN)
        if ur.contains(REPO, MAIN, urgent):
            return "it is a part of main already"
        if ur.wanted(REPO, release, MAIN) != repairs or released() != release:
            return "main or the release moved on; the next look makes it again"
        merge = ur.link(REPO, git("rev-parse", MAIN), release, urgent)
        try:
            git("push", "-q", "main-push", f"{merge}:refs/heads/main")
            return f"tied to main at {merge[:12]}; the Rouh that makes the releases publishes it at its next look"
        except ValueError as exc:
            print(f"main moved while it was tied, again: {exc}")
            time.sleep(5)
    raise ValueError("main moved each time the urgent release was to be tied to it")


def step(now: float | None = None) -> int:
    now = now or time.time()
    git("fetch", "-q", "origin", "+refs/heads/main:" + MAIN)
    release = released()
    if not ur.contains(REPO, MAIN, release):
        return failed(f"the release {release[:12]} is not on main")
    repairs = ur.wanted(REPO, release, MAIN)
    if not repairs:
        print("no repair asks to go out by itself")
        return 0
    for c in repairs:
        if why := ur.why_not(REPO, c):
            return failed(f"{c[:12]} may not go out by itself: {why}. It goes out with the next ordinary release.")
    try:
        urgent = ur.build(REPO, release, repairs)
    except ur.Clash as exc:
        return failed(f"the repair does not fit onto the last release by itself: its lines clash in {exc}. It goes out with the next "
                      "ordinary release, unless a smaller repair that fits lands with the same line.")
    if urgent == release:
        print("the release that is out does what these repairs do")
        return 0
    names = ", ".join(c[:12] for c in repairs)
    print(f"the urgent release {urgent[:12]}: {release[:12]} with {names} on it")
    if ur.contains(REPO, MAIN, urgent):
        merge = git("rev-list", "--ancestry-path", "--first-parent", "--reverse", f"{urgent}..{MAIN}").split()[0]
        waits = now - int(git("show", "-s", "--format=%ct", merge))
        if waits > PUBLISH_WITHIN:
            return failed(f"the urgent release {urgent[:12]} passed its tests and is not published after {int(waits // 60)} minutes: the "
                          "Rouh that makes the releases says why under urgent_said and said (rouh/code_release.py, urgent)")
        print("it passed and is tied to main; the Rouh that makes the releases publishes it")
        return 0
    have = runs(urgent)
    if any(r.get("conclusion") == "success" for r in have):
        print(tie(release, repairs, urgent))
        return 0
    if going := next((r for r in have if r.get("status") != "completed"), None):
        print(f"its tests are running: {going.get('html_url')}")
        return 0
    bad = [r for r in have if r.get("conclusion") not in ("cancelled", "skipped")]
    if len(bad) >= MOST_FAILED or len(have) >= MOST_STARTED:
        return failed(f"the urgent release {urgent[:12]} did not pass Tests on main, so it does not go out: {(bad or have)[0].get('html_url')}")
    branch = ur.BRANCH + urgent[:12]
    # With the deploy key: GitHub takes no commit that touches a workflow from the workflow's own token.
    git("push", "-q", "main-push", f"{urgent}:refs/heads/{branch}")
    gh("workflow", "run", TESTS, "--ref", branch)
    print(f"Tests on main started on {branch} ({dt.datetime.now(dt.timezone.utc):%H:%M} UTC)")
    return 0


def main() -> int:
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    try:
        return step()
    except (ValueError, mac_release.FetchError) as exc:
        return failed(f"it could not go on: {exc}")


if __name__ == "__main__":
    sys.exit(main())
