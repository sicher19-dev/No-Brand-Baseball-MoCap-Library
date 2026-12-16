#!/usr/bin/env python3
"""No Brand MoCap Library — data builder.

Reads pipeline/roster.json + pipeline/records/*.json (one per Qualisys session)
and writes data.js at the repo root, which index.html loads.

Run from anywhere:  python3 pipeline/build.py
"""
import json, os, glob, statistics, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REC = os.path.join(HERE, "records")
ROSTER_FILE = os.path.join(HERE, "roster.json")
OUT = os.path.join(ROOT, "data.js")

# Camera angles shown for sessions whose clips live in the repo's videos/ folder
# (the original 3-camera web trim). Sessions hosted on GitHub Releases carry all angles.
REPO_ANGLES = [1, 3, 6]

HKEYS = ["stride_pct_bh","stride_abs_in","lead_knee_fs","lead_knee_rel","hss_fs","hss_maxer",
         "max_er","sh_horiz_abd_fs","sh_abd_rel","max_ir_vel","elbow_fs","elbow_maxer","elbow_rel",
         "elbow_varus_nm","trunk_fwd_rel","trunk_lat_rel","trunk_rot_fs","pelvis_rot_fs"]
SEQ = ["Pelvis","Trunk","Shoulder","Arm","Elbow","Hand"]


def load_records():
    recs = {}
    dump = os.path.join(REC, "dump.json")
    if os.path.exists(dump):
        with open(dump, encoding="utf-8") as f:
            recs.update(json.load(f))
    for path in sorted(glob.glob(os.path.join(REC, "*.json"))):
        if os.path.basename(path) == "dump.json":
            continue
        with open(path, encoding="utf-8") as f:
            r = json.load(f)
        recs[r["reportId"]] = r
    return recs


def load_roster():
    with open(ROSTER_FILE, encoding="utf-8") as f:
        d = json.load(f)
    return d["roster"], d.get("labels", {})


def session_obj(rid, r, labels):
    pitches = sorted(r["pitches"], key=lambda p: int(p["num"]))
    hosted = bool(r.get("videoBase"))
    for p in pitches:
        n = int(p.get("angles", 8))
        missing = set(p.get("missing", []))
        p["angleList"] = [a for a in (range(1, n + 1) if hosted else REPO_ANGLES) if a <= n and a not in missing] or [1]
    s = {
        "reportId": rid,
        "date": r.get("date"),
        "videoPrefix": r.get("videoPrefix"),
        "videoBase": r.get("videoBase") or ("videos/" + rid + "/"),
        "weightKg": r.get("weightKg"),
        "pitches": pitches,
        "headline": r["headline"],
        "seqPeak": r["seqPeak"],
        "seqTime": r["seqTime"],
    }
    if r.get("partial"):
        s["partial"] = r["partial"]
    label = r.get("label") or labels.get(rid)
    if label:
        s["label"] = label
    return s


def build():
    recs = load_records()
    roster, labels = load_roster()
    team_order, players, missing = [], [], []
    for entry in roster:
        team, name, rids = entry["team"], entry["name"], entry["rids"]
        if team not in team_order:
            team_order.append(team)
        have = [rid for rid in rids if rid in recs]
        if not have:
            missing.append(f"{name} ({team})")
            continue
        sessions = [session_obj(rid, recs[rid], labels) for rid in have]
        sessions.sort(key=lambda s: (s["date"] or ""))
        for i, s in enumerate(sessions):
            s["sessionNo"] = i + 1
        players.append({
            "name": name, "team": team,
            "hand": recs[have[0]]["hand"],
            "jersey": recs[have[-1]].get("jersey"),
            "sessions": sessions, "sessionCount": len(sessions),
        })

    teams = [t for t in team_order if any(p["team"] == t for p in players)]
    teamAvg, seqAvg = {}, {}
    for t in teams:
        ps = [p for p in players if p["team"] == t]
        ta, sa = {}, {}
        for k in HKEYS:
            vals = [s["headline"][k]["v"] for p in ps for s in p["sessions"]
                    if s["headline"].get(k) and s["headline"][k].get("v") is not None]
            if vals: ta[k] = round(statistics.mean(vals), 1)
        for k in SEQ:
            vals = [s["seqPeak"][k] for p in ps for s in p["sessions"] if s["seqPeak"].get(k) is not None]
            if vals: sa[k] = round(statistics.mean(vals))
        teamAvg[t], seqAvg[t] = ta, sa

    data = {
        "teams": teams,
        "team": teams[0] if teams else "",
        "generated": datetime.date.today().isoformat(),
        "angleSet": REPO_ANGLES,
        "players": players,
        "teamAvg": teamAvg,
        "seqAvg": seqAvg,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("window.NB_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n")
    print("teams:", teams)
    print("players:", len(players), "| sessions:", sum(p["sessionCount"] for p in players))
    if missing:
        print("NOT YET EXTRACTED (skipped):", missing)
    return data


if __name__ == "__main__":
    build()
