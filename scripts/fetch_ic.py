"""Fetch homework and grades from Infinite Campus (parent portal) and write data.json.

Reads the parent login from environment variables, which GitHub fills from
the repository's encrypted secrets. Nothing here prints or saves a password.
"""
import math
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

BASE = os.environ.get("IC_BASE_URL", "https://bvsd.infinitecampus.org").rstrip("/")
APP = os.environ.get("IC_APP_NAME", "boulder")
USER = os.environ.get("IC_USERNAME", "")
PASSWORD = os.environ.get("IC_PASSWORD", "")
OUT = Path(os.environ.get("OUT_FILE", "data.json"))
RAW = Path("raw")
UPCOMING_DAYS = 14
TZ = ZoneInfo(os.environ.get("TIMEZONE", "America/Denver"))


def die(msg):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


# Infinite Campus sometimes has a bad moment (HTTP 502/503/504, or no answer).
# That's their server, not your login. So wait a bit and try again: 3 tries,
# 2 and then 5 minutes apart, before giving up.
RETRY_WAITS = [int(x) for x in os.environ.get("IC_RETRY_WAITS", "120,300").split(",") if x]
SERVER_HICCUP = {429, 500, 502, 503, 504}


def ask(s, method, url, **kw):
    for attempt, wait in enumerate(RETRY_WAITS + [None], start=1):
        try:
            r = s.request(method, url, timeout=60, **kw)
            if r.status_code not in SERVER_HICCUP:
                return r
            problem = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            r, problem = None, type(e).__name__
        if wait is None:
            break
        print(f"Infinite Campus hiccup ({problem}) on try {attempt}. Trying again in {wait // 60} min.")
        time.sleep(wait)
    if r is None:
        die(f"Infinite Campus didn't answer after {len(RETRY_WAITS) + 1} tries ({problem}). "
            "Their server seems to be down; your login is fine. The next update will try again.")
    return r


def login(s):
    if not USER or not PASSWORD:
        die("IC_USERNAME or IC_PASSWORD secret is missing. Add them in Settings > Secrets and variables > Actions (README step 2).")
    r = ask(
        s, "POST", f"{BASE}/campus/verify.jsp",
        data={"nonBrowser": "true", "username": USER, "password": PASSWORD,
              "appName": APP, "portalLoginPage": "parents"},
    )
    if r.status_code in SERVER_HICCUP:
        die(f"Infinite Campus was down at sign-in (HTTP {r.status_code}, {len(RETRY_WAITS) + 1} tries). "
            "That's their server; your login is fine. The next update will try again.")
    if r.status_code != 200 or "password-error" in r.text:
        die(f"Infinite Campus sign-in failed (HTTP {r.status_code}). Check the username, password, or app name '{APP}'.")
    print("Signed in to Infinite Campus.")


def get(s, path, required=False):
    """Ask Infinite Campus for one thing. Most extras can be missing; but if a
    required one (assignments, grades) fails, stop instead of showing an empty
    page that looks like "nothing missing!"."""
    r = ask(s, "GET", f"{BASE}{path}", headers={"Accept": "application/json"})
    if r.status_code >= 400:
        if required:
            die(f"Infinite Campus answered HTTP {r.status_code} for {path.split('?')[0]}. "
                "Keeping yesterday's pages instead of showing empty ones.")
        print(f"WARN: {path} -> HTTP {r.status_code}", file=sys.stderr)
        return None
    try:
        return r.json()
    except ValueError:
        if required:
            die(f"Infinite Campus sent something that isn't data for {path.split('?')[0]} "
                "(maybe a login or maintenance page). Keeping yesterday's pages.")
        print(f"WARN: {path} did not return JSON", file=sys.stderr)
        return None


# Safety checks: stop before publishing if the data looks broken, so the pages
# never show a false "all clear". The last good pages stay up, the run shows as
# failed (GitHub emails you), and the pages say how old their data is.
def check_shape(name, assignments, grades):
    if not isinstance(assignments, list) or not isinstance(grades, list):
        die(f"{name}: assignments or grades came back in a new shape. Infinite Campus may have changed.")
    if assignments and not any(isinstance(a, dict) and a.get("assignmentName") and "dueDate" in a for a in assignments):
        die(f"{name}: assignments no longer have names or due dates. Infinite Campus may have changed its format.")


def check_not_empty(kids_raw):
    if all(not a for _, a, _, _ in kids_raw) and any(r for *_, r in kids_raw):
        die("Every kid has classes but zero assignments. That usually means Infinite Campus had a hiccup or changed. "
            "(If school started in the last few days and no teacher has posted anything yet, this is normal and fixes itself.)")


def parse_date(v):
    if not v:
        return None
    try:
        d = dt.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    # IC sends due dates in UTC; show them in the family's local time.
    return d.astimezone(TZ).replace(tzinfo=None) if d.tzinfo else d


def pct_text(pct):
    """69.6 -> "69.6%", 100.0 -> "100%". Chop, never round up: 69.96 must not
    read as 70% when the school counts it as a D."""
    tenths = math.floor(float(pct) * 10 + 1e-9) / 10
    return f"{tenths:g}%"


def pick_grade(course):
    """Return the most useful grade text from an IC course's grading tasks."""
    best = None
    for t in course.get("gradingTasks") or []:
        pct = t.get("progressPercent") or t.get("percent")
        letter = t.get("progressScore") or t.get("score")
        if pct is None and letter is None:
            continue
        text = " ".join(x for x in [str(letter) if letter else "", pct_text(pct) if pct is not None else ""] if x)
        if t.get("progressScore") or t.get("progressPercent"):
            return text  # in-progress grade is the live one
        best = best or text
    return best


BIG_ONE = 5.0  # % of a class grade that earns a "Big one" tag


def impact_map(s, pid, section_ids, today):
    """For each assignment, roughly what share of its class grade it is (0-100).

    IC weights categories (e.g. Tests 65%, Homework 20%). An assignment's share is
    its category's weight times its slice of that category's points. Only used to
    flag the "big ones"; the exact number never goes on the page."""
    out, raw = {}, {}
    for sec in sorted(x for x in section_ids if x):
        d = get(s, f"/campus/resources/portal/grades/detail/{sec}?personID={pid}") or {}
        raw[sec] = d
        terms = {t.get("termID"): t for t in d.get("terms") or []}
        details = [x for x in d.get("details") or [] if (x.get("task") or {}).get("progressPercent") is not None]
        if not details:
            continue
        def current(x):
            t = terms.get(x["task"].get("termID")) or {}
            return (t.get("startDate") or "") <= today.isoformat() <= (t.get("endDate") or "9999")
        # Current term first; older terms fill in for late work that belongs to them.
        for det in sorted(details, key=lambda x: not current(x)):
            for oid, share in shares(det).items():
                out.setdefault(oid, share)
    (RAW / f"details-{pid}.json").write_text(json.dumps(raw, indent=1))
    return out


def shares(det):
    """Share of the class grade (0-100) for each assignment in one term's grade detail."""
    pts = lambda a: float(a["totalPoints"]) * float(a.get("multiplier") or 1)
    counts = lambda a: a.get("missing") or a.get("score") not in (None, "")
    cats = []
    for c in det.get("categories") or []:
        if c.get("isExcluded") or not c.get("weight"):
            continue
        items = [a for a in c.get("assignments") or []
                 if not a.get("dropped") and not a.get("notGraded") and a.get("totalPoints")]
        cats.append((float(c["weight"]), items, sum(pts(a) for a in items if counts(a))))
    total_w = sum(w for w, _, counted in cats if counted) or 1  # IC re-scales when a category is empty
    out = {}
    for w, items, counted in cats:
        for a in items:
            base = counted if counts(a) else counted + pts(a)  # ungraded work joins the pile once scored
            if base:
                out[a.get("objectSectionID")] = round(100 * (w / total_w) * pts(a) / base, 1)
    return out


def current_grades(grades_json, today):
    out = {}
    for enrollment in grades_json or []:
        for term in enrollment.get("terms") or []:
            start, end = parse_date(term.get("startDate")), parse_date(term.get("endDate"))
            if start and end and not (start.date() <= today <= end.date()):
                continue
            for c in term.get("courses") or []:
                if c.get("dropped"):
                    continue  # class was dropped; don't show its grade
                name = c.get("courseName")
                g = pick_grade(c)
                if name and (g or name not in out):
                    out[name] = g
    return [{"course": k, "grade": v} for k, v in sorted(out.items())]


def main():
    today = dt.datetime.now(TZ).date()
    s = requests.Session()
    s.headers["User-Agent"] = "homework-board/1.0"
    login(s)
    RAW.mkdir(exist_ok=True)

    students = get(s, "/campus/api/portal/students") or []
    (RAW / "students.json").write_text(json.dumps(students, indent=1))
    if not students:
        die("Signed in, but found no students on this account.")

    # One call returns the teachers' contact info for every class on the account.
    contacts = {}
    first_pid = students[0].get("personID")
    first_roster = get(s, f"/campus/resources/portal/roster?personID={first_pid}") or []
    if first_roster:
        for c in get(s, f"/campus/resources/portal/section/contacts?sectionID={first_roster[0].get('sectionID')}") or []:
            info = c.get("contactInfo") or {}
            if info.get("email"):
                contacts[c.get("sectionID")] = info["email"]

    kids, kids_raw = [], []
    for st in students:
        pid = st.get("personID")
        name = st.get("firstName") or st.get("firstname") or str(pid)
        enr = next((e for e in st.get("enrollments") or [] if e.get("enrollmentID")), {})
        assignments = get(s, f"/campus/api/portal/assignment/listView?personID={pid}", required=True)
        grades = get(s, f"/campus/resources/portal/grades?personID={pid}", required=True)
        roster = get(s, f"/campus/resources/portal/roster?_expand=%7BsectionPlacements-%7Bterm%7D%7D&personID={pid}") or []
        attendance = get(s, f"/campus/resources/portal/attendance/{enr.get('enrollmentID')}?courseSummary=true&personID={pid}") or []
        check_shape(name, assignments, grades)
        kids_raw.append((name, assignments, grades, roster))
        for label, blob in [("assignments", assignments), ("grades", grades)]:
            (RAW / f"{label}-{pid}.json").write_text(json.dumps(blob, indent=1))

        dropped = {c.get("sectionID") for e in grades for t in e.get("terms") or []
                   for c in t.get("courses") or [] if c.get("dropped")}
        overdue, upcoming, scored = [], [], []
        soon = today + dt.timedelta(days=UPCOMING_DAYS)
        wanted = {a.get("sectionID") for a in assignments if a.get("sectionID") not in dropped
                  and (a.get("missing") or (parse_date(a.get("dueDate")) or dt.datetime.max).date() <= soon)}
        impact = impact_map(s, pid, wanted, today)
        for a in assignments:
            if a.get("dropped") or a.get("sectionID") in dropped or a.get("active") is False:
                continue
            due = parse_date(a.get("dueDate"))
            item = {"title": (a.get("assignmentName") or "").strip(), "course": a.get("courseName"),
                    "due": due.isoformat(timespec="minutes") if due else None,
                    "points": a.get("totalPoints")}
            share = impact.get(a.get("objectSectionID"))
            if share is not None and share >= BIG_ONE:
                item["big"] = True
            has_score = a.get("score") not in (None, "")
            done = a.get("turnedIn") or has_score
            if a.get("missing"):
                item["daysLate"] = (today - due.date()).days if due else None
                overdue.append(item)
            elif due and today <= due.date() <= today + dt.timedelta(days=UPCOMING_DAYS) and not done:
                upcoming.append(item)
            elif has_score and due and today - dt.timedelta(days=10) <= due.date() <= today:
                pct = a.get("scorePercentage")
                item["score"] = f"{a.get('score')}/{a['totalPoints']:g}" if a.get("totalPoints") else str(a.get("score"))
                item["pct"] = float(pct) if pct not in (None, "") else None
                scored.append(item)
        overdue.sort(key=lambda x: x["due"] or "", reverse=True)  # newest first: easiest to still fix
        upcoming.sort(key=lambda x: x["due"] or "")
        scored.sort(key=lambda x: x["due"] or "", reverse=True)

        teachers = {}
        for r in roster:
            if r.get("teacherDisplay"):
                teachers[r.get("courseName")] = {"teacher": r["teacherDisplay"], "room": r.get("roomName"),
                                                 "email": contacts.get(r.get("sectionID"))}
        gl = current_grades(grades, today)
        for g in gl:
            g.update(teachers.get(g["course"], {}))
            g["missing"] = sum(1 for o in overdue if o["course"] == g["course"])

        # Attendance: dates, classes and excused/unexcused only.
        # Reasons and office notes (often health details) stay out of the pages on purpose.
        att = {"term": None, "absentDays": 0, "absences": 0, "tardies": 0, "unexcused": 0,
               "days": [], "tardyByClass": []}
        att_root = attendance[0] if isinstance(attendance, list) and attendance else attendance
        for t in (att_root or {}).get("terms") or []:
            start, end = parse_date(t.get("startDate")), parse_date(t.get("endDate"))
            if not (start and end and start.date() <= today <= end.date()):
                continue
            att["term"] = t.get("termName")
            full = {str(x.get("date"))[:10] for x in t.get("fullAbsentDays") or []}
            att["absentDays"] = len(full)
            days, tardy_count = {}, {}
            for c in t.get("courses") or []:
                if c.get("dropped"):
                    continue
                for kind, lst in (("absent", c.get("absentList") or []), ("tardy", c.get("tardyList") or [])):
                    for x in lst:
                        date = str(x.get("date"))[:10]
                        exc = (x.get("excuse") or "").upper()
                        period = next((sp.get("periodName") for sp in x.get("sectionPlacements") or [] if sp.get("periodName")), None)
                        days.setdefault(date, []).append({"course": c.get("courseName"), "period": period,
                                                          "type": kind, "excused": exc != "U"})
                        att["absences" if kind == "absent" else "tardies"] += 1
                        att["unexcused"] += exc == "U"
                        if kind == "tardy":
                            tardy_count[c.get("courseName")] = tardy_count.get(c.get("courseName"), 0) + 1
            for date in sorted(days, reverse=True):
                cls = sorted(days[date], key=lambda y: y["period"] or "")
                att["days"].append({"date": date, "fullDay": date in full, "classes": cls})
            att["tardyByClass"] = [{"course": k2, "count": v} for k2, v in sorted(tardy_count.items(), key=lambda z: -z[1])]

        term_end = None
        for e in grades:
            for t in e.get("terms") or []:
                st_, en_ = parse_date(t.get("startDate")), parse_date(t.get("endDate"))
                if st_ and en_ and st_.date() <= today <= en_.date():
                    term_end = en_.date().isoformat()

        kids.append({"id": str(pid), "name": name, "grade": enr.get("grade"),
                     "termEnd": term_end, "overdue": overdue, "upcoming": upcoming,
                     "scored": scored, "grades": gl, "attendance": att})
        print(f"{name}: {len(overdue)} missing, {len(upcoming)} upcoming, {len(gl)} classes, {len(scored)} recent scores")

    check_not_empty(kids_raw)
    OUT.write_text(json.dumps({
        "asOf": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"),
        "source": "Infinite Campus parent portal",
        "kids": kids,
    }, indent=1))
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
