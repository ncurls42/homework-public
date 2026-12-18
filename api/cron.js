// The on-time alarm clock for the homework update.
//
// GitHub's own schedule (in .github/workflows/fetch.yml) often starts hours late.
// So Vercel calls this page twice a day, at about 4 AM and 5 PM Denver time
// (see "schedules" in vercel.json; the free plan starts within 15 minutes), and it asks
// GitHub to start "Fetch homework and grades" right away. GitHub's schedule stays
// on as a backup.
//
// Setup (optional): in Vercel, Settings → Environment Variables, add GITHUB_TOKEN:
// a GitHub fine-grained token for this repository only, with "Actions: Read and write".
// Without it, this does nothing and GitHub's schedule works alone, as before.
// If CRON_SECRET is also set, only Vercel's alarm can use this page.
//
// Each call also saves today's backup of the checkmarks and notes (api/_backup.js).
// That part needs no setup.
//
// It never starts a second update when:
//   - one is already waiting or running,
//   - one finished fine in the last 3 hours (for example GitHub's schedule was on time),
//   - the summer pause date in board/pause_from.txt has passed.
import { readFileSync } from 'node:fs';
import { TOKENS } from './_tokens.js';
import { backupAll } from './_backup.js';

const WORKFLOW = 'fetch.yml';
const RECENT_HOURS = 3;

const reply = (obj, status = 200) => new Response(JSON.stringify(obj), {
  status,
  headers: { 'content-type': 'application/json', 'cache-control': 'no-store', 'x-robots-tag': 'noindex' },
});

function pausedSince() {
  let from = '';
  try { from = readFileSync(new URL('../board/pause_from.txt', import.meta.url), 'utf8').trim(); } catch { /* no pause */ }
  const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Denver' }).format(new Date()); // YYYY-MM-DD
  return from && today >= from ? from : '';
}

export async function GET(request) {
  const secret = process.env.CRON_SECRET;
  if (secret && request.headers.get('authorization') !== `Bearer ${secret}`) {
    return reply({ ok: false, why: 'not allowed' }, 401);
  }
  const backup = await backupAll(Object.keys(TOKENS));
  const token = process.env.GITHUB_TOKEN;
  const owner = process.env.VERCEL_GIT_REPO_OWNER, slug = process.env.VERCEL_GIT_REPO_SLUG;
  if (!token || !owner || !slug) {
    return reply({ ok: true, backup, started: false, why: 'Not set up (no GITHUB_TOKEN in Vercel). GitHub\'s own schedule still runs.' });
  }
  const paused = pausedSince();
  if (paused) return reply({ ok: true, backup, started: false, why: `Summer pause since ${paused}.` });

  const api = `https://api.github.com/repos/${owner}/${slug}/actions/workflows/${WORKFLOW}`;
  const headers = {
    authorization: `Bearer ${token}`,
    accept: 'application/vnd.github+json',
    'x-github-api-version': '2022-11-28',
    'user-agent': 'homework-alarm-clock',
  };

  const list = await fetch(`${api}/runs?per_page=10`, { headers });
  if (!list.ok) {
    console.error('GitHub said', list.status, await list.text());
    return reply({ ok: false, backup, why: `GitHub refused (${list.status}). The key may be wrong or expired.` }, 502);
  }
  const runs = (await list.json()).workflow_runs || [];
  if (runs.some(r => r.status !== 'completed')) {
    return reply({ ok: true, backup, started: false, why: 'An update is already waiting or running.' });
  }
  const cutoff = Date.now() - RECENT_HOURS * 3600e3;
  if (runs.some(r => r.conclusion === 'success' && Date.parse(r.updated_at) > cutoff)) {
    return reply({ ok: true, backup, started: false, why: `Already updated in the last ${RECENT_HOURS} hours.` });
  }

  const go = await fetch(`${api}/dispatches`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ ref: process.env.VERCEL_GIT_COMMIT_REF || 'main' }),
  });
  if (!go.ok) {
    console.error('GitHub said', go.status, await go.text());
    return reply({ ok: false, backup, why: `GitHub refused to start it (${go.status}).` }, 502);
  }
  return reply({ ok: true, backup, started: true });
}
