# Plan: Rollout order for the member ID, reactivation date, and board report v2 plans

**Date:** December 20, 2026  
**Status:** Complete — December 20, 2026. Phases 0–3 are done. The board report is tracked in `2026-12-20-board-summary-report-v2.md`.

Covers, in order:

1. `2026-12-19-inactive-member-id-release.md`: complete. Code deployed (`fc35367`), held IDs released, Jose Perez cleanup done.
2. `2026-12-20-reactivation-date-backfill.md`: complete. Release A deployed, 53 join dates restored in production.
3. `2026-12-20-board-summary-report-v2.md`: remaining work. Build the report from current member fields. No production data change.

## Ground rules

- **Render deploys `main`.** The build runs `pip install -r requirements.txt`, `collectstatic`, then `migrate`. The old code keeps serving during the build. A new nullable column is safe for the old code.
- **Never edit `.env` to point at production.** For a single command against production, set the variable for that command only. `settings.py` calls `load_dotenv()` without override, so the shell value wins:

  ```bash
  DATABASE_URL="$DATABASE_URL_PROD" uv run python manage.py <command>
  ```

  Load `.env` into the shell first (`set -a; source .env; set +a`) so `$DATABASE_URL_PROD` is set.
- **Local commands that read production use your local code.** `backup_database --db-type prod` and `sync_prod_to_dev` run `dumpdata` from your checkout. If your checkout has a migration production does not have yet, both fail with "column does not exist". Before a deploy that adds a migration, take the production backup from `main`, or with the web app's Reports → Backup to JSON, which runs the deployed code.
- **There is no supported production restore.** `restore_dev_from_backup` refuses production. Each production data change needs its own rollback: a dry run first, and a revert where possible.
- **Production backups:** `uv run python manage.py backup_database --db-type prod` saves to `backups/prod/`. Take one before and after each production change.
- **Dev refresh:** `uv run python manage.py sync_prod_to_dev`. The dev schema must match the code first: run `uv run python manage.py migrate` on dev before syncing.
- **Tests before every merge:** `uv run pytest`, and `ruff check` and `ruff format` on the changed files.

## Phase 0 — Confirm the starting point

Complete.

## Phase 1 — Member ID cleanup (December 19 plan)

Complete. Nothing to do.

## Phase 2 — Release A: reactivation date field and paths

Complete. Deployed December 20, 2026 (PR #2).

## Phase 3 — Release B: backfill join and reactivation dates

Complete. Applied in production December 20, 2026: 53 updated, 0 skipped, 0 not found.

## Phase 4 — Board report v2

The sequenced production work is done. Build the report from `2026-12-20-board-summary-report-v2.md`. That plan uses current `status` and `Member.expiration_date`. It does not need a payment-expiration backfill.

## Summary

| Phase | Code deploy | Production data change | Backups | Dev sync after |
|---|---|---|---|---|
| 0 | No | No | 1 | Yes |
| 1 | Done | Done | — | — |
| 2 | Yes, with migration | Schema only | Before, from `main`, and after | Yes |
| 3 | Optional, merge for the record | 53 members' dates | Before and after | Yes |
| 4 | Report code only | None | None | Before the hand check |
