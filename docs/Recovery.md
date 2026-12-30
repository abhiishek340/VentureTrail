# Backup, recovery and upgrades

## I made a mistake

```bash
python3 vt.py timeline
python3 vt.py undo 12 --reason "It was a real order"
```

The second command shows the effect and a code. Repeat it with `--confirm CODE` to apply it. If later changes touched the same records, undo those first. The message names them.

## Back up

```bash
python3 vt.py backup ~/Backups/pilots-2026-12-30.db
```

This is safe while the interface is open. The copy is checked before it gets its name, and an existing file is never overwritten.

## Restore

Close the interface, then:

```bash
python3 vt.py restore ~/Backups/pilots-2026-12-30.db
```

The backup is checked first. The database it replaces is kept beside it as `project.db.before-restore-1`.

## The file seems damaged

`python3 vt.py verify-data` names the first revision that does not add up. Restore the last good backup. Keep the damaged file, because `history` may still read parts of it.

## Upgrade from the first release

Files from the first version, which had one table and one project, are upgraded the first time you use them. Every revision keeps its number and date. The original is kept as `project.db.v1-1`. If anything does not match, the upgrade stops and changes nothing.

To go back, put the kept file in place of `project.db` and use the older code. Newer work is not carried back. A database from a newer version than your code is refused and left alone.

## Remove VentureTrail

Delete the folder you cloned. If you installed the skill, first run `python3 vt.py remove --from FOLDER`. Your records are in `.venturetrail` in each project folder and stay until you delete them.
