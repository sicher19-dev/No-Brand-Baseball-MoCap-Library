# No Brand Baseball — Motion Capture Library

Static web build of the No Brand MoCap assessment library (Air Force, Pro Arms, and future groups).
Live at https://sicher19-dev.github.io/No-Brand-Baseball-MoCap-Library/

- `index.html` — the app (Team -> pitcher nav, pitch video with camera angles, report card, A/B compare, notes, **+ Add report** button)
- `data.js` — baked metrics + roster (mean +/- SD per session, kinematic sequence, team averages). Generated — don't edit by hand.
- `videos/<reportId>/` — clips for the original sessions (cameras 1, 3, 6). Sessions added through the pipeline keep every angle on the repo's **Releases** page instead (`clips-<reportId>`), so the site stays under the Pages size limit.
- `pipeline/` — how a report becomes a library entry:
  - `add_report.py` — one Qualisys link in, one session out (metrics, clips to a Release, record, roster, rebuilt `data.js`)
  - `metrics.py` — the 18-metric report card + kinematic sequence computed from the report's data file (validated against the Qualisys tables)
  - `build.py` — `records/` + `roster.json` -> `data.js`
  - `records/` — one JSON per session; `roster.json` — who is in which team group
- `relay/worker.js` — the small Cloudflare Worker behind the **+ Add report** button (see `SETUP.md`)
- `.github/workflows/add-report.yml` — the build GitHub runs when a report is added; `pages.yml` republishes the site on every push

## Adding a pitcher
Use **+ Add report** on the site (needs the No Brand passcode), or GitHub -> Actions -> **Add MoCap report** -> Run workflow. Either way: paste the Qualisys link, pick the team group, done in ~5 minutes. Setup for the button is in `SETUP.md`.
