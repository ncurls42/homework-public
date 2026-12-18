// Daily backups of the checkmarks and notes (the files api/sync.js keeps in Vercel Blob).
//
// Twice a day the alarm clock (api/cron.js) copies each kid's file to
//   backups/<kid>/<YYYY-MM-DD>.json      (one per day, Denver date; kept 60 days)
// The parent page's "Restore from a backup" link (api/backup.js) can put one back.
// Before a restore, the current file is saved as backups/<kid>/before-restore-<time>.json,
// so a restore can itself be undone.
// Note: backups live in the same private Blob store, so they protect against bugs and
// mistakes, not against deleting the whole store.
import { get, put, del, list } from '@vercel/blob';

export const KEEP_DAYS = 60;
export const syncPath = kid => `sync/${kid}.json`;
const dir = kid => `backups/${kid}/`;
const opts = { access: 'private', allowOverwrite: true, addRandomSuffix: false, contentType: 'application/json' };

export const denverDay = (d = new Date()) => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Denver' }).format(d);

export async function readText(path) {
  const r = await get(path, { access: 'private', useCache: false });
  if (!r || r.statusCode !== 200) return null;
  return await new Response(r.stream).text();
}

// Copy every kid's file to today's backup, and drop the one that just turned 61 days old.
export async function backupAll(kids, now = new Date()) {
  const out = {};
  for (const kid of kids) {
    try {
      const text = await readText(syncPath(kid));
      if (text === null) { out[kid] = 'nothing to back up yet'; continue; }
      const day = denverDay(now);
      await put(`${dir(kid)}${day}.json`, text, opts);
      const old = denverDay(new Date(now.getTime() - (KEEP_DAYS + 1) * 864e5));
      await del(`${dir(kid)}${old}.json`).catch(() => {});
      out[kid] = `saved ${day}`;
    } catch (e) {
      console.error('backup failed for', kid, e);
      out[kid] = 'failed';
    }
  }
  return out;
}

// Newest first: [{ day: "2026-12-18", size }]. Only the daily ones, not before-restore copies.
export async function listBackups(kid) {
  const found = [];
  let cursor;
  do {
    const r = await list({ prefix: dir(kid), cursor, limit: 1000 });
    for (const b of r.blobs) {
      const m = b.pathname.slice(dir(kid).length).match(/^(\d{4}-\d{2}-\d{2})\.json$/);
      if (m) found.push({ day: m[1], size: b.size });
    }
    cursor = r.hasMore ? r.cursor : undefined;
  } while (cursor);
  return found.sort((a, b) => b.day.localeCompare(a.day));
}

// Put a day's checkmarks and notes back. "Page opened" history (v: keys) is kept from now,
// since it isn't something anyone edits by hand.
export async function restore(kid, day) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) throw new Error('bad day');
  const backup = await readText(`${dir(kid)}${day}.json`);
  if (backup === null) return null;
  const parse = t => { try { return JSON.parse(t).items || {}; } catch { return {}; } };
  const currentText = await readText(syncPath(kid));
  const current = currentText === null ? {} : parse(currentText);
  if (currentText !== null) {
    await put(`${dir(kid)}before-restore-${new Date().toISOString().replace(/[:.]/g, '-')}.json`, currentText, opts);
  }
  const items = {};
  for (const [k, c] of Object.entries(parse(backup))) if (k[0] !== 'v') items[k] = c;
  for (const [k, c] of Object.entries(current)) if (k[0] === 'v') items[k] = c;
  await put(syncPath(kid), JSON.stringify({ items }), { ...opts, cacheControlMaxAge: 60 });
  return items;
}
