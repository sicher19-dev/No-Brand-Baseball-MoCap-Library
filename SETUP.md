# No Brand MoCap Library — "Add report" button: one-time setup

The **+ Add report** button on the library lets a coach paste a Qualisys report link
and have the player appear in the library a few minutes later, clips and report card
included. Three pieces make that work:

| Piece | Where | What it does |
|---|---|---|
| `.github/workflows/add-report.yml` + `pipeline/` | this repo | The build: reads the report, computes the report card, archives every clip to a GitHub Release, rebuilds `data.js`, republishes the site. |
| `relay/worker.js` | a free Cloudflare Worker | The doorman: checks the passcode and asks GitHub to run the build. Holds the GitHub token so the website never does. |
| `RELAY_URL` in `index.html` | this repo | Tells the button where the relay is. |

Everything in the repo is already in place. The relay is the one thing that has to be set up by hand, because it needs a GitHub token and only the repo owner should create that. Allow about ten minutes.

---

## 1. Create the GitHub token (2 min)

1. GitHub → your profile photo (top right) → **Settings** → **Developer settings** → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**.
2. Fill in:
   - **Token name:** `mocap-relay`
   - **Expiration:** 1 year (put a reminder in your calendar — the button stops working when it expires; renewing is steps 1 and 3 again)
   - **Repository access:** *Only select repositories* → `No-Brand-Baseball-MoCap-Library`
   - **Permissions → Repository permissions → Contents:** *Read and write* (Metadata gets set to read automatically)
3. **Generate token.** Copy it somewhere safe for the next few minutes — GitHub shows it once.

## 2. Create the relay (5 min)

1. Sign in (or sign up, free) at **dash.cloudflare.com**.
2. **Workers & Pages** → **Create** → **Create Worker** → name it `nobrand-mocap-relay` → **Deploy** (the placeholder is fine for now).
3. **Edit code** → select everything in the editor, delete it, and paste the full contents of `relay/worker.js` from this repo → **Deploy**.
4. Back on the worker's page → **Settings** → **Variables and Secrets** → **Add** each of these four (type *Secret* for the first two, *Text* is fine for the others):

   | Name | Value |
   |---|---|
   | `PASSCODE` | the passcode coaches will type — pick something you'd be happy to text Derek |
   | `GITHUB_TOKEN` | the token from step 1 |
   | `GITHUB_REPO` | `sicher19-dev/No-Brand-Baseball-MoCap-Library` |
   | `ALLOWED_ORIGIN` | `https://sicher19-dev.github.io` |

   Click **Deploy** after adding them.
5. Copy the worker's URL from the top of its page. It looks like
   `https://nobrand-mocap-relay.<your-subdomain>.workers.dev`

## 3. Point the button at the relay (1 min)

In `index.html`, find this line near the bottom:

```js
const RELAY_URL = "";
```

and put the worker URL between the quotes:

```js
const RELAY_URL = "https://nobrand-mocap-relay.<your-subdomain>.workers.dev";
```

Commit and push. Done — the button is live.

---

## Using it

- Click **+ Add report**, paste the Qualisys share link, pick the team group (or type a new one), optionally a player-name override (useful when Qualisys shows an abbreviated name like "Paul S.") and a session tag, enter the passcode, **Add to library**.
- A card in the bottom-right tracks progress and turns green when the player is live — usually 4–6 minutes. The **progress** link opens the build log on GitHub.
- Every pitch on the report is included. The report card is the all-pitch mean ± SD, the same numbers the Qualisys tables show with every pitch switched on.
- Every camera angle is kept. Clips are stored on the repo's **Releases** page (one release per report, tagged `clips-<reportId>`, plus the raw `data.gz.json`), so the site itself stays under GitHub Pages' size limit no matter how many arms get added.
- Adding a second session for a player who already exists: just use the same name (spelling doesn't need to match case) and it lands as a new session tab.

## Running a build by hand (no passcode needed, GitHub login instead)

GitHub → **Actions** → **Add MoCap report** → **Run workflow** → paste the link, set the team → **Run workflow**. Same pipeline, same result.

## If something goes wrong

- *"Wrong passcode"* — it's the `PASSCODE` secret on the worker.
- *"GitHub refused the request (401)"* — the token expired or was revoked. Make a new one (step 1) and update the `GITHUB_TOKEN` secret (step 2.4).
- *"Qualisys returned 404/403"* — the link is wrong, or the report isn't shared. Open it in a private browser window: if you can't see it there, neither can the pipeline.
- A red run on the Actions page: open it — the log says which step failed. Re-running from the Actions page is safe; the pipeline skips a report it already has.
- To re-pull a report (say Qualisys re-processed it), delete `pipeline/records/<reportId>.json` and run the workflow again.
