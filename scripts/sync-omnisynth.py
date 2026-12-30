"""Open or merge the tap update for the latest verified OmniSynth release."""

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

SOURCE = "omniaura/omnisynth"
TAP = "omniaura/homebrew-tap"
BOT = "github-actions[bot]"
DITTO = "ditto-code[bot]"
FORMULA = "Formula/omnisynth.rb"
CASK = "Casks/omnisynth-app.rb"
VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
DIGEST = r"[0-9a-f]{64}"
RELEASE_URL = f"https://github.com/{SOURCE}/releases"
POLL_SECONDS = 20
WAIT_SECONDS = 15 * 60


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(*command, data=None):
    return subprocess.run(command, input=data, text=True, check=True, stdout=subprocess.PIPE).stdout


def api(path, *, method="GET", data=None, paginated=False):
    args = ["gh", "api", "--method", method, path]
    if paginated:
        args += ["--paginate", "--slurp"]
    if data is not None:
        args += ["--input", "-"]
    result = run(*args, data=None if data is None else json.dumps(data))
    return json.loads(result) if result.strip() else None


def asset(release, name):
    matches = [item for item in release["assets"] if item["name"] == name]
    require(len(matches) == 1, f"Expected one published asset named {name}")
    item = matches[0]
    expected_url = f"{RELEASE_URL}/download/{release['tag_name']}/{name}"
    require(item["state"] == "uploaded" and item["browser_download_url"] == expected_url
            and re.fullmatch(f"sha256:{DIGEST}", item.get("digest") or ""),
            f"Missing digest or canonical URL for {name}")
    return item["digest"].removeprefix("sha256:"), expected_url


def small_asset(release, name):
    digest, url = asset(release, name)
    with urlopen(url, timeout=20) as response:
        body = response.read(16385)
    require(len(body) <= 16384 and hashlib.sha256(body).hexdigest() == digest,
            f"Published {name} does not match its GitHub digest")
    return body


def release_data(release):
    match = re.fullmatch(f"v({VERSION})", release["tag_name"])
    require(match and not release["draft"] and not release["prerelease"], "Expected a stable release")
    version = match[1]
    source_sha = api(f"repos/{SOURCE}/commits/{release['tag_name']}")["sha"]
    provenance = json.loads(small_asset(release, "provenance.json"))
    require(release["target_commitish"] == source_sha
            and provenance["repository"] == SOURCE and provenance["version"] == version
            and provenance["architecture"] == "arm64"
            and provenance["sourceSha"] == provenance["workflowSha"] == source_sha
            and all(provenance.get(key) is True for key in ("signed", "notarizationVerified", "published")),
            "The release must have matching signed and notarized Apple silicon provenance")

    sums = small_asset(release, "SHA256SUMS.txt").decode().splitlines()
    names = (f"omnisynth-cli-{version}.tar.gz", f"OmniSynth-{version}-mac-arm64.zip")
    cli, archive = (asset(release, name) for name in names)
    for (digest, _), name in zip((cli, archive), names, strict=True):
        require(sums.count(f"{digest}  {name}") == 1, f"The published manifest does not match {name}")
    return version, cli, archive


def release_identity(release):
    return (release["id"], release["tag_name"], release["target_commitish"],
            release["draft"], release["prerelease"],
            sorted((item["name"], item["state"], item["digest"]) for item in release["assets"]))


def replace_line(text, pattern, replacement):
    require(len(re.findall(pattern, text, re.M)) == 1, "Expected one matching Homebrew stanza")
    return re.sub(pattern, lambda _: replacement, text, flags=re.M)


def version_key(value):
    return tuple(map(int, value.split(".")))


def package_updates(current, version, cli, archive):
    formula_url = (rf'^  url "{re.escape(RELEASE_URL)}/download/v({VERSION})'
                   rf'/omnisynth-cli-\1\.tar\.gz"$')
    cask_version = rf'^  version "({VERSION})"$'
    specs = {
        FORMULA: (formula_url, f'  url "{cli[1]}"', cli[0]),
        CASK: (cask_version, f'  version "{version}"', archive[0]),
    }
    updates = {}
    for path, (pattern, replacement, digest) in specs.items():
        text = current[path]
        matches = re.findall(pattern, text, re.M)
        require(len(matches) == 1, f"Cannot determine the installed version in {path}")
        before = version_key(matches[0])
        after = version_key(version)
        if before > after:
            continue
        next_text = replace_line(text, pattern, replacement)
        next_text = replace_line(next_text, rf'^  sha256 "{DIGEST}"$', f'  sha256 "{digest}"')
        require(before != after or text == next_text, f"Assets changed for the existing version in {path}")
        if next_text != text:
            updates[path] = next_text
    return updates


def verify_head(base, head, updates):
    comparison = api(f"repos/{TAP}/compare/{base}...{head}")
    require({item["filename"] for item in comparison["files"]} == set(updates)
            and all(item["status"] == "modified" for item in comparison["files"]),
            "The release branch contains unexpected files")
    for path, expected in updates.items():
        response = api(f"repos/{TAP}/contents/{path}?ref={head}")
        require(response["encoding"] == "base64", f"Cannot read {path} from the release branch")
        require(base64.b64decode(response["content"]).decode() == expected,
                f"Unexpected contents in release branch at {path}")


def has_approval(number, head):
    reviews = api(f"repos/{TAP}/pulls/{number}/reviews?per_page=100", paginated=True)
    verdicts = [review for page in reviews for review in page
                if (review["user"] or {}).get("login") == DITTO
                and review["state"] in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}]
    if not verdicts:
        return False
    review = verdicts[-1]
    verdict = f"<!-- ditto-review-verdict:v1:APPROVE:{head} -->"
    return (review["state"] == "APPROVED" and review["commit_id"] == head
            and verdict in (review["body"] or ""))


def reviewed_merge_state(number, head):
    if not has_approval(number, head):
        return None
    runs = api(f"repos/{TAP}/commits/{head}/check-runs?filter=latest&per_page=100", paginated=True)
    checks = [check for page in runs for check in page["check_runs"]]
    passing = {"success", "neutral", "skipped"}
    if not all(check["status"] == "completed" and check["conclusion"] in passing for check in checks):
        return None
    if not any(check["name"] == "Ditto Review" and (check["app"] or {}).get("slug") == "ditto-code"
               and check["conclusion"] == "success" for check in checks):
        return None
    pages = api(f"repos/{TAP}/commits/{head}/status?per_page=100", paginated=True)
    if any(status["state"] != "success" for page in pages for status in page["statuses"]):
        return None
    decision = json.loads(run("gh", "pr", "view", str(number), "--repo", TAP, "--json",
                              "reviewDecision,mergeStateStatus,mergeable"))
    if decision["reviewDecision"] != "APPROVED" or decision["mergeable"] != "MERGEABLE":
        return None
    query = """
      query($number: Int!, $endCursor: String) {
        repository(owner: "omniaura", name: "homebrew-tap") {
          pullRequest(number: $number) {
            reviewThreads(first: 100, after: $endCursor) {
              nodes { isResolved }
              pageInfo { hasNextPage endCursor }
            }
          }
        }
      }
    """
    threads = json.loads(run("gh", "api", "graphql", "--paginate", "--slurp",
                             "-f", f"query={query}", "-F", f"number={number}"))
    if all(thread["isResolved"] for page in threads
           for thread in page["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]):
        return decision["mergeStateStatus"]
    return None


def open_update(branch, version, base, updates):
    ref = f"refs/heads/{branch}"
    existing = run("git", "ls-remote", "origin", ref).split()
    if existing:
        # A runner can stop after pushing but before creating the PR.
        verify_head(base, existing[0], updates)
    else:
        for path, content in updates.items():
            Path(path).write_text(content)
        run("git", "add", "--", *updates)
        run("git", "-c", f"user.name={BOT}",
            "-c", f"user.email=41898282+{BOT}@users.noreply.github.com",
            "commit", "-m", f"Update OmniSynth to {version}")
        run("git", "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential",
            "push", "origin", f"HEAD:{ref}")
    return api(f"repos/{TAP}/pulls", method="POST", data={
        "base": "main", "head": branch, "title": f"Update OmniSynth to {version}",
        "body": (f"Updates the Homebrew packages from [OmniSynth v{version}]"
                 f"({RELEASE_URL}/tag/v{version}).\n\n"
                 "The package URLs and SHA-256 digests were verified against the signed release. "
                 "This PR will merge after Ditto approves its current commit and checks pass."),
    })


def reconcile(dry_run):
    """Take the next step. Return True while the update waits for a review or a retry."""
    release = api(f"repos/{SOURCE}/releases/latest")
    version, cli, archive = release_data(release)
    current = {path: Path(path).read_text() for path in (FORMULA, CASK)}
    updates = package_updates(current, version, cli, archive)
    if not updates:
        print(f"Homebrew is already current with OmniSynth v{version}.")
        return
    if dry_run:
        print(f"Would update {', '.join(updates)} to OmniSynth v{version}.")
        return

    base = run("git", "rev-parse", "HEAD").strip()
    prefix = f"release/omnisynth-v{version}-"
    fingerprint = hashlib.sha256(json.dumps(updates, sort_keys=True).encode()).hexdigest()[:16]
    branch = f"{prefix}{fingerprint}"
    pulls = api(f"repos/{TAP}/pulls?state=all&base=main&per_page=100", paginated=True)
    matches = [pr for page in pulls for pr in page
               if (pr["head"]["repo"] or {}).get("full_name") == TAP
               and re.fullmatch(re.escape(prefix) + r"[0-9a-f]{16}", pr["head"]["ref"])]
    if not matches:
        pr = open_update(branch, version, base, updates)
        print(f"Opened {pr['html_url']}; waiting for Ditto.")
        return True
    require(len(matches) == 1, "Multiple pull requests found for this version")
    pr = matches[0]
    if pr["state"] != "open":
        print(f"{pr['html_url']} is closed. Leaving that decision in place.")
        return
    require((pr["user"] or {}).get("login") == BOT and pr["base"]["ref"] == "main",
            "Only automation's same-repository release PR may be merged")
    head = pr["head"]["sha"]
    verify_head(base, head, updates)
    number = pr["number"]
    merge_state = None if pr["draft"] else reviewed_merge_state(number, head)
    if merge_state not in {"BEHIND", "CLEAN"}:
        print(f"Waiting for current-head Ditto approval and green checks on {pr['html_url']}.")
        return True
    if release_identity(api(f"repos/{SOURCE}/releases/latest")) != release_identity(release):
        print("The latest OmniSynth release changed during verification. Leaving this PR open.")
        return True
    if api(f"repos/{TAP}/git/ref/heads/main")["object"]["sha"] != base:
        print("Tap main changed during verification. Rechecking the PR.")
        return True
    if merge_state == "BEHIND":
        api(f"repos/{TAP}/pulls/{number}/update-branch", method="PUT", data={"expected_head_sha": head})
        print(f"Updated {pr['html_url']} from main; waiting for review of its new head.")
        return True
    merged = api(f"repos/{TAP}/pulls/{number}/merge", method="PUT",
                 data={"sha": head, "merge_method": "squash"})
    require(merged["merged"], "GitHub did not merge the approved release PR")
    print(f"Merged {pr['html_url']} at {merged['sha']}.")


def sync(dry_run):
    # A review of a branch that Actions pushed can't start this workflow, and
    # GitHub often delays the schedule for hours. Stay for the review instead.
    deadline = time.monotonic() + WAIT_SECONDS
    while reconcile(dry_run) and time.monotonic() < deadline:
        time.sleep(POLL_SECONDS)
        run("git", "fetch", "--quiet", "origin", "main")
        run("git", "reset", "--quiet", "--hard", "FETCH_HEAD")


if __name__ == "__main__":
    try:
        sync(os.environ.get("DRY_RUN", "true") != "false")
    except (KeyError, OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"OmniSynth tap sync failed: {error}")
