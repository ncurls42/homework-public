// Shared by api/sync.js and api/backup.js: each kid's secret token, and the check.
// (Files starting with "_" in api/ are helpers, not web addresses.)
import { readFileSync } from 'node:fs';
import { timingSafeEqual } from 'node:crypto';

// Made by the first update run; until then there are no kids to share or back up.
export const TOKENS = (() => {
  try { return JSON.parse(readFileSync(new URL('../board/sync_tokens.json', import.meta.url), 'utf8')); } catch { return {}; }
})();

export function allowed(kid, token) {
  if (typeof kid !== 'string' || !Object.hasOwn(TOKENS, kid) || typeof token !== 'string') return false;
  const a = Buffer.from(token), b = Buffer.from(TOKENS[kid]);
  return a.length === b.length && timingSafeEqual(a, b);
}
