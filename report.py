"""Daily status report generator.

Reads the Google Sheet (CSV export), then produces:
  out/summary.png   - status x Issue/Request table image (same layout as your WhatsApp post)
  out/summary.txt   - short WhatsApp-ready text message with today's changes
  docs/index.html   - live dashboard (published with GitHub Pages)
  data/history.csv  - daily counts, used for trend charts
  data/snapshot.csv - yesterday's Sno + Status, used for "changed today"
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib
import pandas as pd
import requests

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

# ---------- settings (edit if your sheet changes) ----------
TITLE = "Siti Cable"
TZ = ZoneInfo("Asia/Kolkata")
ID_COL = "Sno"
STATUS_COL = "Status"
TYPE_COL = "Issue or Request"
DONE_STATUSES = {"Done"}            # add "Moved to Live" here if you count it as done
SHEET_URL = os.environ.get("SHEET_CSV_URL")   # GitHub secret / env var
SHEET_PATH = os.environ.get("SHEET_CSV_PATH")  # optional: local CSV file for testing
# -----------------------------------------------------------

ROOT = Path(__file__).parent
OUT, DOCS, DATA = ROOT / "out", ROOT / "docs", ROOT / "data"
for d in (OUT, DOCS, DATA):
    d.mkdir(exist_ok=True)

now = datetime.now(TZ)
today = now.strftime("%Y-%m-%d")
today_label = now.strftime("%d-%m-%Y")


def load() -> pd.DataFrame:
    if SHEET_PATH:
        df = pd.read_csv(SHEET_PATH, dtype=str)
    elif SHEET_URL:
        r = requests.get(SHEET_URL, timeout=60)
        r.raise_for_status()
        df = pd.read_csv(pd.io.common.StringIO(r.content.decode("utf-8")), dtype=str)
    else:
        sys.exit("Set SHEET_CSV_URL (or SHEET_CSV_PATH for a local file).")
    df.columns = [c.strip() for c in df.columns]
    for c in (ID_COL, STATUS_COL, TYPE_COL):
        if c not in df.columns:
            sys.exit(f"Column '{c}' not found. Columns are: {list(df.columns)}")
    df = df[[ID_COL, STATUS_COL, TYPE_COL]].copy()
    df[STATUS_COL] = df[STATUS_COL].fillna("").str.strip()
    df[TYPE_COL] = df[TYPE_COL].fillna("").str.strip().str.title()
    df[ID_COL] = df[ID_COL].fillna("").str.strip()
    df = df[(df[STATUS_COL] != "") & (df[TYPE_COL].isin(["Issue", "Request"]))]
    return df.reset_index(drop=True)


def summarise(df: pd.DataFrame) -> pd.DataFrame:
    t = pd.crosstab(df[STATUS_COL], df[TYPE_COL])
    for c in ("Issue", "Request"):
        if c not in t.columns:
            t[c] = 0
    t = t[["Issue", "Request"]].sort_index(key=lambda s: s.str.lower())
    t["Total"] = t.sum(axis=1)
    return t


def changes(df: pd.DataFrame) -> dict:
    snap = DATA / "snapshot.csv"
    res = {"first_run": True, "new": [], "closed": [], "reopened": []}
    if snap.exists():
        prev = pd.read_csv(snap, dtype=str).fillna("")
        m = df.merge(prev[[ID_COL, STATUS_COL]], on=ID_COL, how="outer",
                     suffixes=("", "_prev"), indicator=True)
        both = m[m["_merge"] == "both"]
        res = {
            "first_run": False,
            "new": m[m["_merge"] == "left_only"][ID_COL].tolist(),
            "closed": both[both[STATUS_COL].isin(DONE_STATUSES)
                           & ~both[STATUS_COL + "_prev"].isin(DONE_STATUSES)][ID_COL].tolist(),
            "reopened": both[(both[STATUS_COL] == "Reopened")
                             & (both[STATUS_COL + "_prev"] != "Reopened")][ID_COL].tolist(),
        }
    df[[ID_COL, STATUS_COL, TYPE_COL]].to_csv(snap, index=False)
    return res


def update_history(t: pd.DataFrame) -> pd.DataFrame:
    path = DATA / "history.csv"
    rows = [{"date": today, "status": s, "issue": int(r.Issue), "request": int(r.Request)}
            for s, r in t.iterrows()]
    new = pd.DataFrame(rows)
    if path.exists():
        old = pd.read_csv(path)
        old = old[old["date"] != today]
        new = pd.concat([old, new], ignore_index=True)
    new.to_csv(path, index=False)
    return new


def trend(hist: pd.DataFrame) -> list:
    out = []
    for d, g in hist.groupby("date"):
        total = int(g["issue"].sum() + g["request"].sum())
        done = g[g["status"].isin(DONE_STATUSES)]
        done_n = int(done["issue"].sum() + done["request"].sum())
        out.append({"date": d, "total": total, "done": done_n, "open": total - done_n})
    return sorted(out, key=lambda x: x["date"])[-60:]


def make_image(t: pd.DataFrame, path: Path):
    issue_total, req_total = int(t["Issue"].sum()), int(t["Request"].sum())
    grand = issue_total + req_total
    rows = [[s, int(r.Issue), int(r.Request)] for s, r in t.iterrows()]
    rows.append(["Total", issue_total, req_total])
    rows.append(["Grand Total", "", grand])
    n = len(rows)
    fig, ax = plt.subplots(figsize=(6.4, 0.36 * (n + 2)), dpi=200)
    ax.axis("off")
    ax.set_title(f"{TITLE} Consolidated Status Report \u2013 Issues vs Requests as of {today_label}",
                 fontsize=9, fontweight="bold", color="white",
                 bbox=dict(facecolor="#1f5fbf", edgecolor="none", pad=6), loc="center")
    tbl = ax.table(cellText=rows, colLabels=["Status", "Issue", "Request"],
                   cellLoc="center", loc="center", colWidths=[0.44, 0.28, 0.28])
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(9)
    tbl.scale(1, 1.5)
    for (r, c), cell in tbl.get_celld().items():
        cell.set_edgecolor("#222")
        if r == 0:
            cell.set_facecolor("#5b8def"); cell.set_text_props(weight="bold")
        elif r >= n - 1:
            cell.set_facecolor("#1f5fbf"); cell.set_text_props(color="white", weight="bold")
        elif r % 2 == 0:
            cell.set_facecolor("#f3f6fc")
    # Grand Total row: one merged, centred cell across the Issue + Request columns
    fig.canvas.draw()
    a, b = tbl[n, 1], tbl[n, 2]
    a.get_text().set_text("")
    b.get_text().set_text("")
    x0, y0 = a.get_x(), a.get_y()
    w, h = a.get_width() + b.get_width(), a.get_height()
    ax.add_patch(Rectangle((x0, y0), w, h, transform=ax.transAxes, facecolor="#1f5fbf",
                           edgecolor="#222", linewidth=1, zorder=10))
    ax.text(x0 + w / 2, y0 + h / 2, str(grand), transform=ax.transAxes, ha="center",
            va="center", fontsize=9, fontweight="bold", color="white", zorder=11)
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def make_text(t: pd.DataFrame, ch: dict) -> str:
    grand = int(t["Total"].sum())
    issues, reqs = int(t["Issue"].sum()), int(t["Request"].sum())
    done = int(t.loc[t.index.isin(DONE_STATUSES), "Total"].sum())
    pct = round(100 * done / grand) if grand else 0
    g = lambda s: int(t.loc[s, "Total"]) if s in t.index else 0
    lines = [
        f"\U0001F4CA *{TITLE} Status \u2013 {today_label}*",
        f"Total: {grand} ({issues} Issues | {reqs} Requests)",
        f"\u2705 Done: {done} ({pct}%)",
        f"\U0001F527 Dev Pending: {g('Dev Pending')}",
        f"\u23F3 Client Pending: {g('Client Pending')} | CC Pending: {g('CC Pending')}",
        f"\U0001F9EA QA/UAT: {g('QA Pending') + g('Moved to QA') + g('Moved to UAT') + g('QA Done')}",
        f"\U0001F4AC Need discussion: {g('Need discussion')}",
        f"\U0001F501 Reopened: {g('Reopened')}",
    ]
    if not ch["first_run"]:
        lines += ["", "*Since yesterday*",
                  f"Closed: {len(ch['closed'])} | New: {len(ch['new'])} | Reopened: {len(ch['reopened'])}"]
        if ch["new"]:
            lines.append("New: " + ", ".join(ch["new"][:15]))
        if ch["reopened"]:
            lines.append("Reopened: " + ", ".join(ch["reopened"][:15]))
    page = os.environ.get("DASHBOARD_URL", "")
    lines += ["", f"Dashboard: {page}" if page else "Dashboard: <add your GitHub Pages link>"]
    return "\n".join(lines)


def make_dashboard(t, ch, hist_trend, path: Path):
    grand = int(t["Total"].sum())
    done = int(t.loc[t.index.isin(DONE_STATUSES), "Total"].sum())
    payload = {
        "title": TITLE, "date": today_label, "updated": now.strftime("%d-%m-%Y %H:%M IST"),
        "total": grand, "done": done, "open": grand - done,
        "issues": int(t["Issue"].sum()), "requests": int(t["Request"].sum()),
        "statuses": t.index.tolist(),
        "issue": t["Issue"].astype(int).tolist(), "request": t["Request"].astype(int).tolist(),
        "trend": hist_trend, "changes": ch,
    }
    html = TEMPLATE.replace("/*DATA*/", json.dumps(payload))
    path.write_text(html, encoding="utf-8")


TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Status dashboard</title>
<style>
:root{--bg:#f5f7fa;--card:#fff;--ink:#16202e;--mute:#5d6b7e;--line:#dde3ec;--blue:#1f5fbf;--green:#1e8e5a;--amber:#c77d0a;--red:#c0392b}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#10151c;--card:#181f29;--ink:#e8edf4;--mute:#97a4b5;--line:#2a3441;--blue:#6ea0f5;--green:#4cc38a;--amber:#e3a93c;--red:#ee7b6e}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1000px;margin:0 auto;padding:20px 16px 40px}
h1{font-size:1.3rem;margin:0}
.sub{color:var(--mute);margin:2px 0 18px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-bottom:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px}
.kpi b{display:block;font-size:1.8rem;line-height:1.1}
.kpi span{color:var(--mute);font-size:.85rem}
h2{font-size:1rem;margin:0 0 10px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-bottom:14px}
@media(max-width:760px){.grid{grid-template-columns:1fr}}
canvas{max-width:100%}
table{width:100%;border-collapse:collapse;font-size:.92rem}
th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:right}
th:first-child,td:first-child{text-align:left}
tfoot td{font-weight:700;border-bottom:0}
.chg p{margin:4px 0}.chg .mute{color:var(--mute)}
.wrap{overflow-x:auto}
</style></head><body><main>
<h1 id="t"></h1><p class="sub" id="s"></p>
<div class="kpis" id="k"></div>
<div class="grid">
  <div class="card"><h2>Items by status</h2><canvas id="c1" height="260"></canvas></div>
  <div class="card"><h2>Open vs done over time</h2><canvas id="c2" height="260"></canvas></div>
</div>
<div class="grid">
  <div class="card wrap"><h2 id="tt"></h2><table id="tb"></table></div>
  <div class="card chg" id="ch"></div>
</div>
</main>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<script>
const D=/*DATA*/;
const $=id=>document.getElementById(id);
$("t").textContent=D.title+" status dashboard";
$("tt").textContent=D.title+" Consolidated Status Report \u2013 Issues vs Requests as of "+D.date;
$("s").textContent="Data as of "+D.date+" (updated "+D.updated+")";
const pct=D.total?Math.round(100*D.done/D.total):0;
$("k").innerHTML=[["Total",D.total],["Done",D.done+" ("+pct+"%)"],["Open",D.open],["Issues",D.issues],["Requests",D.requests]]
 .map(([a,b])=>`<div class="card kpi"><b>${b}</b><span>${a}</span></div>`).join("");
$("tb").innerHTML="<thead><tr><th>Status</th><th>Issue</th><th>Request</th><th>Total</th></tr></thead><tbody>"+
 D.statuses.map((s,i)=>`<tr><td>${s}</td><td>${D.issue[i]}</td><td>${D.request[i]}</td><td>${D.issue[i]+D.request[i]}</td></tr>`).join("")+
 `</tbody><tfoot><tr><td>Total</td><td>${D.issues}</td><td>${D.requests}</td><td>${D.total}</td></tr></tfoot>`;
const c=D.changes, list=a=>a.length?a.join(", "):"none";
$("ch").innerHTML="<h2>Since yesterday</h2>"+(c.first_run?'<p class="mute">First run, changes will show from tomorrow.</p>':
 `<p><b>Closed (${c.closed.length}):</b> ${list(c.closed)}</p><p><b>New (${c.new.length}):</b> ${list(c.new)}</p><p><b>Reopened (${c.reopened.length}):</b> ${list(c.reopened)}</p>`);
const css=getComputedStyle(document.documentElement);
const col=n=>css.getPropertyValue(n).trim(), ink=col("--ink"), line=col("--line");
Chart.defaults.color=ink;Chart.defaults.borderColor=line;
new Chart($("c1"),{type:"bar",data:{labels:D.statuses,datasets:[
 {label:"Issue",data:D.issue,backgroundColor:col("--blue")},{label:"Request",data:D.request,backgroundColor:col("--amber")}]},
 options:{indexAxis:"y",scales:{x:{stacked:true},y:{stacked:true}},plugins:{legend:{position:"bottom"}}}});
new Chart($("c2"),{type:"line",data:{labels:D.trend.map(x=>x.date),datasets:[
 {label:"Done",data:D.trend.map(x=>x.done),borderColor:col("--green"),tension:.2},
 {label:"Open",data:D.trend.map(x=>x.open),borderColor:col("--red"),tension:.2}]},
 options:{plugins:{legend:{position:"bottom"}}}});
</script></body></html>
"""


def main():
    df = load()
    t = summarise(df)
    ch = changes(df)
    hist = update_history(t)
    make_image(t, OUT / "summary.png")
    (OUT / "summary.txt").write_text(make_text(t, ch), encoding="utf-8")
    make_dashboard(t, ch, trend(hist), DOCS / "index.html")
    (DOCS / "summary.png").write_bytes((OUT / "summary.png").read_bytes())
    print((OUT / "summary.txt").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
