// Saves the kids' checkmarks and notes so the parent page and the kids' phones
// see the same thing. One small private file per kid in Vercel Blob storage.
//
// GET  /api/sync?kid=sam            -> { items }
// POST /api/sync  {kid, changes}     -> { items }   (merges, newest change wins)
// Every call needs the header x-hw-token with that kid's token from
// board/sync_tokens.json (the build puts it into the kid's page).
import { get, put, BlobPreconditionFailedError } from '@vercel/blob';
import { readFileSync } from 'node:fs';
import { timingSafeEqual } from 'node:crypto';

// The tokens file is made by the first "Fetch homework and grades" run.
let TOKENS = {};
try { TOKENS = JSON.parse(readFileSync(new URL('../board/sync_tokens.json', import.meta.url), 'utf8')); } catch { /* not made yet */ }
const MAX_ITEMS = 1500;     // plenty: one per assignment checkmark or note
const MAX_CHANGES = 400;    // per request
const MAX_KEY = 400;
const MAX_NOTE = 2000;
const TOMBSTONE_DAYS = 30;  // how long we remember "unchecked" so old devices don't bring it back

const reply = (obj, status = 200) => new Response(JSON.stringify(obj), {
  status,
  headers: { 'content-type': 'application/json', 'cache-control': 'no-store', 'x-robots-tag': 'noindex' },
});

function allowed(kid, token) {
  if (typeof kid !== 'string' || !Object.hasOwn(TOKENS, kid) || typeof token !== 'string') return false;
  const a = Buffer.from(token), b = Buffer.from(TOKENS[kid]);
  return a.length === b.length && timingSafeEqual(a, b);
}

const path = kid => `sync/${kid}.json`;

async function read(kid) {
  const r = await get(path(kid), { access: 'private', useCache: false });
  if (!r || r.statusCode !== 200) return { items: {}, etag: undefined };
  const text = await new Response(r.stream).text();
  let items = {};
  try { items = JSON.parse(text).items || {}; } catch { /* start fresh */ }
  return { items, etag: r.blob.etag };
}

function clean(changes, now) {
  if (!changes || typeof changes !== 'object' || Array.isArray(changes)) return null;
  const out = {};
  const entries = Object.entries(changes);
  if (entries.length > MAX_CHANGES) return null;
  for (const [k, c] of entries) {
    if (typeof k !== 'string' || k.length > MAX_KEY || !/^[dn]:/.test(k)) return null;
    if (!c || typeof c !== 'object' || typeof c.t !== 'number' || !Number.isFinite(c.t)) return null;
    const v = c.v;
    if (v !== null) {
      if (k[0] === 'd' && (typeof v !== 'number' || !Number.isFinite(v))) return null;
      if (k[0] === 'n' && (typeof v !== 'string' || v.length > MAX_NOTE)) return null;
    }
    out[k] = { v, t: Math.min(c.t, now + 60_000) };  // no "future" changes that can never be undone
  }
  return out;
}

function merge(items, changes, now) {
  for (const [k, c] of Object.entries(changes)) {
    if (!items[k] || c.t >= items[k].t) items[k] = c;
  }
  const old = now - TOMBSTONE_DAYS * 864e5;
  for (const [k, c] of Object.entries(items)) if (c.v === null && c.t < old) delete items[k];
  const keys = Object.keys(items);
  if (keys.length > MAX_ITEMS) {
    keys.sort((a, b) => items[a].t - items[b].t).slice(0, keys.length - MAX_ITEMS).forEach(k => delete items[k]);
  }
  return items;
}

export async function GET(request) {
  const kid = new URL(request.url).searchParams.get('kid');
  if (!allowed(kid, request.headers.get('x-hw-token'))) return reply({ error: 'no' }, 403);
  const { items } = await read(kid);
  return reply({ items });
}

export async function POST(request) {
  const raw = await request.text();
  if (raw.length > 200_000) return reply({ error: 'too big' }, 413);
  let body;
  try { body = JSON.parse(raw); } catch { return reply({ error: 'bad json' }, 400); }
  const kid = body && body.kid;
  if (!allowed(kid, request.headers.get('x-hw-token'))) return reply({ error: 'no' }, 403);
  const now = Date.now();
  const changes = clean(body.changes, now);
  if (!changes) return reply({ error: 'bad changes' }, 400);

  for (let attempt = 0; attempt < 4; attempt++) {
    const { items, etag } = await read(kid);
    if (!Object.keys(changes).length) return reply({ items });
    merge(items, changes, now);
    try {
      await put(path(kid), JSON.stringify({ items }), {
        access: 'private',
        allowOverwrite: true,
        addRandomSuffix: false,
        contentType: 'application/json',
        cacheControlMaxAge: 60,
        ...(etag ? { ifMatch: etag } : {}),
      });
      return reply({ items });
    } catch (e) {
      if (!(e instanceof BlobPreconditionFailedError)) throw e;
      // Someone else saved at the same moment: read again and merge again.
    }
  }
  return reply({ error: 'busy, try again' }, 409);
}
