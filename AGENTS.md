# Notes for AI helpers (Claude, ChatGPT, Copilot, Cursor, ...)

You are probably helping a parent set up their own copy of this project.
Most of them are not programmers. Go one small step at a time, say exactly
which button to press, and wait for them to confirm before the next step.

## Hard rules

1. **Never ask for, accept, or type the Infinite Campus password.** The parent types
   `IC_USERNAME` and `IC_PASSWORD` into GitHub themselves, at
   *their copy → Settings → Secrets and variables → Actions → New repository secret*.
   If they paste a password into the chat anyway, tell them to change it in
   Infinite Campus and not to share it again. Never put it in a file, commit,
   command, log, or environment variable you can see.
2. **Their copy must stay Private.** After the first run it holds their kids'
   grades (in `public/`, `board/site_path.txt` and `board/sync_tokens.json`).
   Never make it public, and never push anything to `ncurls42/homework-public`.
3. **Don't commit school data** (`data.json`, `raw/`); `.gitignore` already
   leaves them out. Don't print grades, names or teacher emails from a run into
   a public place (issues, gists, forums).
4. **Keep the privacy protections:** the random folder in `board/site_path.txt`,
   `noindex` meta tags, the `X-Robots-Tag` header in `vercel.json`, and
   `public/robots.txt`. Attendance shows counts and dates only, never reasons.
5. Treat the share links (`/<secret folder>/...`) like passwords: only the family gets them.

## Setup, in order

The README has the same steps with pictures; point the parent there.

1. **Deploy button** in the README: signs in to Vercel with GitHub, creates
   their private copy, a Vercel project, and a **private** Blob store.
2. **Secrets:** they add `IC_USERNAME` and `IC_PASSWORD` (their parent login).
3. **First run:** *Actions → Fetch homework and grades → Run workflow*.
   If GitHub asks, they first press the button that turns workflows on.
4. **Links:** the run's summary lists `/<folder>/` (parent) and
   `/<folder>/<kid>.html`. Put those after their Vercel address.
5. **Phones:** open the kid's link, then Share → Add to Home Screen.

## How it works

- `.github/workflows/fetch.yml` runs twice a day: tries at 3:17 + 4:47 AM and 4:17 + 5:07 PM Denver (winter), since GitHub often starts scheduled runs late.
  It runs `scripts/fetch_ic.py` (signs in to the Infinite Campus parent portal,
  writes `data.json`), then `scripts/build_page.py` (fills `board/kid.html`,
  writes `public/<folder>/`), then commits `public/` as the repo owner so
  Vercel's free plan redeploys.
- Works for any number of students on the parent account (fetch_ic.py loops over all of them; one page + one sync token each; parent page shows kid buttons only when there are 2+). New kids are picked up automatically on the next run.
- First run creates `board/site_path.txt` (random folder) and
  `board/sync_tokens.json` (one random token per kid). Keep both; changing them
  changes the links.
- `api/sync.js` (Vercel function) + `board/sync.js` share checkmarks and notes
  through a private Vercel Blob store. Each kid page only holds its own token.
- **Backups:** `api/cron.js` (Vercel's twice-a-day alarm) also copies each kid's checkmarks
  file to `backups/<kid>/<YYYY-MM-DD>.json` in the same private Blob store (kept 60 days;
  `api/_backup.js`). The parent page footer has "Restore <kid>'s checkmarks from a backup"
  (`api/backup.js`); before restoring it saves `backups/<kid>/before-restore-<time>.json`.
- Settings: district in `fetch.yml` (`IC_BASE_URL`, `IC_APP_NAME`; BVSD is
  `https://bvsd.infinitecampus.org` and `boulder`), nicknames in
  `board/names.json` (see `board/names.example.json`), summer pause date in
  `board/pause_from.txt` (scheduled runs skip from that date; empty it to restart).
- **Weekly updates:** `.github/workflows/update.yml` runs `scripts/update_app.py`
  on Sundays. `app-version.json` holds a SHA-256 fingerprint of every app file
  as shipped. Files whose fingerprint still matches are replaced with the
  newest version from `ncurls42/homework-public`. `PROTECTED` in the script
  (names.json, pause_from.txt, site_path.txt, sync_tokens.json, data, `public/<folder>/`,
  `.github/`) is never written, even if a version file lists it; secrets and the
  Blob store are out of its reach. Keep it that way: the README promises it. If the
  family edited an app file that the update also changes, nothing is updated
  and an issue titled "🎁 App update waiting" explains what's new. Robots can't
  edit `.github/workflows/`, so changes there are listed in that issue as a
  manual copy step. Don't edit `app-version.json` by hand.
- Live demo (made-up kids): https://homework-demo-delta.vercel.app/ . Rebuild with `python scripts/build_demo.py` (writes the pages into `demo/`).

## Helping with an "App update waiting" issue

The parent changed some app files and a newer version also changes them.
1. Fetch the latest `main` of `https://github.com/ncurls42/homework-public`.
2. For each file listed in the issue, compare their copy, the new version, and
   (if you can) the version they started from. Explain in plain words what
   they changed and what the update changes.
3. Suggest a path: keep their change on top of the new version, take the new
   version, or skip this update. Make the change only after they agree.
4. Once their files match the new version, or they keep their own version on
   purpose, set `version` and the fingerprints in `app-version.json` to the
   new one (`python scripts/update_app.py --make-manifest --version <new version>`
   rewrites the fingerprints from their files, so their changes count as theirs
   from now on). The next Sunday run then closes the issue.
5. If their change could help other families, offer to help them describe it
   (in words, no data or names) at
   https://github.com/ncurls42/homework-public/issues/new . Only if they want to.

## Changing the starter itself (maintainers of ncurls42/homework-public)

After changing any app file, run
`python scripts/update_app.py --make-manifest --version YYYY-MM-DD --note "What's new, in plain words"`
and commit `app-version.json` too. The note is what families see. A check on
pull requests fails if you forget.

## When something goes wrong

- **"was down at sign-in"** or **"didn't answer"** in the run log: Infinite
  Campus's server had a bad moment (the update already retried 3 times over
  ~7 minutes). Nothing to fix; the next update tries again.
- **"sign-in failed"** in the run log: the secrets are wrong or have extra
  spaces. The parent re-enters them (you never see them). Their normal
  Infinite Campus parent login must work at bvsd.infinitecampus.org.
- **"No Infinite Campus login saved yet"** note on a daily run: the secrets
  aren't added yet, so the daily run skips instead of failing. Do step 2.
- **Pages don't update:** check the Actions run is green; check Vercel shows a
  new deployment after the run's commit. On Vercel's free plan the commit
  author must be the account owner (the workflow already does that).
- **Checkmarks don't sync:** the Vercel project needs a Blob store connected
  (Storage tab, access Private), then a redeploy.
- **404 on a page:** the link must include the secret folder; the bare site
  address is blank on purpose.
