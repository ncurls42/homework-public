"""Keep a family's copy up to date with the starter app (ncurls42/homework-public).

Runs once a week from .github/workflows/update.yml in each family's copy.

How it decides what to do:
- app-version.json lists every *app* file (code and design) with a fingerprint
  (SHA-256) of how it looked when shipped. Family data, logins, nicknames
  (board/names.json), the summer pause date and the built pages are never on that
  list, so they are never touched.
- If a file still matches its fingerprint, the family hasn't changed it, so it is
  safe to replace with the new version.
- If the family HAS changed a file that the new version also changes, nothing is
  updated. Instead an issue "App update waiting" explains what's new, so they can
  decide (or ask their AI helper to merge the two).
- Files in .github/workflows/ can't be changed by a robot (GitHub doesn't allow
  it), so if one of those changed, the issue explains the one manual step.

Maintainers (in ncurls42/homework-public): after changing any app file, run
    python scripts/update_app.py --make-manifest --version YYYY-MM-DD --note "What's new, in plain words"
and commit app-version.json with your change. `--check` verifies it is current.
"""
import argparse
import fnmatch
import hashlib
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

UPSTREAM_REPO = "ncurls42/homework-public"
MANIFEST = "app-version.json"

# What counts as "the app". Everything else (data, settings, pages, the demo) is left alone.
APP_FILES = [
    "scripts/fetch_ic.py",
    "scripts/build_page.py",
    "scripts/update_app.py",
    "board/kid.html",
    "board/sync.js",
    "board/names.example.json",
    "board/icons/*",
    "api/sync.js",
    "api/cron.js",
    "public/index.html",
    "public/robots.txt",
    "package.json",
    "vercel.json",
    "README.md",
    "AGENTS.md",
    "CLAUDE.md",
    "LICENSE",
    "docs/*",
]
# Never written by the updater, whatever a new version's app-version.json says: logins live
# in GitHub secrets (this script can't see them); these files hold the family's nicknames,
# settings, secret links, kids' info and built pages. Checkmarks and notes live in their
# Vercel Blob store, which this script can't reach. Anything they changed themselves is
# never overwritten either (see edited_files).
PROTECTED = [
    "board/names.json", "board/pause_from.txt", "board/site_path.txt", "board/sync_tokens.json",
    "data.json", "raw/*", "site/*", "public/*/*", ".github/*", ".env*",
]


def is_protected(path):
    return (path.startswith("/") or ".." in path.split("/")
            or any(fnmatch.fnmatch(path, p) for p in PROTECTED))


# Robots may not edit these, so changes to them need one manual step.
MANUAL_FILES = [".github/workflows/*.yml"]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args, check=True) -> str:
    return subprocess.run(["git", *args], check=check, capture_output=True, text=True).stdout


def list_files(patterns):
    files = git("ls-files").split("\n")
    return sorted(f for f in files if f and any(fnmatch.fnmatch(f, p) for p in patterns))


def fingerprints(patterns):
    return {f: sha(Path(f).read_bytes()) for f in list_files(patterns) if Path(f).exists()}


# ---------- maintainer side ----------

def make_manifest(version, note):
    old = json.loads(Path(MANIFEST).read_text()) if Path(MANIFEST).exists() else {}
    notes = old.get("notes", [])
    if note:
        notes = [n for n in notes if n["version"] != version]
        notes.insert(0, {"version": version, "note": note})
    manifest = {
        "about": "Fingerprints of the app files, used by scripts/update_app.py to update family copies safely. Don't edit by hand.",
        "version": version or old.get("version"),
        "files": fingerprints(APP_FILES),
        "manual_files": fingerprints(MANUAL_FILES),
        "notes": notes[:30],
    }
    Path(MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Wrote {MANIFEST} for version {manifest['version']} ({len(manifest['files'])} app files).")


def check_manifest():
    m = json.loads(Path(MANIFEST).read_text())
    bad = [f for f in m["files"] if is_protected(f)]
    if bad:
        print("::error::These must never be sent to families' copies: " + ", ".join(bad))
        sys.exit(1)
    stale = [f for f, h in fingerprints(APP_FILES).items() if m["files"].get(f) != h]
    stale += [f for f in m["files"] if not Path(f).exists()]
    stale += [f for f, h in fingerprints(MANUAL_FILES).items() if m["manual_files"].get(f) != h]
    if stale:
        print("::error::app-version.json is out of date for: " + ", ".join(sorted(set(stale))))
        print("Run: python scripts/update_app.py --make-manifest --version YYYY-MM-DD --note \"What's new\"")
        sys.exit(1)
    print(f"app-version.json is current (version {m['version']}).")


# ---------- family side ----------

def fetch_upstream(url):
    git("fetch", "--quiet", "--depth=1", url, "main")
    return lambda path: subprocess.run(["git", "show", f"FETCH_HEAD:{path}"], check=True, capture_output=True).stdout


def edited_files(mine, names):
    """App files the family changed since they were shipped (fingerprint no longer matches)."""
    out = []
    for f in names:
        p = Path(f)
        shipped = mine.get(f)
        if shipped is None:
            if p.exists():
                out.append(f)  # a file of theirs where the new version wants to put one
        elif not p.exists() or sha(p.read_bytes()) != shipped:
            out.append(f)
    return out


def whats_new(new, since):
    return [n for n in new.get("notes", []) if n["version"] > (since or "")]


def update(dry_run=False):
    url = os.environ.get("UPSTREAM_URL", f"https://github.com/{UPSTREAM_REPO}")
    mine = json.loads(Path(MANIFEST).read_text())
    upstream = fetch_upstream(url)
    new = json.loads(upstream(MANIFEST))

    # Workflow files that changed upstream and haven't been copied over by hand yet.
    # Once we've asked, any edit to the file (e.g. copied, but kept their district lines) counts as done.
    asked = mine.get("manual_asked", {})
    manual = []
    for f, h in new.get("manual_files", {}).items():
        local = sha(Path(f).read_bytes()) if Path(f).exists() else ""
        if mine.get("manual_files", {}).get(f) != h and local != h and asked.get(f, local) == local:
            manual.append(f)

    if new["version"] <= mine["version"]:
        print(f"Up to date (version {mine['version']}).")
        if manual:
            open_waiting_issue(mine["version"], whats_new(new, mine.get("manual_since")), [], manual, dry_run)
        else:
            close_waiting_issue(dry_run)
        return

    blocked = [f for f in new["files"] if is_protected(f)]
    if blocked:  # a safety net: never true for a correct version file
        print("::warning::Ignoring protected files in the new version: " + ", ".join(blocked))
    old_files = {f: h for f, h in mine["files"].items() if not is_protected(f)}
    new_files = {f: h for f, h in new["files"].items() if not is_protected(f)}
    changing = [f for f in new_files if old_files.get(f) != new_files[f]]
    removing = [f for f in old_files if f not in new_files]
    conflicts = edited_files(old_files, changing + removing)
    notes = whats_new(new, mine["version"])

    if conflicts:
        print("You've changed these app files yourself, so nothing was updated: " + ", ".join(conflicts))
        open_waiting_issue(new["version"], notes, conflicts, manual, dry_run)
        return

    for f in changing:
        Path(f).parent.mkdir(parents=True, exist_ok=True)
        Path(f).write_bytes(upstream(f))
    for f in removing:
        Path(f).unlink(missing_ok=True)
    # Record what was shipped. Workflow files still waiting for the manual step keep their
    # old fingerprint, and we remember how they looked when we asked.
    new_mine = dict(new)
    new_mine["files"] = new_files
    new_mine["manual_files"] = {f: (h if f not in manual else mine.get("manual_files", {}).get(f, ""))
                                for f, h in new.get("manual_files", {}).items()}
    if manual:
        new_mine["manual_asked"] = {f: asked.get(f) or (sha(Path(f).read_bytes()) if Path(f).exists() else "")
                                    for f in manual}
        new_mine["manual_since"] = mine.get("manual_since") or mine["version"]
    Path(MANIFEST).write_text(json.dumps(new_mine, indent=2) + "\n")

    summary = [f"## Updated the app to version {new['version']} 🎉", ""]
    summary += [f"- {n['note']}" for n in notes] or ["- Small fixes."]
    summary += ["", f"Files updated: {', '.join(changing + removing) or 'none'}. "
                "Your login, kids' info, nicknames, settings, links and saved checkmarks "
                "were not touched, and never will be. Neither was anything you changed yourself."]
    write_summary("\n".join(summary))
    print("\n".join(summary))

    if not dry_run:
        git("config", "user.name", os.environ.get("OWNER_NAME", "homework-app"))
        git("config", "user.email", os.environ.get("OWNER_EMAIL", "homework-app@users.noreply.github.com"))
        git("add", "-A", "--", MANIFEST, *changing, *removing)
        msg = f"App update {new['version']}\n\n" + "\n".join(f"- {n['note']}" for n in notes)
        git("commit", "-m", msg)
        git("push")

    if manual:
        open_waiting_issue(new["version"], notes, [], manual, dry_run)
    else:
        close_waiting_issue(dry_run)


ISSUE_TITLE = "🎁 App update waiting"


def issue_body(version, notes, conflicts, manual):
    share = ("https://github.com/" + UPSTREAM_REPO + "/issues/new?title="
             + urllib.request.quote("My improvement: ") + "&body="
             + urllib.request.quote(
                 "What I changed, and why it's better:\n\n\n"
                 "(Please don't paste grades, names, links to your pages, or passwords. "
                 "Your AI helper can describe the change for you.)"))
    lines = [f"**Version {version}** of the homework app is ready.", "", "### What's new"]
    lines += [f"- {n['note']}" for n in notes] or ["- Small fixes."]
    if conflicts:
        lines += ["", "### ⚠️ Not installed: you've changed the app yourself",
                  "Updating would overwrite your changes to:", ""]
        lines += [f"- `{f}`" for f in conflicts]
        lines += ["", "Ask your AI helper: *\"Compare my copy with the latest ncurls42/homework-public "
                  "and suggest how to keep my changes and get the update.\"*"]
    if manual:
        lines += ["", "### One step only you can do",
                  "GitHub doesn't let robots change these files. Copy the new version over yours "
                  "(or ask your AI helper to), keeping your district lines if you changed them:", ""]
        lines += [f"- [`{f}`](https://github.com/{UPSTREAM_REPO}/blob/main/{f})" for f in manual]
    lines += ["", "### Made it better? 💡",
              f"If you've changed something that could help other families, Nicole would love to hear about it: "
              f"[share your idea]({share}). Optional. Only what you type is shared, and grades, names and passwords are never sent automatically. Just leave them out of your note.",
              "", "_This note closes itself once you're up to date (checked every Sunday, or now via "
              "Actions → Check for app updates → Run workflow)._"]
    return "\n".join(lines)


def github(method, path, body=None):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{path}", method=method,
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                 "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read() or "null")


def find_waiting_issue():
    for i in github("GET", "/issues?state=open&per_page=100") or []:
        if i["title"].startswith(ISSUE_TITLE) and "pull_request" not in i:
            return i


def open_waiting_issue(version, notes, conflicts, manual, dry_run):
    title, body = f"{ISSUE_TITLE}: version {version}", issue_body(version, notes, conflicts, manual)
    write_summary(f"# {title}\n\n{body}")
    if dry_run:
        print(f"\n--- would open issue ---\n# {title}\n\n{body}")
        return
    existing = find_waiting_issue()
    if existing:
        github("PATCH", f"/issues/{existing['number']}", {"title": title, "body": body})
    else:
        github("POST", "/issues", {"title": title, "body": body})


def close_waiting_issue(dry_run):
    if dry_run:
        return
    existing = find_waiting_issue()
    if existing:
        github("POST", f"/issues/{existing['number']}/comments", {"body": "You're up to date now. Closing this. ✅"})
        github("PATCH", f"/issues/{existing['number']}", {"state": "closed"})


def write_summary(text):
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(text + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--make-manifest", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--version")
    ap.add_argument("--note")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.make_manifest:
        make_manifest(a.version, a.note)
    elif a.check:
        check_manifest()
    else:
        update(a.dry_run)
