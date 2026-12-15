// No Brand MoCap Library — "Add report" relay (Cloudflare Worker)
//
// The library page POSTs {url, team, name, label, passcode} here. If the passcode is
// right and the link is a real Qualisys report, this asks GitHub to run the
// "Add MoCap report" workflow, which does everything else. Coaches never need a
// GitHub account, and the GitHub token never leaves this worker.
//
// Secrets/variables to set on the worker (see SETUP.md):
//   PASSCODE       — the shared No Brand passcode coaches type into the form
//   GITHUB_TOKEN   — fine-grained token, Contents: read & write on the library repo
//   GITHUB_REPO    — "sicher19-dev/No-Brand-Baseball-MoCap-Library"
//   ALLOWED_ORIGIN — "https://sicher19-dev.github.io"

export default {
  async fetch(req, env) {
    const origin = env.ALLOWED_ORIGIN || "*";
    const cors = {
      "Access-Control-Allow-Origin": origin,
      "Access-Control-Allow-Methods": "POST, OPTIONS",
      "Access-Control-Allow-Headers": "content-type",
    };
    const json = (obj, status = 200) =>
      new Response(JSON.stringify(obj), { status, headers: { "content-type": "application/json", ...cors } });

    if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
    if (req.method !== "POST") return json({ error: "POST only" }, 405);

    let body;
    try { body = await req.json(); } catch { return json({ error: "Bad request" }, 400); }

    if (!env.PASSCODE || !env.GITHUB_TOKEN || !env.GITHUB_REPO)
      return json({ error: "Relay isn't configured yet (missing PASSCODE / GITHUB_TOKEN / GITHUB_REPO)" }, 500);
    if ((body.passcode || "") !== env.PASSCODE) return json({ error: "Wrong passcode" }, 401);

    const m = /\/r\/([A-Za-z0-9_-]+)/.exec(body.url || "");
    if (!m) return json({ error: "That doesn't look like a Qualisys report link" }, 400);
    const rid = m[1];
    const team = String(body.team || "").trim().slice(0, 60);
    if (!team) return json({ error: "Team group is required" }, 400);

    // Make sure the report exists and is readable before we start a build
    const chk = await fetch(`https://report.qualisys.com/api/v2/report/${rid}`, { headers: { "user-agent": "nobrand-mocap-relay" } });
    if (chk.status !== 200) return json({ error: `Qualisys returned ${chk.status} for that report — is the link right and the report shared?` }, 400);
    const rep = await chk.json();
    const pitches = (rep.measurements || []).filter(x => (x.resources || []).some(r => r.type === "video")).length;
    if (!pitches) return json({ error: "That report has no pitch videos" }, 400);

    const payload = {
      event_type: "add-report",
      client_payload: {
        url: `https://report.qualisys.com/r/${rid}/details`,
        team,
        name: String(body.name || "").trim().slice(0, 80),
        label: String(body.label || "").trim().slice(0, 80),
      },
    };
    const gh = await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/dispatches`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "nobrand-mocap-relay",
        "content-type": "application/json",
      },
      body: JSON.stringify(payload),
    });
    if (gh.status !== 204) {
      const t = await gh.text().catch(() => "");
      return json({ error: `GitHub refused the request (${gh.status}) ${t.slice(0, 120)}` }, 502);
    }
    return json({ ok: true, reportId: rid, player: rep.subject && rep.subject.displayName, pitches });
  },
};
