"""Build the demo pages (made-up kids Sam and Ben) into demo/site/.

No school login needed. The dates in demo/sample-data.json are moved forward
in the browser so the demo always looks like "today".
Run:  python scripts/build_demo.py
"""
import json
import shutil
from pathlib import Path

REPO = "https://github.com/ncurls42/homework-public"
data = json.loads(Path("demo/sample-data.json").read_text())
base = data.pop("baseDate")
out = Path("demo/site")
out.mkdir(parents=True, exist_ok=True)

# Moves every date string by (today - baseDate) days when the page opens.
SHIFT = """(function (d, base) {
  const day = 864e5, now = new Date();
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  const [y, m, dd] = base.split("-").map(Number), delta = Math.round((today - Date.UTC(y, m - 1, dd)) / day);
  const move = s => s.replace(/^(\\d{4})-(\\d{2})-(\\d{2})/, (_, a, b, c) =>
    new Date(Date.UTC(+a, b - 1, +c) + delta * day).toISOString().slice(0, 10));
  const walk = v => Array.isArray(v) ? v.map(walk) : v && typeof v === "object"
    ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, walk(x)]))
    : typeof v === "string" && /^\\d{4}-\\d{2}-\\d{2}/.test(v) ? move(v) : v;
  return walk(d);
})(%s, %s)"""

BANNER = f"""<div style="background:#ffe14d;color:#0d1b2e;font:600 15px/1.4 Inter,system-ui,sans-serif;padding:10px 16px;text-align:center">
Demo with made-up kids &middot; <a href="index.html" style="color:inherit">Parent page</a> &middot;
<a href="sam.html" style="color:inherit">Sam's phone</a> &middot; <a href="ben.html" style="color:inherit">Ben's phone</a> &middot;
<a href="{REPO}" style="color:inherit"><b>Get your own &rarr;</b></a></div>"""


def page(payload):
    html = Path("board/kid.html").read_text()
    blob = SHIFT % (json.dumps(payload, ensure_ascii=False).replace("</", "<\\/"), json.dumps(base))
    html = html.replace("/*DATA*/null/*END*/", blob).replace("<!--APP-->", "")
    return html.replace("<body>", "<body>\n" + BANNER, 1)


(out / "index.html").write_text(page(data))
for kid in data["kids"]:
    kid = dict(kid, asOf=data["asOf"], id=kid["name"].lower())
    (out / f"{kid['id']}.html").write_text(page(kid))
for icon in Path("board/icons").glob("*.png"):
    shutil.copy(icon, out / icon.name)
print("Wrote demo pages to", out)
