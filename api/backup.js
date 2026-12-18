// Restore checkmarks and notes from a daily backup (see api/_backup.js).
//
// GET  /api/backup?kid=jdog          -> { days: [{ day, size }] }   newest first
// POST /api/backup  {kid, day}       -> { items }                    puts that day back
// Needs the header x-hw-token with that kid's token, like /api/sync.
import { allowed } from './_tokens.js';
import { listBackups, restore } from './_backup.js';

const reply = (obj, status = 200) => new Response(JSON.stringify(obj), {
  status,
  headers: { 'content-type': 'application/json', 'cache-control': 'no-store', 'x-robots-tag': 'noindex' },
});

export async function GET(request) {
  const kid = new URL(request.url).searchParams.get('kid');
  if (!allowed(kid, request.headers.get('x-hw-token'))) return reply({ error: 'no' }, 403);
  return reply({ days: await listBackups(kid) });
}

export async function POST(request) {
  let body;
  try { body = JSON.parse((await request.text()).slice(0, 1000)); } catch { return reply({ error: 'bad json' }, 400); }
  const kid = body && body.kid, day = body && body.day;
  if (!allowed(kid, request.headers.get('x-hw-token'))) return reply({ error: 'no' }, 403);
  if (typeof day !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(day)) return reply({ error: 'bad day' }, 400);
  const items = await restore(kid, day);
  if (!items) return reply({ error: 'no backup for that day' }, 404);
  return reply({ items });
}
