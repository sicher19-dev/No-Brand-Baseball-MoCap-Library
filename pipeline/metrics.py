"""No Brand MoCap Library — report-card metrics computed from a Qualisys data file.

The library's 18-metric headline card and the kinematic-sequence block are the
all-pitch mean ± SD (sample SD) of these Qualisys scalars, which is exactly what
the Qualisys web report's tables show when every pitch is switched on.
Computing them from the data file makes the pipeline independent of how the
report page happens to be laid out.
"""
import statistics as st

M_TO_IN = 39.3701

# headline key -> (scalar id, multiplier, decimals)
HEADLINE = {
    "stride_pct_bh":   ("STRIDE_LENGTH_MEAN_PERCENT",              1,       0),
    "stride_abs_in":   ("STRIDE_LENGTH",                           M_TO_IN, 0),
    "lead_knee_fs":    ("Lead_Knee_Angle@Footstrike_X",            1, 1),
    "lead_knee_rel":   ("Lead_Knee_Angle@Release_X",               1, 1),
    "hss_fs":          ("Hip Shoulders Sep@Footstrike_Z",          1, 1),
    "hss_maxer":       ("Hip Shoulders Sep@Max_Shoulder_Rot_Z",    1, 1),
    "max_er":          ("Pitching_Shoulder_Angle@Max_Shoulder_Rot_Z", 1, 1),
    "sh_horiz_abd_fs": ("Pitching_Shoulder_Angle@Footstrike_X",    1, 1),
    "sh_abd_rel":      ("Pitching_Shoulder_Angle@Release_Y",       1, 1),
    "max_ir_vel":      ("Shoulder_Vel_Min_Abs_Z",                  1, 1),
    "elbow_fs":        ("Pitching_Elbow_Angle@Footstrike_X",       1, 1),
    "elbow_maxer":     ("Pitching_Elbow_Angle@Max_Shoulder_Rot_X", 1, 1),
    "elbow_rel":       ("Pitching_Elbow_Angle@Release_X",          1, 1),
    "elbow_varus_nm":  ("Elbow_Torque_Nm@Max_Shoulder_Rot",        1, 1),
    "trunk_fwd_rel":   ("Trunk_Angle@Release_X",                   1, 1),
    "trunk_lat_rel":   ("Trunk_Angle@Release_Y",                   1, 1),
    "trunk_rot_fs":    ("Trunk_Angle@Footstrike_Z",                1, 1),
    "pelvis_rot_fs":   ("Pelvis_Angle@Footstrike_Z",               1, 1),
}
UNITS = {"stride_pct_bh": "%", "stride_abs_in": "in", "max_ir_vel": "°/s", "elbow_varus_nm": "Nm"}

SEQ_PEAK = {"Pelvis": "Pelvis_Ang_Vel_max", "Trunk": "Thorax_Ang_Vel_max",
            "Shoulder": "Pitching_Shoulder_Ang_Vel_max", "Arm": "Pitching_Humerus_Ang_Vel_max",
            "Elbow": "Pitching_Elbow_Ang_Vel_max", "Hand": "Pitching_Hand_Ang_Vel_max"}
SEQ_TIME = {"Pelvis": "MaxPelvisVelTime", "Trunk": "MaxThoraxVelTime", "Shoulder": "MaxShoulderVelTime",
            "Arm": "MaxHumerusVelTime", "Elbow": "MaxElbowVelTime", "Hand": "MaxHandVelTime"}


def _index(data):
    return {x["id"]: x for x in data["results"] if x.get("type") == "scalar"}


def _values(scalar, pitch_ids):
    out = []
    for e in scalar["data"]:
        if e["measurement"] not in pitch_ids:
            continue
        v = e.get("values") or []
        if v and v[0] is not None:
            out.append(float(v[0]))
    return out


def compute(data, pitch_ids):
    """data: parsed data.gz.json; pitch_ids: set of measurement ids to include (all pitches with video)."""
    idx = _index(data)
    missing = []
    headline = {}
    for key, (sid, mult, dec) in HEADLINE.items():
        sc = idx.get(sid)
        vals = _values(sc, pitch_ids) if sc else []
        if len(vals) < 2:
            missing.append(sid); headline[key] = None; continue
        mu = st.mean(vals) * mult
        sd = st.stdev(vals) * mult
        r = (lambda x: int(round(x))) if dec == 0 else (lambda x: round(x, dec))
        headline[key] = {"v": r(mu), "sd": r(sd), "u": UNITS.get(key, "°")}
    peak, time = {}, {}
    for seg, sid in SEQ_PEAK.items():
        vals = _values(idx[sid], pitch_ids) if sid in idx else []
        if vals: peak[seg] = int(round(st.mean(vals)))
        else: missing.append(sid)
    for seg, sid in SEQ_TIME.items():
        vals = _values(idx[sid], pitch_ids) if sid in idx else []
        if vals: time[seg] = int(round(st.mean(vals) * 1000))
        else: missing.append(sid)
    return headline, peak, time, missing
