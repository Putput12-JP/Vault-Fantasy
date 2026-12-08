# Phase 3b: making the track record admin-only for real

Status: DECIDED 2026-12-08, owner chose option A (keep the UI hide). No lockdown work planned.
The track record stays hidden in the UI, not secured: the files and their git history remain
readable in the public repo. Option B was started (PR 659) and reverted. Revisit if that changes.

## What is true today

- Phase 3a hides the track record in the UI. That is a courtesy, not security.
- **The GitHub repo `Putput12-JP/Vault-Fantasy` is PUBLIC.** The record files are committed in it
  (`data/bet_results.json`, `data/best_bets_record.json`, `data/model_scoreboard.json`,
  `data/exchange_edge_record.json`, `nba/data/track.json`) and the pages also fetch more of them from
  public `raw.githubusercontent.com` data branches (`sharp-data`, `pm-cards-live`, `pm-holders-data`,
  `nba-data`, ...). Anyone can read them on GitHub today, whatever the site shows.
- **Git history is public too.** Even if we move the files, every past version stays readable. We
  cannot take back what has already been published.

So a site-level lock cannot protect the record while the data lives in the public repo.

## Who reads what (shared files make a clean split hard)

| File | Admin-only pages | Pages everyone uses |
|---|---|---|
| `data/bet_results.json` | record.html | index.html (Football) |
| `data/best_bets_record.json` | | index.html (Football) |
| `data/model_scoreboard.json` | | Sharp Money (several pages), Game Breakdowns |
| `data/exchange_edge_record.json` | | Sharp Money edge board, charts |
| `nba/data/track.json` | NBA Track Record | NBA pages, Steam Chaser |
| `topreads_record.json`, `cards_record.json` | | Sharp Money cards and Top Reads |

Most of these files feed normal product pages as well as the record pages, so "admin only" would
remove features from everyone unless each file is split into a public summary and a private detail.

## Options

**A. Keep it as is (UI hide only).** No work. Honest label: hidden, not secured. The record stays
readable by anyone who finds the GitHub files.

**B. Forward-only private store.** New record detail goes to a private Cloud Storage bucket. A Cloud
Function (`getRecord`) checks the admin claim and returns it. The nightly workflows upload to the
bucket instead of committing. Public pages get a small public summary file. Needs: a service account
for GitHub Actions (key or workload identity), edits to about 10 workflows and about 15 scripts, a
split of each shared file, and a one-time decision on history. History stays public.

**C. Private repo.** Move the repo to private and serve the site from Firebase Hosting or Cloudflare
(GitHub Pages on a private repo needs a paid plan, and the site fetches the data branches straight
from raw.githubusercontent.com, which stops working for a private repo). Strongest, biggest change:
hosting, every data fetch, the workflows, the custom domain.

## Recommendation

B, scoped to the files only the admin pages read (`nba/data/track.json` record parts, `record.html`
data, ledgers). Leave files that power public product pages as public summaries. Be explicit in the
product that history before the cutover is public.

## Decisions needed from the owner

1. A, B or C?
2. For B or C: OK to create a Google Cloud service account for GitHub Actions and add its key as a
   GitHub secret (the owner has to do the secret step)?
3. Is the already-public history acceptable, or must it be rewritten (force-push, breaks open PRs)?
