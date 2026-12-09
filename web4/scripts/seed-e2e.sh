#!/bin/sh
# Seed the fake-vendor server (uv run python -m scripts.e2e_server, :8765) for the web4 browser pass.
# Invented data only. Run once after each server start (its data is fresh on every start).
set -e
API="${API_URL:-http://127.0.0.1:8765}"
JAR="$(mktemp)"
trap 'rm -f "$JAR"' EXIT
H="-H X-Requested-With:outbound -H Content-Type:application/json"
me=$(curl -s -c "$JAR" $H -d '{"email":"operator@e2e.example","password":"E2e-password-1234567!"}' "$API/api/auth/login")
WS=$(printf '%s' "$me" | python3 -c "import sys,json; print([w['id'] for w in json.load(sys.stdin)['workspaces'] if w['slug']=='default'][0])")
add() {
  row=$(curl -s -b "$JAR" $H -H "X-Workspace-Id: $WS" -d "{\"company\":\"$1\",\"person\":\"$2\",\"title\":\"$3\"}" "$API/api/targets" |
    python3 -c "import sys,json; d=json.load(sys.stdin); print(next((x.get('row_id') or x.get('id') for x in d.get('rows') or [] if (x.get('row_id') or x.get('id'))),''))")
  [ -n "$row" ] && curl -s -o /dev/null -w "$1: %{http_code}\n" -b "$JAR" $H -H "X-Workspace-Id: $WS" -d "{\"domain\":\"$4\"}" "$API/api/targets/$row/confirm"
}
add "Quillmark Freight" "Rowan Vale" "Head of Operations" quillmarkfreight.io
add "Tansy Cold Chain" "Ines Doro" "VP Operations" tansycoldchain.io
add "Bellwether Parts" "Kofi Amar" "COO" bellwetherparts.io
add "Osier Packaging" "Lena Brandt" "Head of Supply Chain" osierpack.io
curl -s -o /dev/null -w "run: %{http_code}\n" -b "$JAR" $H -H "X-Workspace-Id: $WS" -d '{"mode":"manual"}' "$API/api/runs"
curl -s -o /dev/null -w "job workspace: %{http_code} (201 new, 409 exists)\n" -b "$JAR" $H -d '{"name":"Alex Job Search","kind":"job_seeker"}' "$API/api/me/workspaces"
echo "Wait about 30 s for the drafts before running the pass."
