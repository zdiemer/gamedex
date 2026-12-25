#!/usr/bin/env bash
# Prove the Litestream backup restores: docs/backups.md, "Restore drill".
#
# Restores every database on the replica volume into a throwaway pod, runs SQLite's
# full integrity check on each, and compares its row counts with the live database.
# Read-only against both: the replica is mounted read-only, the restore goes to the
# pod's own scratch disk, and the live counts are read with mode=ro. gamedex keeps
# running throughout. Exit status is non-zero if any database fails to restore or
# fails its integrity check.
#
#   tools/backup_drill.sh                 # every database on the replica
#   NAMESPACE=games RELEASE=gamedex tools/backup_drill.sh
#
# Live counts can run a little ahead of the restore for the databases the server
# writes to constantly (enrichment, translations, platforms): that is the second or
# so between the replica's last sync and the moment the counts are read, not loss.

set -euo pipefail

NAMESPACE="${NAMESPACE:-games}"
RELEASE="${RELEASE:-gamedex}"
IMAGE="${IMAGE:-litestream/litestream:0.5.20}"
POD="${RELEASE}-backup-drill-$(date +%s)"
K=(kubectl -n "$NAMESPACE")

command -v kubectl >/dev/null || { echo "kubectl required" >&2; exit 1; }
"${K[@]}" get pvc "${RELEASE}-backup" >/dev/null \
  || { echo "no ${RELEASE}-backup volume: is backup.litestream enabled?" >&2; exit 1; }

# What runs in the pod. One summary line per database:
#   DB <name> <integrity> <tables> <rows> <table>=<n>,...
read -r -d '' DRILL <<'SH' || true
set -u
status=0
for dir in /backup/*.sqlite; do
  [ -d "$dir" ] || continue
  name=$(basename "$dir")
  out="/out/$name"
  if ! litestream restore -o "$out" "file://$dir" >/tmp/restore.log 2>&1; then
    echo "DB $name RESTORE-FAILED"; sed 's/^/   /' /tmp/restore.log; status=1; continue
  fi
  check=$(sqlite3 "$out" 'PRAGMA integrity_check;' | head -1)
  [ "$check" = "ok" ] || status=1
  counts=""; total=0; n=0
  for t in $(sqlite3 "$out" "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"); do
    c=$(sqlite3 "$out" "SELECT COUNT(*) FROM \"$t\";")
    counts="$counts$t=$c,"; total=$((total + c)); n=$((n + 1))
  done
  echo "DB $name $check $n $total ${counts%,}"
done
exit $status
SH

OVERRIDES=$(python3 - "$IMAGE" "$RELEASE" "$DRILL" <<'PY'
import json, sys
image, release, script = sys.argv[1:]
print(json.dumps({"spec": {
    "restartPolicy": "Never",
    "securityContext": {"runAsUser": 1000, "runAsGroup": 1000, "runAsNonRoot": True,
                        "seccompProfile": {"type": "RuntimeDefault"}},
    "containers": [{
        "name": "drill", "image": image,
        "command": ["/bin/sh", "-c", script],
        "securityContext": {"allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True,
                            "capabilities": {"drop": ["ALL"]}},
        "volumeMounts": [{"name": "backup", "mountPath": "/backup", "readOnly": True},
                         {"name": "out", "mountPath": "/out"},
                         {"name": "tmp", "mountPath": "/tmp"}],
    }],
    "volumes": [{"name": "backup", "persistentVolumeClaim": {"claimName": f"{release}-backup", "readOnly": True}},
                {"name": "out", "emptyDir": {"sizeLimit": "4Gi"}},
                {"name": "tmp", "emptyDir": {"medium": "Memory", "sizeLimit": "16Mi"}}],
}}))
PY
)

cleanup() { "${K[@]}" delete pod "$POD" --ignore-not-found --wait=false >/dev/null 2>&1 || true; }
trap cleanup EXIT

echo "==> restoring every replicated database in pod ${POD}"
"${K[@]}" run "$POD" --image="$IMAGE" --restart=Never --overrides="$OVERRIDES" >/dev/null
# Running and then Succeeded/Failed: wait on the phase, not on Ready.
for _ in $(seq 1 120); do
  phase=$("${K[@]}" get pod "$POD" -o jsonpath='{.status.phase}' 2>/dev/null || true)
  [[ "$phase" == Succeeded || "$phase" == Failed ]] && break
  sleep 5
done
RESTORED=$("${K[@]}" logs "$POD")
[[ "${phase:-}" == Succeeded || "${phase:-}" == Failed ]] \
  || { echo "drill pod did not finish (phase: ${phase:-unknown})" >&2; echo "$RESTORED"; exit 1; }

echo "==> reading the live databases (read-only)"
LIVE=$("${K[@]}" exec "deploy/${RELEASE}" -c gamedex -- python3 -c '
import glob, os, sqlite3
for f in sorted(glob.glob("/data/*.sqlite")):
    db = sqlite3.connect(f"file:{f}?mode=ro", uri=True)
    tables = [r[0] for r in db.execute(
        "SELECT name FROM sqlite_master WHERE type=\"table\" AND name NOT LIKE \"sqlite_%\" ORDER BY name")]
    print("DB", os.path.basename(f), sum(db.execute(f"SELECT COUNT(*) FROM \"{t}\"").fetchone()[0] for t in tables))
')

python3 - "$RESTORED" "$LIVE" "$phase" <<'PY'
import sys
restored, live, phase = sys.argv[1:]
live_rows = {p[1]: int(p[2]) for p in (l.split() for l in live.splitlines()) if p[:1] == ["DB"]}
bad = 0
print(f"\n{'database':<22}{'integrity':<12}{'tables':>7}{'restored rows':>15}{'live rows':>12}  ")
for line in restored.splitlines():
    p = line.split()
    if p[:1] != ["DB"]:
        print(line)
        continue
    name = p[1]
    if p[2] == "RESTORE-FAILED":
        print(f"{name:<22}{'RESTORE FAILED':<12}")
        bad += 1
        continue
    check, tables, rows = p[2], int(p[3]), int(p[4])
    lv = live_rows.get(name)
    note = "" if lv == rows else ("  (live is ahead)" if lv is not None and lv > rows else "  (DIFFERS)")
    bad += check != "ok"
    print(f"{name:<22}{check:<12}{tables:>7}{rows:>15}{lv if lv is not None else '-':>12}{note}")
print()
if bad or phase != "Succeeded":
    print(f"FAIL: {bad} database(s) did not restore cleanly")
    sys.exit(1)
print("OK: every replicated database restored and passed a full integrity check")
PY
