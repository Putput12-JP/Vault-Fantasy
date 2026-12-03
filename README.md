# Play of the Day data

Public picks and results for the Scriptable widget and the dashboard. This branch holds only these files. It is not the site.

- `current.json`: today's leading candidates, or the locked picks after 5:00 PM CT
- `ledger.jsonl`: every locked pick. Rows with `backfill` true were rebuilt from 5 PM snapshots and are not live evidence
- `graded.jsonl`: results at the locked price, 1 unit risked
- `dashboard_data.json`: records used by the dashboard
- `widget.json`: the small feed the Scriptable widget reads

Written by play-of-day/publish.sh. Do not commit here by hand. Free public data only.
