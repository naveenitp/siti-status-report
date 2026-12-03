# Siti Cable daily status report

Reads your Google Sheet every morning and produces:

| Output | What it is |
|---|---|
| `out/summary.png` | Status x Issue/Request table image (same as your daily WhatsApp post) |
| `out/summary.txt` | Short WhatsApp text: totals, done %, pending counts, closed/new/reopened since yesterday |
| `docs/index.html` | Live dashboard with charts and trend (GitHub Pages) |
| `data/history.csv` | Daily counts, drives the trend chart |

## 1. Get the sheet as CSV

Pick one:

- **Simple:** in Google Sheets, File > Share > Publish to web > choose the tab > **CSV** > Publish. Copy the link.
- **Or:** Share > "Anyone with the link can view", then use
  `https://docs.google.com/spreadsheets/d/<SHEET_ID>/export?format=csv&gid=<GID>`
  (your gid is the number after `gid=` in the sheet URL).

Anyone with this link can read the sheet. Treat it like a password.

## 2. Run it on your machine

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

export SHEET_CSV_URL="<your csv link>"     # Windows PowerShell: $env:SHEET_CSV_URL="<link>"
python report.py
```

Open `out/summary.png` and `out/summary.txt`, then post them in WhatsApp.
To test with a downloaded file instead: `SHEET_CSV_PATH=sheet.csv python report.py`.

To schedule it locally, use Task Scheduler (Windows) or cron (`30 9 * * 1-6 cd /path/to/repo && .venv/bin/python report.py`).

## 3. Run it on GitHub (no machine needed)

1. Create a repo and push these files.
2. Repo > Settings > Secrets and variables > Actions > **New repository secret**:
   name `SHEET_CSV_URL`, value = your CSV link.
3. Settings > Pages > Source: **Deploy from a branch**, branch `main`, folder `/docs`.
4. Actions tab > "Daily status report" > **Run workflow** once to test.

Every day at 9:30 AM IST (Mon to Sat) it updates the dashboard and saves the image and text.
Download them from the run's **Artifacts** section (`whatsapp-post`), or copy `summary.png` from the `docs/` folder.
Change the time in `.github/workflows/daily.yml` (cron uses UTC; IST = UTC + 5:30).

Dashboard link: `https://<your-username>.github.io/<repo-name>/`
Pin it in the WhatsApp group description.

## Privacy

GitHub Pages sites are public on free plans, and a public repo exposes its files.
This project only publishes **counts, Sno numbers and statuses**. It never reads or publishes
descriptions, remarks, developer names or hours. Keep the repo private if you can
(Pages from a private repo needs a paid GitHub plan), and do not add sensitive columns to the report.

## Customising

Edit the settings block at the top of `report.py`:
`DONE_STATUSES` (add "Moved to Live" if you count it as done), the column names, the title and time zone.
