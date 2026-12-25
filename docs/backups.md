# Backups

Gamedex keeps two kinds of thing on its data volume (`gamedex-data`, an iSCSI zvol on
the TrueNAS): data you made, and caches that can be fetched again. The data lives in
SQLite. This is how it is backed up, and how to get it back.

## What is protected, and how

| What | How | Restore points |
|---|---|---|
| The SQLite databases listed under `backup.litestream.databases` in `values.yaml` | A Litestream sidecar streams every committed write to the `gamedex-backup` volume (NFS, a separate dataset) about a second after it happens | Any moment in the last 7 days, with a full snapshot each night |
| The whole data volume, including the above, uploads and every cache | The cluster's weekly k8up run copies it to the restic repository on the NAS | Weekly: the last 3, plus 6 weekly and 3 monthly |
| The `gamedex-backup` volume itself | The same weekly k8up run | Weekly, as above |

The replicated databases:

- `accounts`: logins and sessions
- `edits`: writes from the web not yet keyed into the spreadsheet
- `hardware`: consoles, accessories and PC builds
- `prefs`: synced views, Plan, pins, events and theme
- `platforms`: linked platforms and their playtime history
- `upc`: barcodes you taught it
- `enrichment`: every match, including the ones fixed by hand
- `translations`: the translation crawl

`catalogue.sqlite` is left out on purpose. It is IGDB's whole games table, and the
weekly sync rebuilds it in about seven minutes.

Files that are not SQLite, such as your uploaded box art (`covers/uploads`) and
`nas.json`, are covered by the weekly k8up copy only. Each is written whole and
renamed into place, so a weekly copy of one is never half-written.

Why both: the k8up copy reads the live database files while the server may be
writing to them, so the copy of a database it took can be torn. The Litestream
replica is consistent by construction, and the weekly k8up run also copies the
replica, so the restic snapshots hold a clean copy of every database too.

Both live on the same TrueNAS. Losing that box loses the data and its backups
together; that is the homelab's accepted scope (`selfhosted/docs/disaster-recovery.md`).

## Automatic restore on start

Before the server starts, the `litestream-restore` init container looks at each
replicated database. If its file is **missing**, it is restored from the replica.
If the file exists, it is left alone. If there is no replica yet, it is skipped.
So a lost or re-created data volume comes back with its data, at the cost of a
slower first start while `enrichment.sqlite` (about 200 MB) is restored.

Two consequences:

- **Deleting a database no longer resets it.** It comes back at the next start.
  To start one from empty on purpose (re-seeding the admin account, say), see
  [Deliberately resetting a database](#deliberately-resetting-a-database).
- **A database deleted without its `-wal` file stops the pod from starting.**
  The init container refuses to restore next to a leftover write-ahead log rather
  than guess which one is right, and the startup-failure alert fires. Look at the
  logs (`kubectl -n games logs deploy/gamedex -c litestream-restore`), then
  remove the stray `-wal` and `-shm` files, or restore the database by hand.

## Restoring by hand

### A database to a point in time

For example, the edits database as it was before a bad import. Scale gamedex down so
nothing writes to the database while it is replaced. This restores to a scratch file
first, then swaps it in:

```bash
kubectl -n games scale deploy/gamedex --replicas=0
kubectl -n games run restore --rm -it --restart=Never --image=litestream/litestream:0.5.20 \
  --overrides='{"spec":{"securityContext":{"runAsUser":1000,"runAsGroup":1000},
    "containers":[{"name":"restore","image":"litestream/litestream:0.5.20","stdin":true,"tty":true,
      "command":["/bin/sh"],
      "volumeMounts":[{"name":"data","mountPath":"/data"},{"name":"backup","mountPath":"/backup"}]}],
    "volumes":[{"name":"data","persistentVolumeClaim":{"claimName":"gamedex-data"}},
               {"name":"backup","persistentVolumeClaim":{"claimName":"gamedex-backup"}}]}}'

# inside the pod: list what can be restored, then restore beside the live file
litestream ltx -level all file:///backup/edits.sqlite | tail
litestream restore -timestamp 2026-12-24T18:00:00Z -integrity-check full \
  -o /data/edits.sqlite.restored file:///backup/edits.sqlite
mv /data/edits.sqlite /data/edits.sqlite.before-restore
rm -f /data/edits.sqlite-wal /data/edits.sqlite-shm
mv /data/edits.sqlite.restored /data/edits.sqlite
exit

kubectl -n games scale deploy/gamedex --replicas=1
```

Leave out `-timestamp` for the latest state. A timestamp has to fall inside the range
`ltx` lists, so one later than the newest file is an error ("timestamp does not
exist"), not "the latest". `litestream restore -dry-run` prints the plan without
writing anything. The replaced database's old replica history is still
there afterwards. Litestream sees the swapped-in file as a new database and starts
from a fresh snapshot.

### From the weekly k8up copy

When the replica volume itself is the problem, restore from restic with the k8up
runbook (`selfhosted/infra/k8up/README.md`, "Proving a restore"). Prefer the copy of
`gamedex-backup` over the copy of `gamedex-data` for any SQLite file: restore that
volume's directory, then run `litestream restore` against it as above.

## Deliberately resetting a database

To start a database from empty, it has to go from the replica too, or the next start
restores it:

```bash
kubectl -n games scale deploy/gamedex --replicas=0
# in a pod with both volumes mounted, as above:
rm -f /data/accounts.sqlite /data/accounts.sqlite-wal /data/accounts.sqlite-shm
rm -rf /data/.accounts.sqlite-litestream /backup/accounts.sqlite
kubectl -n games scale deploy/gamedex --replicas=1
```

The restic snapshots still hold the old copy if you change your mind.

## Restore drill

Run this after a change to the backup setup, and now and then otherwise:

```bash
tools/backup_drill.sh
```

It restores every database on the replica into a throwaway pod, runs a full
`PRAGMA integrity_check` on each, and prints its row count next to the live one. It
only reads: the replica is mounted read-only, the restore goes to the pod's own
disk, and gamedex keeps running. The busiest databases (enrichment, translations,
platforms) can read a few rows ahead live, which is the last second of writes, not
loss.

## Watching it

- `kubectl -n games logs deploy/gamedex -c litestream`: replication, nightly
  snapshots, and the 6-hourly validation of the replica's files.
- A crash-looping sidecar trips the cluster's existing startup-failure alert.
- Not yet alerted: a sidecar that keeps running but stops syncing. Litestream can
  export Prometheus metrics (`addr:`), but Alloy only scrapes the dedicated health
  port, so wiring them into Grafana is a selfhosted change.

## Adding a database

Open it with `dbfile.open_db` (never a bare `sqlite3.connect`;
`tools/tests/database_files.py` enforces this) so it is in WAL mode, then add its file
name to `backup.litestream.databases`. Accounts that keep their own databases under
`/data/users/<id>/` (the parked open-signup branch) need Litestream's directory
replication (`dir:` with a `pattern:`) instead of a fixed list.
