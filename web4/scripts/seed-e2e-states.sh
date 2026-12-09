#!/bin/sh
# Extra workspaces for the web4 screenshot pass (STATES=1). Run AFTER seed-e2e.sh against the fake-vendor server.
# Invented data only; idempotent (a workspace or invitation that exists is left alone).
# cs-empty js-empty cs-noresults cs-stopped cs-nomailbox cs-held cs-running cs-many, plus member@e2e.example (member of default).
# The read-only viewer is the staff account (staff@e2e.example), who opens any workspace read-only.
# Not seeded: a failed delivery and a credit wait (no fake-world path); cs-held holds leads by country rules only.
set -e
exec python3 - "${API_URL:-http://127.0.0.1:8765}" <<'PY'
import sys, json, re, urllib.request, urllib.error, http.cookiejar, uuid
API = sys.argv[1]; PW = "E2e-password-1234567!"
class S:
    def __init__(s, email):
        s.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        s.me = s.call("POST", "/api/auth/login", {"email": email, "password": PW})
    def call(s, method, path, body=None, ws=None, raw=None, ctype="application/json"):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        h = {"X-Requested-With": "outbound"}
        if data is not None: h["Content-Type"] = ctype
        if ws: h["X-Workspace-Id"] = ws
        try:
            with s.op.open(urllib.request.Request(API + path, data=data, method=method, headers=h)) as r:
                t = r.read(); return json.loads(t) if t else {}
        except urllib.error.HTTPError as e:
            return {"_status": e.code, "_body": e.read().decode()[:200]}
op = S("operator@e2e.example"); staff = S("staff@e2e.example")
PROFILE = {"reviewed_at": "2026-10-18T00:00:00+00:00", "company_name": "Quantra", "narrative": "We forecast renewable output.",
  "value_propositions": ["Cuts forecast error 20-35%"], "signature_name": "Sam Lee", "signature_title": "CPO, Quantra",
  "legal_name": "Quantra Energy Ltd", "postal_address": "1 Main St, Leeds", "registration_details": "Company no. 99999999",
  "contact_info": "sam@quantra.example"}
SEEKER = {"reviewed_at": "2026-10-18T00:00:00+00:00", "signature_name": "Alex Doe", "signature_title": "Backend engineer",
  "years": 6, "location": "Leeds, UK", "roles_sought": ["Backend engineer"], "contact_info": "alex@e2e.example"}
SEEKERS_DONE = set()
def workspace(slug, kind):
    found = [w for w in op.me["workspaces"] if w["slug"] == slug]
    if found: return found[0]["id"], False
    made = op.call("POST", "/api/me/workspaces", {"name": slug, "kind": kind})
    assert made.get("id"), made
    print(slug, "made as", made["slug"]); return made["id"], True
def setup(ws, kind, titles=("CTO",), icp="Utilities"):
    if kind == "seller" or ws not in SEEKERS_DONE: op.call("PUT", "/api/settings/sender-profile", PROFILE if kind == "seller" else SEEKER, ws)
    cs = op.call("GET", "/api/settings/campaigns", ws=ws)
    fields = {"target_titles": list(titles), "icp_description": icp if kind == "seller" else "Companies that could hire me"}
    if cs:  # a new workspace starts with an empty "default" campaign: fill it in, then switch it on
        op.call("PATCH", f"/api/settings/campaigns/{cs[0]['id']}", fields, ws)
        op.call("POST", f"/api/settings/campaigns/{cs[0]['id']}/activate", ws=ws)
    else:
        c = op.call("POST", "/api/settings/campaigns", {"name": "Main", **fields}, ws)
        if c.get("id"): op.call("POST", f"/api/settings/campaigns/{c['id']}/activate", ws=ws)
def add(ws, rows):
    for r in rows: op.call("POST", "/api/targets", r, ws)
def run(ws): op.call("POST", "/api/runs", {"mode": "manual"}, ws)
SPECS = [("cs-empty", "seller"), ("js-empty", "job_seeker"), ("cs-noresults", "seller"), ("cs-stopped", "seller"),
         ("cs-nomailbox", "seller"), ("cs-held", "seller"), ("cs-running", "seller"), ("cs-many", "seller")]
ids = {}; AFTER = {}; NEW = []
for slug, kind in SPECS:
    ids[slug], new = workspace(slug, kind)
    if not new: continue
    NEW.append(slug)
    setup(ids[slug], kind, titles=("Chief Beekeeper",) if slug == "cs-noresults" else ("CTO",))
    ws = ids[slug]
    if slug == "cs-noresults":
        add(ws, [{"company": f"Nowhere Co {i}", "website": f"nowhere-{i}.io", "title": "Chief Beekeeper", "country": "US"} for i in range(1, 5)])
        AFTER[slug] = ["manual", "discovery"]  # a finished search that finds nothing
    elif slug == "cs-stopped":
        add(ws, [{"company": f"Stopped Co {i}", "website": f"stopped-{i}.io", "country": "US"} for i in range(1, 3)])
        print("engine stop", op.call("POST", "/api/engine/stop", ws=ws).get("_status", "ok"))
    elif slug == "cs-held":
        print("country rules", staff.call("PUT", f"/api/admin/customers/{ws}/country-rules", {"choice": "on", "note": "screenshots"}).get("_status", "ok"))
        add(ws, [{"company": f"Held Co {c}", "website": f"held-{c.lower()}.io", "country": c} for c in ["DE", "FR", "IT", "ES", "NL"]]); AFTER[slug] = ["manual"]
    elif slug == "cs-many":
        csv = "company,website,title,country\n" + "".join(f"Bulk Co {i},bulk-{i}.io,CTO,US\n" for i in range(1, 261))
        b = uuid.uuid4().hex
        body = (f"--{b}\r\nContent-Disposition: form-data; name=\"preview\"\r\n\r\nfalse\r\n--{b}\r\n"
                f"Content-Disposition: form-data; name=\"file\"; filename=\"bulk.csv\"\r\nContent-Type: text/csv\r\n\r\n{csv}\r\n--{b}--\r\n").encode()
        r = op.call("POST", "/api/targets/upload", ws=ws, raw=body, ctype=f"multipart/form-data; boundary={b}")
        AFTER[slug] = ["manual"]
        print("cs-many upload", r.get("_status", "ok"), r.get("_body", ""))
    elif slug == "cs-running":
        add(ws, [{"company": f"Runner Co {i}", "website": f"runner-{i}.io", "country": "US"} for i in range(1, 4)])
# a website that is not a real address waits for a person to confirm it: confirm every waiting row, then start the runs
for slug in NEW:
    if slug in ("cs-empty", "js-empty"): continue
    left = 110 if slug == "cs-many" else 0  # cs-many keeps 110 rows waiting for a person, so Needs you shows 99+
    for _ in range(4):  # the waiting list shows 200 at a time
        rows = op.call("GET", "/api/targets/waiting", ws=ids[slug]) or []
        for row in (rows[:-left] if left else rows):
            dom = (row.get("raw") or {}).get("website")
            if dom: op.call("POST", f"/api/targets/{row['id']}/confirm", {"domain": dom}, ids[slug])
        if left and len(rows) <= left: break
    for mode in AFTER.get(slug, []): op.call("POST", "/api/runs", {"mode": mode, "limit": 300}, ids[slug])
for slug, _ in SPECS:
    s = op.call("GET", "/api/setup", ws=ids[slug]); print(slug, "setup done:", s.get("done"), s.get("_status", ""))
# alex-job-search (made by seed-e2e.sh): a finished job workspace with companies and drafts
if "alex-job-search" in [w["slug"] for w in op.me["workspaces"]] and not op.call("GET", "/api/companies?limit=1", ws=[w["id"] for w in op.me["workspaces"] if w["slug"] == "alex-job-search"][0]).get("items"):
    ajs = [w["id"] for w in op.me["workspaces"] if w["slug"] == "alex-job-search"][0]
    lines = ["Alex Doe", "Backend engineer, Leeds UK", "6 years building payment and logistics services", "Skills: Python, PostgreSQL, Go",
             "2021 - Present  Senior Engineer, Sampleworks", "2018 - 2021  Engineer, Examplecorp"]
    text = "BT /F1 11 Tf 14 TL 50 780 Td " + " ".join(f"({l}) Tj T*" for l in lines) + " ET"
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            f"<< /Length {len(text)} >>\nstream\n{text}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out = "%PDF-1.4\n"; at = []
    for i, o in enumerate(objs): at.append(len(out)); out += f"{i+1} 0 obj\n{o}\nendobj\n"
    x = len(out); out += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n" + "".join(f"{a:010d} 00000 n \n" for a in at)
    out += f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n"
    b = uuid.uuid4().hex
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"alex-doe.pdf\"\r\nContent-Type: application/pdf\r\n\r\n{out}\r\n--{b}--\r\n").encode("latin1")
    print("resume", op.call("POST", "/api/candidate/sources/resume/upload", ws=ajs, raw=body, ctype=f"multipart/form-data; boundary={b}").get("_status", "ok"))
    draft = op.call("POST", "/api/setup/profile-draft", {}, ajs)
    fields = draft.get("fields") or {}
    fields.update({"signature_name": "Alex Doe", "signature_title": "Backend engineer"})
    SEEKERS_DONE.add(ajs)
    print("profile confirm", op.call("PUT", "/api/settings/sender-profile", fields, ajs).get("_status", "ok"))
    setup(ajs, "job_seeker")
    add(ajs, [{"company": f"Lanternworks {i}", "website": f"lanternworks{i}.io", "country": "GB"} for i in range(1, 4)]); run(ajs)
    print("alex-job-search finished-setup seeded")
# a mailbox for the workspaces that should have one (cs-nomailbox, cs-empty and js-empty stay without)
for name in ("Alex Job Search", "cs-noresults", "cs-stopped", "cs-held", "cs-running", "cs-many"):
    try: urllib.request.urlopen(urllib.request.Request(API + "/e2e/mailbox?name=" + name.replace(" ", "%20"), method="POST", data=b""))
    except urllib.error.HTTPError as e: print("mailbox", name, e.code)
# member@e2e.example also joins cs-held and alex-job-search (an existing account accepts the invitation signed in)
mem = None
for slug in ("cs-held", "alex-job-search"):
    wid = [w["id"] for w in op.me["workspaces"] if w["slug"] == slug]
    if not wid: continue
    r = op.call("POST", "/api/team/invitations", {"email": "member@e2e.example", "role": "member"}, wid[0])
    if r.get("_status"): print("member invite", slug, r["_status"], r["_body"][:60]); continue
    mail = json.loads(urllib.request.urlopen(API + "/e2e/outbox").read())
    tok = [re.search(r"/invite/([\w-]+)", m["text"]).group(1) for m in mail if m["to"] == "member@e2e.example"][-1]
    mem = mem or S("member@e2e.example")
    print("member accept", slug, mem.call("POST", f"/api/auth/invitations/{tok}/accept", {"name": "Mia", "password": PW, "accept_terms": True}).get("_status", "ok"))
# member@e2e.example joins the default workspace
default = [w["id"] for w in op.me["workspaces"] if w["slug"] == "default"][0]
inv = op.call("POST", "/api/team/invitations", {"email": "member@e2e.example", "role": "member"}, default)
if inv.get("_status"): print("member invite:", inv["_status"], inv["_body"][:80], "(already a member?)")
else:
    mail = json.loads(urllib.request.urlopen(API + "/e2e/outbox").read())
    tok = [re.search(r"/invite/([\w-]+)", m["text"]).group(1) for m in mail if m["to"] == "member@e2e.example"][-1]
    print("member accept:", S.call(op, "POST", f"/api/auth/invitations/{tok}/accept", {"name": "Mia", "password": PW, "accept_terms": True}).get("_status", "ok"))
PY
