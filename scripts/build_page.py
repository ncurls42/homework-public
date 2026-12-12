"""Build the homework pages from data.json.

public/<folder>/index.html     the parent page (all kids)
public/<folder>/<kid>.html     one phone page per kid

<folder> is a random, hard-to-guess name made the first time this runs and
saved in board/site_path.txt. Each install gets its own.
"""
import html
import json
import os
import re
import secrets
import shutil
from pathlib import Path

data = json.loads(Path("data.json").read_text())
# Optional nicknames, e.g. {"Samantha": "Sam"}. See board/names.example.json.
names = json.loads(Path("board/names.json").read_text()) if Path("board/names.json").exists() else {}
seen = set()
for kid in data["kids"]:
    kid["file"] = kid["name"].lower()  # file name stays the same even if the nickname changes
    kid["name"] = names.get(kid["name"], kid["name"])
    kid["id"] = re.sub(r"[^a-z0-9]+", "-", kid["name"].lower()).strip("-") or "kid"
    if kid["id"] in seen or kid["id"] == "index":  # two kids with the same name? number them
        kid["id"] += f"-{len(seen) + 1}"
    seen.add(kid["id"])  # don't put school ID numbers on a shareable page
    kid["asOf"] = data["asOf"]


def fill(template, payload, app=""):
    blob = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return Path(template).read_text().replace("/*DATA*/null/*END*/", blob).replace("<!--APP-->", app)


def app_tags(page, title):
    """Home-screen icon + app manifest, so "Add to Home Screen" opens it like an app."""
    name = page.rsplit(".", 1)[0] or "index"
    manifest = {"name": title, "short_name": title.split("'")[0][:12] if "'" in title else "Homework",
                "start_url": page or "./", "scope": "./", "display": "standalone",
                "background_color": "#1f4fd1", "theme_color": "#1f4fd1",
                "icons": [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png"},
                          {"src": "icon-512.png", "sizes": "512x512", "type": "image/png"}]}
    (pub / f"{name}.webmanifest").write_text(json.dumps(manifest, indent=1))
    return (f'<link rel="manifest" href="{name}.webmanifest">\n'
            f'<link rel="apple-touch-icon" href="apple-touch-icon.png">\n'
            f'<meta name="apple-mobile-web-app-title" content="{html.escape(manifest["short_name"])}">\n'
            f'<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">')


for kid in data["kids"]:
    kid.pop("file")

# The folder name is random so the pages can't be found by guessing;
# the bare site address shows a blank page.
path_file = Path("board/site_path.txt")
secret = path_file.read_text().strip() if path_file.exists() else ""
if not secret:
    secret = secrets.token_hex(8)
    path_file.write_text(secret + "\n")
    print("Made a new secret folder name for your pages.")
pub = Path("public") / secret
pub.mkdir(parents=True, exist_ok=True)
Path("public/index.html").write_text("<!doctype html><meta name=robots content=noindex><title>Nothing here</title>")
Path("public/robots.txt").write_text("User-agent: *\nDisallow: /\n")
for icon in Path("board/icons").glob("*.png"):
    shutil.copy(icon, pub / icon.name)
(pub / "index.html").write_text(fill("board/kid.html", data, app_tags("", "Homework")))
for kid in data["kids"]:
    page = f"{kid['id']}.html"  # e.g. sam.html
    (pub / page).write_text(fill("board/kid.html", kid, app_tags(page, f"{kid['name']}'s homework")))

# Checkmark and note sharing (board/sync.js + api/sync.js). Only the Vercel
# copies get it, since /api/sync lives on Vercel. Each kid's page only gets
# its own kid's token; the parent page gets all of them.
# Each kid gets a random token, made the first time this runs.
tok_file = Path("board/sync_tokens.json")
tokens = json.loads(tok_file.read_text()) if tok_file.exists() else {}
for kid in data["kids"]:
    tokens.setdefault(kid["id"], secrets.token_urlsafe(24))
tok_file.write_text(json.dumps(tokens, indent=1) + "\n")
sync_js = Path("board/sync.js").read_text()
for page in pub.glob("*.html"):
    kid_id = page.stem
    mine = tokens if page.stem == "index" else {kid_id: tokens[kid_id]} if kid_id in tokens else None
    if mine is None:
        continue
    code = sync_js.replace("/*SYNC*/null/*END*/", json.dumps(mine))
    html = page.read_text()
    page.write_text(html.replace("<!--SYNC-->", f"<script>\n{code}</script>", 1))
    print(f"Added sharing to {page}")

# Tell the person running this where their pages are.
lines = ["## Your homework pages", "",
         "Put these after your Vercel web address (for example `https://my-homework.vercel.app`):", "",
         f"- Parent page: `/{secret}/`"]
lines += [f"- {k['name']}'s page: `/{secret}/{k['id']}.html`" for k in data["kids"]]
lines += ["", "Keep these links private: anyone with a link can see that page."]
print("\n".join(lines))
if os.environ.get("GITHUB_STEP_SUMMARY"):
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
        f.write("\n".join(lines) + "\n")
