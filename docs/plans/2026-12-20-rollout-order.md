# Plan: Rollout order for the member ID, reactivation date, and board report v2 plans

**Date:** December 20, 2026  
**Status:** Phases 0–3 complete (December 20, 2026). Phase 4 (board report v2) not started.

Covers, in order:

1. `2026-12-19-inactive-member-id-release.md`: complete. Code deployed (`fc35367`), held IDs released, Jose Perez cleanup done.
2. `2026-12-20-reactivation-date-backfill.md`: complete. Release A deployed, 53 join dates restored in production.
3. `2026-12-20-board-summary-report-v2.md`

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

1. Confirm Render is serving `fc35367` (member ID release), on the Render dashboard or by checking that inactive members show no member ID.
2. `git checkout main && git pull`.
3. Production backup: `uv run python manage.py backup_database --db-type prod`.
4. Refresh dev: `uv run python manage.py migrate`, then `uv run python manage.py sync_prod_to_dev`.

## Phase 1 — Member ID cleanup (December 19 plan)

Complete. Nothing to do.

## Phase 2 — Release A: reactivation date field and paths

Complete. Deployed December 20, 2026 (PR #2).

Reactivation plan step 1. This stops further join dates being overwritten.

**Dev**

1. `git checkout -b reactivation-date main`.
2. Production backup now, while the checkout still matches production. After the migration exists locally, local backups of production fail until the deploy.
3. Code: field, migration `0006_member_date_reactivated`, Reactivate form keeps `date_joined`, admin Mark active calls `reactivate()`, Add Payment refuses inactive members, `bulk_restore.py`, `csv_backup.py`, member detail row, Edit Member field, admin fieldset, badges include reactivated members, search recent filter includes reactivated members, tests.
4. `uv run python manage.py migrate` on dev. Run `uv run pytest`.
5. Check by hand on dev:
   - Reactivate an inactive member. Date Joined stays the same and Last Reactivated shows today.
   - Edit that member's Last Reactivated date. A future date and a date before Date Joined are both rejected.
   - Open `/payments/add/?member=<inactive uuid>`. It is refused.
   - Use admin Mark active on an inactive member. They get a member ID and a reactivation date.
   - Download the CSV backup ZIP. `members.csv` has `date_reactivated`.
   - Print Badges for a range covering today. The member reactivated above is listed, with their original join date as Since.
   - Search with the 30-day filter. The member reactivated above is listed, showing both Joined and Reactivated.
6. Restore check on dev: `uv run python manage.py restore_dev_from_backup` with the newest pre-migration production backup. It loads without the new key.

**Production**

7. Merge to `main` and push. Render builds and migrates.
8. Smoke test production. Open a member page. Open the edit page for a member without a reactivation date: no Last Reactivated field. Download Reports → Backup to JSON and Reports → CSV Backup.
9. Production backup from the updated `main` checkout. This is the first backup with the new column.
10. `uv run python manage.py sync_prod_to_dev`. Confirm the sync runs and dev members have the column, empty for now.
11. Update `DATABASE_SYNC_GUIDE.md` with the deploy, migrate, then sync order (reactivation plan step 2).

## Phase 3 — Release B: backfill join and reactivation dates

Complete. Applied in production December 20, 2026: 53 updated, 0 skipped, 0 not found.

Reactivation plan steps 3 and 4. The command runs locally, so it does not need to be deployed before it runs. Merge it so the code is kept.

**Build the CSV, local and read-only**

1. Build `data/reactivation_backfill.csv` from `backups/prod/*.json` dated before December 6, 2025, then from the import files. It holds 53 rows and no names.
2. Review it by hand. Check the 3 import-only matches, which were matched by name, most carefully.

**Dev**

3. `uv run python manage.py sync_prod_to_dev` so dev matches production today.
4. `uv run python manage.py backfill_reactivation_dates`, a dry run. Expect 53 to update, 0 skipped, 0 not found, unless staff edited one since.
5. Run it with `--apply`. Verify on dev:
   - No member created on the import day, December 6, 2025, has `date_joined` on or after that date.
   - The milestone export shows the restored anniversary month and year for a few of the 53.
6. Run `--revert --apply` on dev and check the dates are back as they were. Then `--apply` again.

**Production**

7. Production backup.
8. `DATABASE_URL="$DATABASE_URL_PROD" uv run python manage.py backfill_reactivation_dates` as a dry run. Compare the output with the dev run.
9. Get approval, then run it again with `--apply`.
10. Verify with the same checks as dev, then take a production backup and run `sync_prod_to_dev`.
11. Tell staff that anniversary dates for 53 returning members now show their original join date.
12. Keep `data/reactivation_backfill.csv` and the before and after backups. The CSV is what `--revert` uses.

## Phase 4 — Board report v2

**Can start any time:** step 1, the month picker. It does not use join or reactivation dates. It can ship before Phase 2 or alongside any phase.

**Needs Phase 3 finished first:** steps 2–6.

1. Count production payments with no `new_expiration_date`:

   ```bash
   DATABASE_URL="$DATABASE_URL_PROD" uv run python manage.py shell -c "from members.models import Payment; print(Payment.objects.filter(new_expiration_date__isnull=True).count())"
   ```

   If the count is not zero: production backup, then `backfill_payment_expiration` with the same dev-then-production routine as Phase 3.
2. Build steps 2–5 on a branch, testing on synced dev data.
3. Step 6: compare the November 2026, all of 2026, and 36-month reports on dev with the Recent Payments report.
4. Merge, push, then generate the same reports in production and compare.

## Summary

| Phase | Code deploy | Production data change | Backups | Dev sync after |
|---|---|---|---|---|
| 0 | No | No | 1 | Yes |
| 1 | Done | Done | — | — |
| 2 | Yes, with migration | Schema only | Before, from `main`, and after | Yes |
| 3 | Optional, merge for the record | 53 members' dates | Before and after | Yes |
| 4 | Yes, month picker first | Maybe payment expiration backfill | Before any data change | Yes |
