# Homework pages for BVSD families

A small website that shows each of your kids what is **missing**, what is **due soon**, and their **grades**, straight from Infinite Campus (which also includes Schoology work). It updates itself every morning.

You get one page per kid for their phone, plus a parent page with everyone. Checkmarks and notes sync between the kids' phones and your page.

<img src="docs/sample-phone.png" alt="Example kid page on a phone" width="300">

**[👉 Try the live demo](https://homework-demo-delta.vercel.app/)** with made-up kids Sam and Ben. Tap around, check things off, add notes.

![The 5 steps](docs/steps.png)

**Using Claude, ChatGPT or another AI helper?** Great. Ask it to "read AGENTS.md in this repo and walk me through setup." That file tells it the steps and the rules, like never asking for your password.

**Before you start:** you need a free [GitHub](https://github.com/signup) account, your Infinite Campus **parent** login, and about 15 minutes. Vercel lets you sign up with your GitHub account in step 1.

---

> [!WARNING]
> **🔒 Keep your GitHub copy PRIVATE.** It stores your kids' grades, missing work and attendance. If it's public, anyone on the internet can read them. You can check any time on your copy's GitHub page under **Settings → General → Danger Zone** (it should say "This repository is currently private").

## Step 1. Press Deploy 🚀

[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new/clone?repository-url=https%3A%2F%2Fgithub.com%2Fncurls42%2Fhomework-public&project-name=homework&repository-name=homework&stores=%5B%7B%22type%22%3A%22blob%22%2C%22access%22%3A%22private%22%7D%5D)

1. Press the button above and sign in to Vercel **with GitHub**.
2. Pick a name for your copy. **Keep the repository Private** 🔒 (your kids' grades will be saved there).
3. When it offers to create **Blob storage**, say yes (this is where checkmarks and notes are kept).
4. Press **Deploy** and wait for the confetti. 🎉

This made three things, all yours: a private copy of this code on GitHub, a website on Vercel, and a little storage box.

## Step 2. Add your Infinite Campus login 🔑

Your password goes into GitHub's locked **secrets**. Nobody can read it back, not even you, and it is never shown on a page.

1. Open **your new copy** on GitHub (github.com → your profile → Repositories).
2. Go to **Settings → Secrets and variables → Actions**.
3. Press **New repository secret** and add these two:

| Name | Value |
|---|---|
| `IC_USERNAME` | your Infinite Campus parent username |
| `IC_PASSWORD` | your Infinite Campus parent password |

## Step 3. Run it once ▶️

1. Open the **Actions** tab of your copy. If GitHub asks, press the green button to turn workflows on.
2. Click **Fetch homework and grades** on the left, then **Run workflow**.
3. Wait about a minute for the green check ✅.

From now on it updates by itself twice a day, around 4 AM and 5 PM.

## Step 4. Get your links 🔗

1. Click the finished run. The summary lists your pages, like
   `/3f9c1a2b7d4e8f60/` (parent) and `/3f9c1a2b7d4e8f60/sam.html` (one per kid).
2. Find your website address in Vercel (your project → **Visit**), for example `https://homework-abc.vercel.app`.
3. Put them together: `https://homework-abc.vercel.app/3f9c1a2b7d4e8f60/sam.html`

The odd-looking folder name is random and made just for you, so nobody can guess your links. The plain website address shows an empty page on purpose.

## Step 5. Put it on the phones 📱

Open each kid's link on their phone, then **Share → Add to Home Screen** (iPhone) or **⋮ → Add to Home screen** (Android). It now opens like an app.

---

## Good to know

- **Any number of kids:** every student on your Infinite Campus parent account gets a page, whether that's 1 or 5. With one kid, the parent page simply skips the kid buttons.
- **Nicknames:** pages use each kid's first name from Infinite Campus. To use a nickname instead, create `board/names.json` in your copy like [`board/names.example.json`](board/names.example.json), for example `{"Samantha": "Sam"}`. The kid's link changes to match, so grab the new one from the next run.
- **Updates on time (optional, 5 minutes):** GitHub's free plan sometimes starts the 4 AM and 5 PM updates hours late. Vercel can nudge it on time (within 15 minutes): on GitHub, go to **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**, choose **Only select repositories** → your copy, and under **Permissions** set **Actions** to **Read and write**. Copy the token, then in Vercel open your project → **Settings → Environment Variables**, add it with the name `GITHUB_TOKEN`, and redeploy. If the token ever expires, updates simply go back to GitHub's own timing.
- **Summer break:** the automatic updates stop from the date in `board/pause_from.txt` (June 1, 2027). Change or empty that file in August to start again. Pressing **Run workflow** by hand always works.
- **Privacy:** pages tell search engines not to list them. Anyone you give a link to can see that page, so share links only with your family. Attendance shows counts and dates only, never reasons.
- **Cost:** GitHub and Vercel's free plans cover this.
- **Updates:** every Sunday your copy checks for fixes and new features here and installs them by itself. It only touches the app's code and design. Your login, kids' info, nicknames, settings, links and saved checkmarks are never touched, and neither is anything you changed yourself. If you've changed a file that an update also changes: you'll get an **App update waiting** issue on GitHub that says what's new, so you can decide. To turn updates off: **Actions → Check for app updates → ⋯ → Disable workflow**.
- **Watchdog (optional, for Claude users):** if an update fails, or the pages haven't updated in 30 hours, a free GitHub check can wake a Claude task of yours to figure out why and suggest a fix. It does nothing on good days. Steps are at the top of [`docs/watchdog.yml`](docs/watchdog.yml).
- **Made it better?** If you change your copy and it could help other families, [tell me about it](https://github.com/ncurls42/homework-public/issues/new?title=My%20improvement%3A%20). Totally optional. Only what you type is shared, and grades, names and passwords are never sent automatically. Just leave them (and your page links) out of your note, since it's public.
- **Another district?** Change `IC_BASE_URL` and `IC_APP_NAME` in `.github/workflows/fetch.yml`.

### Prefer to set it up by hand?

Press **Use this template → Create a new repository** (choose **Private**), add the secrets and run it as in steps 2 and 3, then in Vercel choose **Add New → Project**, import your copy, and add a **Blob** store (access: **Private**) under the project's **Storage** tab.

## The fine print

- This is a family project. It is not affiliated with or endorsed by BVSD, Infinite Campus or Schoology.
- Each family uses its own parent login, and is responsible for following the school's and Infinite Campus's terms of use.
- Grades and assignments here can lag behind or be wrong. Infinite Campus is the official record, so check it before acting on anything.
- Free for personal and family use, and you can change your copy. Selling it or making money from it needs a commercial license: contact me via [nearlynicole.com](https://nearlynicole.com). Full terms: [PolyForm Noncommercial 1.0.0](LICENSE). It comes as is, with no warranty.
