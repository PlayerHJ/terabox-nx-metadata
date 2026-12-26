# TeraBox NX game metadata

Compact public DLC title-ID/name metadata for TeraBox NX. Names prefer Korean, then English, then Japanese, then another available source name. Untranslated Japanese text in a Korean-region record does not displace an available English name. Unnamed records stay unnamed. This is metadata only, without games, download links, tickets, keys, account information, or app user telemetry.

The [TitleDB source](https://github.com/borntohonk/titledb) is pinned to a single revision. Each regional file is discovered from that tree, preferring Zstandard and accepting the older plain JSON format. The builder verifies blob size and ID before bounded decompression. Unsupported or corrupt input keeps the last verified feed. A missing source is checked again next UTC hour or on a manual run. Temporary network errors retain the shorter retry schedule. The Switch continues to read the same compact gzip feeds. The source MIT license is retained in LICENSE.

`data/dlc-names.json.gz` preserves the original five-field schema 1 name-only feed for the distributed app. `data/game-metadata.json.gz` adds `dates`, `releases`, and `games` to schema 1. New apps receive this one combined feed instead of downloading both feeds and keep it in RAM. The combined gzip is bounded to 1 MiB and the decoded JSON to 4 MiB. The unreleased 1.4.15 date-only format has been replaced in place at the owner's request; there is no additional date-only file or endpoint.

`dates` maps exact title IDs to `[numeric version, YYYYMMDD]`. These are **earliest observed dates in the source database**, not guaranteed official release dates. Standard update histories stored under a base ID are mapped only to that base's update ID, and only for the exact latest version in the same source revision. A missing version date stays absent; an older date is never attached to a newer version.

`releases` contains the DLC's own product release date, where supplied. Apps label this separately as a release date for version 0 only. It is not the date of a later DLC update, and never comes from the base game's release date. Unknown dates are omitted. No individual installed title IDs are sent to the metadata server.

`games` maps application title IDs to their own product release date (`YYYYMMDD`). A valid Korean-region date is preferred, then English, Japanese, and default source data from the same upstream commit. When multiple regional records share an ID, the canonical product's NSU ID is preferred within that region. Records without an ID are linked only through an exact canonical NSU ID. Patches, DLC, similarly named games, and version observation dates never supply a missing game's release date. Dates are shown as supplied by the source, including scheduled future releases; unavailable dates are omitted.

## Compact Switch catalog

Game icons are matched by exact title ID against the Korean, US English, UK English, Japanese, Hong Kong Chinese, and worldwide TitleDB catalogs, in that order. The catalog includes Nintendo `iconUrl` entries only. Missing images use the application's generic icon. The worldwide index also supplies edition regions and product identities. An additional ID in a bundle gets a separate card only when it has retail product metadata or represents a release of its own.

[shop-catalog.jsonl.gz](data/shop-catalog.jsonl.gz) contains the catalog title IDs, Korean-first text with English fallback, genres, image URLs, release metadata, offer statistics, and exact TitleDB versions for listed games. It uses data from [TitleDB](https://github.com/borntohonk/titledb), [the Switch catalog](https://github.com/Langegen/switch-game-collection), and [its statistics](https://github.com/Langegen/switch-games). Each input repository is read at a pinned revision. The file contains no image binaries or download links.

## Game ratings and completion times

The separate `data/shop-metrics.json.gz` feed combines [IGDB](https://www.igdb.com/) user ratings and average completion times with Nintendo Switch application IDs. GitHub Actions checks at minute 3 of every hour and retries at minutes 13, 23, 33, 43, and 53 until that hour has a successful refresh. `data/shop-metrics-status.json` records the last successful UTC hour and the feed hash. The job uses the `IGDB_CLIENT_ID` and `IGDB_CLIENT_SECRET` repository secrets. It matches Nintendo product identifiers first and uses exact localized names with Switch release evidence when product identifiers have no match. It omits ambiguous matches and retains the last published feed when a refresh fails. The hourly relay also dispatches this job. Each feed has its own successful-hour guard.

The existing hourly workflow also checks this catalog. [shop-refresh-status.json](data/shop-refresh-status.json) records the check time, source revisions, size, and hash. Identical content keeps the same bytes. Failed refreshes keep the previous catalog and can retry within the same hour. The original DLC endpoints keep their existing format and independent status.

## Automatic refresh

GitHub Actions aims for one successful upstream check per UTC hour. **Hourly metadata relay** requests both guarded refreshes, then checks for missed or failed runs at ten-minute intervals on a GitHub-hosted runner until minute **03** of the next UTC hour and explicitly starts its successor. This continues across hours even when GitHub omits cron events. One relay runs at a time, with a 75-minute job limit. It uses the repository's temporary token with Actions write permission to dispatch only these metadata workflows.

The existing recovery wake-ups at **03, 13, 23, 33, 43, and 53** and a relay recovery schedule at **07** remain as backups. Every refresh also restarts the relay if none is active or queued. A disabled relay workflow is respected. Duplicate scheduled or relay checks in an already successful UTC hour are skipped; ordinary manual runs always check immediately. Each refresh reads the latest `main` after acquiring the shared concurrency lock. Missing output files are rebuilt even within an already checked hour. Transient failures get three attempts, and a failed check preserves the previous valid feed pair and remains eligible for retry.

**Last check:** [refresh-status.json](data/refresh-status.json) records the last attempt, last successful check, source revision, result, and Actions run link. It is updated even when upstream names have not changed. `changed` and `metadata_changed` separately report changes to the name-only and combined feeds. The Actions summary also shows the actual last successful check. The modification time of either gzip indicates a content change, not the last check.

GitHub schedules and hosted runners can still be delayed or unavailable. The relay reduces dependence on cron delivery and cannot guarantee an exact start or success time during a platform outage. Standard hosted runners for public repositories are free under GitHub's current billing policy. One hosted relay normally waits between hourly checks. The owner PC and Switch do not need to stay on. To stop all automatic checks, disable all three workflows in Actions.

Older clients keep their original endpoint and name-only format. New clients use the combined endpoint for dates and names. Both files come from the same source commit. If source data has not changed, neither gzip is rewritten; only the check status changes.

## Storage and diagnostics

The Actions summary compares compressed sizes with the previous successful check and reports decoded usage. Warnings start at 80% and 90% of the client budgets. Oversized, corrupt or mismatched files fail validation before publication. The status JSON records feed sizes, repository size when available and consecutive failures. The second consecutive failure raises an Actions error annotation. Inspect the latest successful UTC window for freshness.

One job shares upstream commit IDs between builders. API rate limits use the server retry time, with long waits deferred to a later check. Raw downloads do not receive the API token. Names and catalog updates share one commit. The ratings job publishes independently. The main branch contains a single verified snapshot. Each publisher reads the latest tree, changes only its own feed and status paths, verifies all four file digests and replaces the branch with a parentless commit. The push requires the exact remote commit seen during validation. Concurrent updates to other feeds are preserved. A conflict on the same feed or on the publishing code stops publication until a fresh run.

Clients should use the stable `main/data/` URLs. Commit IDs change on publication. For local development, start with a fresh shallow checkout and preserve local edits separately. The metadata repository has no historical rollback branch. A failed build keeps the previous valid files in the current snapshot. Check times and size comparisons refer to the previous successful state and the current Actions summary.

## Manual refresh

Open **Actions → Refresh DLC names → Run workflow**. A successful run publishes a new check timestamp, including when the name list is unchanged.

To regenerate locally, install Python 3.12+ and the official `zstd` CLI, then run:

```sh
python tools/build_game_metadata.py --output data/dlc-names.json.gz --metadata-output data/game-metadata.json.gz
```

To also record status and retry transient failures:

```sh
python tools/refresh_dlc_names.py --metadata-output data/game-metadata.json.gz
```

Do not grant this repository access to private files or add personal tokens. The repository-scoped temporary `GITHUB_TOKEN` commits public metadata and checks public GitHub API revisions and dispatches the metadata workflows. The relay's checkout does not persist Git credentials.
