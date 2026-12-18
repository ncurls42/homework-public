// Shares checkmarks and notes between the kids' phones and the parent page.
// kid.html still keeps everything in localStorage, exactly like before; this
// file quietly copies changes to /api/sync and brings back changes made on
// other devices. If the internet is down, changes wait and go out later.
(() => {
  const TOKENS = /*SYNC*/null/*END*/;           // filled in by build_page.py: { kidId: token }
  if (!TOKENS || !window.fetch) return;
  const get = n => { try { return JSON.parse(localStorage.getItem(n) || "null"); } catch (e) { return null; } };
  const set = (n, v) => { try { localStorage.setItem(n, JSON.stringify(v)); } catch (e) {} };
  const kids = {};
  // base: what we last agreed with the server. pending: our changes not yet saved there.
  const S = id => kids[id] ||= { base: get("hw-sync-base-" + id) || {}, pending: get("hw-sync-pend-" + id) || {}, cb: null, timer: 0, busy: false };
  const keep = id => { set("hw-sync-base-" + id, S(id).base); set("hw-sync-pend-" + id, S(id).pending); };
  const flat = (done, notes) => {
    const o = {};
    for (const [k, v] of Object.entries(done || {})) o["d:" + k] = v;
    for (const [k, v] of Object.entries(notes || {})) o["n:" + k] = v;
    return o;
  };
  const call = (id, body) => fetch("/api/sync" + (body ? "" : "?kid=" + encodeURIComponent(id)), {
    method: body ? "POST" : "GET",
    headers: { "x-hw-token": TOKENS[id], ...(body ? { "content-type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store",
  }).then(r => r.ok ? r.json() : Promise.reject(r.status));

  // Server copy + our unsaved changes on top -> new done/notes for the page.
  const apply = (id, items) => {
    const s = S(id), base = {};
    for (const [k, c] of Object.entries(items || {})) if (c && c.v !== null) base[k] = c.v;
    s.base = { ...base };
    for (const [k, c] of Object.entries(s.pending)) { if (c.v === null) delete base[k]; else base[k] = c.v; }
    keep(id);
    const done = {}, notes = {};
    for (const [k, v] of Object.entries(base)) (k[0] === "d" ? done : notes)[k.slice(2)] = v;
    // Same localStorage names kid.html uses, so a kid not on screen is up to date too.
    set("hw-done-" + id, done); set("hw-notes-" + id, notes);
    if (s.cb) s.cb(id, done, notes);
  };

  const push = id => {
    const s = S(id);
    clearTimeout(s.timer);
    if (!TOKENS[id] || !Object.keys(s.pending).length) return;
    if (s.busy) { s.timer = setTimeout(() => push(id), 1000); return; }
    const sent = { ...s.pending };
    s.busy = true;
    call(id, { kid: id, changes: sent }).then(r => {
      for (const [k, c] of Object.entries(sent)) if (s.pending[k] && s.pending[k].t === c.t) delete s.pending[k];
      apply(id, r.items);
    }).catch(() => { s.timer = setTimeout(() => push(id), 30000); })  // offline? try again soon
      .finally(() => { s.busy = false; });
  };

  window.HWSYNC = {
    // Call after done/notes change. Works out what changed since last time.
    saved(id, done, notes) {
      if (!TOKENS[id]) return;
      const s = S(id), cur = flat(done, notes), now = Date.now();
      for (const k of new Set([...Object.keys(cur), ...Object.keys(s.base)])) {
        if (cur[k] === s.base[k]) continue;
        s.pending[k] = { v: cur[k] === undefined ? null : cur[k], t: now };
        if (cur[k] === undefined) delete s.base[k]; else s.base[k] = cur[k];
      }
      keep(id);
      clearTimeout(s.timer);
      s.timer = setTimeout(() => push(id), 1500);   // wait for typing to pause
    },
    // Fetch the latest from the server; onChange(id, done, notes) gets the result.
    pull(id, onChange) {
      if (!TOKENS[id]) return;
      const s = S(id);
      s.cb = onChange; HWSYNC.current = id;
      call(id).then(r => { apply(id, r.items); push(id); }).catch(() => {});
    },
    // Parent page: daily backups of one kid's checkmarks and notes, newest first.
    backups(id) {
      return fetch("/api/backup?kid=" + encodeURIComponent(id), { headers: { "x-hw-token": TOKENS[id] }, cache: "no-store" })
        .then(r => r.ok ? r.json() : Promise.reject(r.status)).then(r => r.days || []);
    },
    // Put a day's backup back, then show it here (other devices catch up when they next open).
    restore(id, day) {
      const s = S(id);
      return fetch("/api/backup", { method: "POST", cache: "no-store",
        headers: { "x-hw-token": TOKENS[id], "content-type": "application/json" }, body: JSON.stringify({ kid: id, day }) })
        .then(r => r.ok ? r.json() : Promise.reject(r.status))
        .then(r => { s.pending = {}; apply(id, r.items); });
    },
  };
  // When a phone wakes the page back up, catch up with other devices.
  document.addEventListener("visibilitychange", () => {
    const id = HWSYNC.current;
    if (document.visibilityState === "visible" && id) HWSYNC.pull(id, S(id).cb);
    if (document.visibilityState === "hidden" && id) push(id);
  });
})();
