# Minutes record: rows that left the pool overnight were never nulled

Written 2026-11-30 (Central). Found by the live audit of 2026-10-20 to 2026-11-29 ("about 47 rows disappeared silently"), explained and fixed here.

## Cause
The recorder keeps each source's last state per ET day folder. A new day starts with an empty state, so a row that was live at the end of one day and is **gone at the next day's first poll** is never compared with yesterday's value and never gets a null. The Minutes record then reads its last non-null projection as a "did not play" row with a stale projection.
Checked on the nba-data branch copy: 46 player-games in 2026-10-20 to 2026-11-29 (players ruled out or removed overnight before a game on the next day), found by looking for rows present at the end of day D, absent from day D+1's first poll (a full dump, because the state is empty) and with the game not yet tipped.

## Fix
- **Writer** (`snapshot.py`, `Day.seed_from_previous`, called in the minutes stage): when today has no minutes file yet, yesterday's final state is carried in, so a row that left overnight is written as a null at today's first poll. Unchanged rows are not re-logged on the new day (readers merge the day folders, as `load_src` does). Applies from the first day folder after the merge.
- **Reader, history** (`ledger.py`, `silent_drops`): for day folders before `SEED_FROM` (2026-12-01), the same case is detected from the folders and counted as `dropped`, not as a did-not-play row. Days written before this are re-recorded once (a `silent` key marks a day as done), so history restates itself on the next settle.
- `scripts/check_silent_drops.py`: eight checks on synthetic day folders (writer seeds and nulls, no re-log of unchanged rows, no second seed, reader finds only the missing row and ignores a game that already tipped).

## Old and new numbers (local copy of the nba-data branch, all tip days 2026-10-20 to 2026-11-29)
| | Before | After |
|---|---|---|
| Rows counted as did-not-play | 1,594 | 1,548 |
| Rows counted as dropped before tip | 1,050 | 1,096 (46 of them overnight drops) |
| GP did-not-play rows | 909 | 874 |
| Players who played, scored | 7,638 | 7,638 (unchanged) |
On the 39 regular-season days in the live `track.json`: did-not-play 1,195 to 1,149, dropped 1,049 to 1,095.
Records that improve and need close monitoring: none; this removes 46 wrongly counted rows from a diagnostic count, it does not touch any accuracy number on players who played.
