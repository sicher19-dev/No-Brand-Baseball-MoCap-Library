#!/usr/bin/env python3
"""No Brand MoCap Library — add one Qualisys session to the library.

    python3 pipeline/add_report.py <qualisys link or report id> --team "Pro Arms" \
        [--name "Player Name"] [--label "In-season · PNC Park"] [--force] [--no-upload]

What it does (the same steps the library has always been built with):
  1. reads the report's public API (subject, handedness, pitch list, clip list)
  2. downloads the report's raw data file and computes the 18 headline metrics +
     kinematic sequence as the all-pitch mean ± SD (validated metric-for-metric
     against the Qualisys report tables with every pitch switched on)
  3. downloads every clip (all camera angles) while the time-limited signed URLs
     are still valid
  4. uploads them to a GitHub Release tagged clips-<reportId> (no site-size cap)
  5. writes pipeline/records/<reportId>.json, updates pipeline/roster.json, rebuilds data.js

Needs: requests and the `gh` CLI with a token in GH_TOKEN / GITHUB_TOKEN for the
release upload (skip with --no-upload for a local dry run).
"""
import argparse, json, os, re, subprocess, sys, tempfile, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from urllib.parse import quote
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
REC_DIR = os.path.join(HERE, "records")
ROSTER_FILE = os.path.join(HERE, "roster.json")
API = "https://report.qualisys.com/api/v2/report/"
REPO = os.environ.get("GITHUB_REPOSITORY", "sicher19-dev/No-Brand-Baseball-MoCap-Library")

HKEYS = ["stride_pct_bh","stride_abs_in","lead_knee_fs","lead_knee_rel","hss_fs","hss_maxer",
         "max_er","sh_horiz_abd_fs","sh_abd_rel","max_ir_vel","elbow_fs","elbow_maxer","elbow_rel",
         "elbow_varus_nm","trunk_fwd_rel","trunk_lat_rel","trunk_rot_fs","pelvis_rot_fs"]

def log(*a):
    print(*a, flush=True)


def parse_rid(s):
    s = s.strip()
    m = re.search(r"/r/([A-Za-z0-9_-]+)", s)
    return m.group(1) if m else s


def fetch_report(rid):
    r = requests.get(API + rid + "?populate=reportDefinition", timeout=60)
    if r.status_code != 200:
        sys.exit(f"Qualisys API returned {r.status_code} for report {rid} — is the link right / is the report public?")
    sig = requests.get(API + rid + "/resource/signature", timeout=60).json()
    p = sig["params"]
    q = "Policy=" + quote(p["Policy"], safe="") + "&Key-Pair-Id=" + quote(p["Key-Pair-Id"], safe="") + "&Signature=" + quote(p["Signature"], safe="")
    return r.json(), q


def subject_info(rep):
    f0 = {f["id"]: f["value"] for f in rep["measurements"][0]["fields"]}
    hand = "L" if "Left" in (rep["project"].get("subtype") or "") else "R"
    vp = [m for m in rep["measurements"] if any(x["type"] == "video" for x in m["resources"])]
    pitches, files, pitch_ids = [], [], set()
    for m in vp:
        pitch_ids.add(m["id"])
        c = next((f["value"] for f in m["fields"] if f["id"] == "Comments"), "")
        num = int((re.search(r"(\d+)\s*$", m["id"]) or [0, 0])[1] or 0)
        vids = [x["src"] for x in m["resources"] if x["type"] == "video"]
        pitches.append({"num": num, "type": (c or "").strip(), "angles": len(vids)})
        files += vids
    prefix = re.sub(r"-\d+-\d+\.mp4$", "", files[0]) if files else ""
    wt = f0.get("Weight")
    return {
        "player": rep["subject"]["displayName"],
        "hand": hand,
        "date": f0.get("Creation date") or (rep.get("createdAt") or "")[:10],
        "jersey": f0.get("ID"),
        "weightKg": round(float(wt), 1) if wt else None,
        "videoPrefix": prefix,
        "pitches": pitches,
        "files": files,
        "pitchIds": pitch_ids,
        "dataPath": rep["dataPath"],
        "dataFilename": rep.get("dataFilename", "data.gz.json"),
    }


def compute_metrics(info, q, pitch_ids):
    import metrics as M
    log(f"[2/5] downloading {info['dataFilename']} and computing the report card …")
    data = requests.get(info["dataPath"] + info["dataFilename"] + "?" + q, timeout=180).json()
    H, P, T, partial = M.compute(data, pitch_ids)
    if all(v is None for v in H.values()):
        sys.exit("The report's data file has none of the report-card metrics — was the session processed?")
    ir = H["max_ir_vel"]["v"] if H.get("max_ir_vel") else "—"; er = H["max_er"]["v"] if H.get("max_er") else "—"
    log(f"      {len(pitch_ids)} pitches · peak IR vel {ir} °/s · max ER {er}°")
    if partial:
        log("      NOTE — Qualisys detected the needed event on only some pitches for: " + ", ".join(partial))
    return H, P, T, data, partial


def download_all(info, q, workdir, data):
    """Download every clip. A clip that Qualisys serves empty/broken (it happens — one dead
    camera angle) is skipped and reported, not fatal; only a session with no good clips aborts."""
    log(f"[3/5] downloading {len(info['files'])} clips …")
    got, skipped = [], []
    dpath = os.path.join(workdir, info["dataFilename"])
    with open(dpath, "w", encoding="utf-8") as f:
        json.dump(data, f)
    got.append(dpath)
    for name in info["files"]:
        dst = os.path.join(workdir, name)
        try:
            with requests.get(info["dataPath"] + name + "?" + q, stream=True, timeout=120) as r:
                if r.status_code != 200:
                    skipped.append(f"{name} (HTTP {r.status_code})"); continue
                with open(dst, "wb") as f:
                    shutil.copyfileobj(r.raw, f)
        except Exception as e:
            skipped.append(f"{name} ({type(e).__name__})"); continue
        if os.path.getsize(dst) < 1000:
            skipped.append(f"{name} (empty file on Qualisys, {os.path.getsize(dst)} bytes)")
            os.remove(dst)
        else:
            got.append(dst)
    if len(got) <= 1:
        sys.exit("No usable clips could be downloaded: " + ", ".join(skipped[:5]))
    mb = sum(os.path.getsize(x) for x in got) / 1e6
    log(f"      {len(got) - 1} clips, {mb:.0f} MB" + (f" — skipped {len(skipped)}: " + ", ".join(skipped) if skipped else ""))
    return got, skipped


def upload_release(rid, info, files):
    tag = f"clips-{rid}"
    title = f"{info['player']} · {info['date']} · MoCap clips"
    log(f"[4/5] uploading to GitHub Release {tag} …")
    env = dict(os.environ)
    if "GH_TOKEN" not in env and "GITHUB_TOKEN" in env:
        env["GH_TOKEN"] = env["GITHUB_TOKEN"]
    exists = subprocess.run(["gh", "release", "view", tag, "-R", REPO], capture_output=True, env=env).returncode == 0
    if not exists:
        notes = f"All camera angles for Qualisys report {rid} ({len(info['pitches'])} pitches) plus the raw data file. Served to the No Brand MoCap Library."
        subprocess.run(["gh", "release", "create", tag, "-R", REPO, "--title", title, "--notes", notes, "--latest=false"], check=True, env=env)
    for i in range(0, len(files), 30):
        subprocess.run(["gh", "release", "upload", tag, *files[i:i+30], "-R", REPO, "--clobber"], check=True, env=env)
    base = f"https://github.com/{REPO}/releases/download/{tag}/"
    # confirm one asset is reachable
    probe = requests.head(base + os.path.basename(files[0]), allow_redirects=True, timeout=60)
    log(f"      release ready — probe {probe.status_code}, {len(files)} assets")
    return base


def nice_name(n):
    """Qualisys often stores names in ALL CAPS; show them as written names."""
    n = re.sub(r"\s+", " ", n or "").strip()
    if not n.isupper():
        return n
    return " ".join(w if len(w) <= 2 else w[0] + w[1:].lower() for w in n.split(" "))


def update_roster(team, name, rid, label):
    with open(ROSTER_FILE, encoding="utf-8") as f:
        d = json.load(f)
    key = re.sub(r"\s+", " ", name).strip().lower()
    same = [e for e in d["roster"] if e["name"].strip().lower() == key]
    hit = next((e for e in same if e["team"] == team), None) or (same[0] if same else None)
    if hit:
        if rid not in hit["rids"]:
            hit["rids"].append(rid)
        action = f"added session to existing player {hit['name']} ({hit['team']})"
        if hit["team"] != team:
            action += f" — kept him in {hit['team']} rather than creating a second entry under {team}"
    else:
        d["roster"].append({"team": team, "name": name.strip(), "rids": [rid]})
        action = f"new player {name.strip()} in {team}"
    if label:
        d.setdefault("labels", {})[rid] = label
    with open(ROSTER_FILE, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)
    return action


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("report", help="Qualisys report link or id")
    ap.add_argument("--team", required=True)
    ap.add_argument("--name", default="", help="player name override (defaults to the report's subject name)")
    ap.add_argument("--label", default="", help="optional session tag shown on the session tab")
    ap.add_argument("--force", action="store_true", help="re-extract even if a record exists")
    ap.add_argument("--no-upload", action="store_true", help="skip clip download/upload (local dry run)")
    a = ap.parse_args()

    rid = parse_rid(a.report)
    rec_path = os.path.join(REC_DIR, rid + ".json")
    if os.path.exists(rec_path) and not a.force:
        with open(rec_path, encoding="utf-8") as f:
            rec = json.load(f)
        log(f"record for {rid} already exists ({rec.get('player')}) — reusing it; pass --force to re-extract")
    else:
        log(f"[1/5] reading report {rid} from the Qualisys API …")
        rep, q = fetch_report(rid)
        info = subject_info(rep)
        log(f"      {info['player']} · {info['hand']}HP · {info['date']} · {len(info['pitches'])} pitches · {len(info['files'])} clips")
        H, P, T, data, partial = compute_metrics(info, q, info["pitchIds"])
        rec = {
            "reportId": rid, "player": info["player"], "hand": info["hand"], "date": info["date"],
            "jersey": info["jersey"], "weightKg": info["weightKg"], "team": a.team,
            "videoPrefix": info["videoPrefix"], "pitches": info["pitches"],
            "headline": H, "seqPeak": P, "seqTime": T,
            "note": f"all {len(info['pitchIds'])} pitches included (computed from the report data file)",
            "partial": partial,
            "addedBy": "add_report pipeline",
        }
        if not a.no_upload:
            work = tempfile.mkdtemp(prefix="nbclips_")
            files, skipped = download_all(info, q, work, data)
            rec["videoBase"] = upload_release(rid, info, files)
            # drop dead angles from the pitch list so the page never offers a clip that isn't there
            for sk in skipped:
                m = re.search(r"-(\d+)-(\d+)\.mp4", sk)
                if m:
                    for pit in rec["pitches"]:
                        if pit["num"] == int(m.group(1)):
                            pit.setdefault("missing", []).append(int(m.group(2)))
            if skipped:
                rec["skippedClips"] = skipped
            shutil.rmtree(work, ignore_errors=True)
        else:
            log("[3/5] [4/5] skipped (--no-upload)")
        os.makedirs(REC_DIR, exist_ok=True)
        with open(rec_path, "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False)

    name = nice_name(a.name) or nice_name(rec["player"])
    action = update_roster(a.team, name, rid, a.label.strip())
    log(f"[5/5] roster: {action}; rebuilding data.js …")
    subprocess.run([sys.executable, os.path.join(HERE, "build.py")], check=True)

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        h = rec["headline"]
        with open(summary, "a", encoding="utf-8") as f:
            f.write(f"## Added {name} ({a.team}) — report `{rid}`\n\n")
            f.write(f"- {rec['hand']}HP · {rec['date']} · {len(rec['pitches'])} pitches · {action}\n")
            g = lambda k, u: (str(h[k]['v']) + u) if h.get(k) else "—"
            f.write(f"- Peak shoulder IR velocity {g('max_ir_vel',' °/s')} · Max ER {g('max_er','°')} · Elbow varus {g('elbow_varus_nm',' Nm')}\n")
            if rec.get("skippedClips"):
                f.write(f"- ⚠️ {len(rec['skippedClips'])} clip(s) were empty on Qualisys and were skipped: {', '.join(rec['skippedClips'])}\n")
            if rec.get("partial"):
                f.write(f"- ⚠️ Qualisys detected the needed event on only some pitches for: {', '.join(rec['partial'])} — those values rest on fewer pitches (shown with a pitch count on the card)\n")
            if rec.get("videoBase"):
                f.write(f"- Clips: {rec['videoBase']}\n")
    log("done.")


if __name__ == "__main__":
    main()
