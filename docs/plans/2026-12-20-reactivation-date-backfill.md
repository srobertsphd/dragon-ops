# Plan: Keep the original join date and record the reactivation date

**Date:** December 20, 2026  
**Status:** Complete — December 20, 2026. Release A deployed (PR #2). Release B applied in production: 53 members updated, 0 skipped, 0 not found.
**Priority:** Medium (blocks accurate "new" and "returning" counts in the board report v2 plan)

## Goal

1. `date_joined` always means the date the person **first** joined the club.
2. A new field, `date_reactivated`, holds the date of the **most recent** reactivation.
3. Restore the original `date_joined` for the 53 members whose date was overwritten by reactivation.
4. Show the last reactivation date on the member detail page, and let staff correct it in Edit Member, for members who have one.

## Problem

Three paths reactivate a member. None of them records a reactivation date.

| Path | What it does today |
|---|---|
| **Reactivate Member** form (`members/views/members.py`) | Line 283 fills Date Joined with today. Line 814 saves `member.date_joined = date.today()`, ignoring whatever was typed in the form. |
| **Add Payment** for an inactive member (`PaymentService.process_payment`, `members/services.py` line 195) | Sets the member active and clears `date_inactivated`. Leaves `date_joined` alone. The app has no link to it: the member page shows Add Payment only for active members. It is reachable only by a typed or bookmarked URL, or a payment form left open while the member was made inactive. |
| **Django admin** "Mark selected members as active" (`members/admin.py` line 136) | `queryset.update(status="active", date_inactivated=None)`. Skips `save()`. |

So a returning member either looks brand new or looks like they never left, and nothing records when they came back.

`Member.reactivate()` in `members/models.py` is never called by any of these paths.

## Production findings (read-only queries, December 20, 2026)

- 1,120 members were created on the import day, December 6, 2025.
- 53 imported members now have `date_joined` on or after December 6, 2025, so their join date was overwritten.
  - 38 were former members at import, in the old system's "Dead" file. 31 are active now and 7 lapsed again.
  - 15 were current at import, lapsed, and were reactivated.
- **Original dates are recoverable for all 53:**

| Source | Members |
|---|---|
| Production backups (`backups/prod/*.json`, January–April 2026) and the December 2025 import files both have it, and they agree | 41 |
| Production backups only, matched by `member_uuid` | 9 |
| Import files only (`data/2025_12_06/cleaned/`, matched by name) | 3 |
| Not found | 0 |

- **The reactivation date is the current `date_joined`.** For all 33 former members I could match by name, it falls within 7 days of their first payment after the import.
- Only the most recent reactivation can be recovered this way. An earlier return shows up only as a gap in payment history.

## Changes

### 1. Model and migration

- `Member.date_reactivated = models.DateField(null=True, blank=True)`
- Migration `members/migrations/0006_member_date_reactivated.py`.
- `Member.reactivate()` sets `date_reactivated` to today. It already restores the preferred member ID or assigns the next free one. Today nothing calls it. The admin action below will.

### 2. Reactivation paths

After this change, a member can be reactivated only through the Reactivate Member form or the Django admin action.

| Path | Change |
|---|---|
| Reactivate Member form, line 283 | Fill Date Joined with the member's existing `date_joined` |
| Reactivate Member form, line 814 | Keep `date_joined` from the form instead of today. Set `date_reactivated` to today. |
| Admin "Mark selected members as active" | Replace `queryset.update(...)` with a loop that calls `member.reactivate()` for inactive members only, and skips active and deceased members. Since the December 19 member ID fix, inactive members have no `member_id`, so the current `update()` leaves an active member with no ID. |
| Add Payment (`views/payments.py`, form step line 50 and confirm step line 137) | Refuse inactive members the same way deceased members are refused, with the message "Inactive members must be reactivated first." and a redirect to the member page, where Reactivate Member is shown |

`PaymentService.process_payment` keeps its inactive-to-active code. The Reactivate form calls it after saving the member as active (lines 823–824), so that code no longer runs from the app. It does not set `date_reactivated`.

### 3. Showing and editing the date

| Place | Change |
|---|---|
| Member detail page (`member_detail.html`, lines 162–177) | A "Last Reactivated" row after Date Joined, shown only when `date_reactivated` is set |
| Edit Member form (`edit_member.html`) | A "Last Reactivated" date field, shown only when `member.date_reactivated` is set |
| `edit_member_view` (`views/members.py` lines 111–200) | Read the field. Pass it back when the form is redisplayed after an error. |
| `MemberService.update_member` (`services.py`) | Update `date_reactivated` only when the field was posted, so members without one are never changed. Reject a date in the future or before `date_joined`. |
| Admin member page (`admin.py` line 108) | Add `date_reactivated` to the "Membership Status" fieldset |

Edit Member only works for active members (`views/members.py` line 88). For a member who was reactivated and then lapsed again, the date can only be corrected in Django admin.

### 4. Backup, restore, and sync

| File | Change |
|---|---|
| `members/bulk_restore.py` (member fields, lines 96–116) | Add `date_reactivated=_parse_date(f.get("date_reactivated"))`. Without this, `sync_prod_to_dev` and `restore_dev_from_backup` silently empty the field. Use `.get()` because backups made before this change don't have the key. |
| `members/reports/csv_backup.py` | Add `date_reactivated` to the members columns in `CSV_EXPORT_SCHEMA` and to the row writer, after `date_inactivated`. The schema page and schema download update with it. |
| `members/backup_utils.py` | No change. `dumpdata` picks up the new field. |
| `docs/DATABASE_SYNC_GUIDE.md` | Add the order below |

**Order after the migration ships:**

1. Deploy. Render runs `migrate` during the build.
2. Migrate the dev database. `flush` does not change table structure.
3. Only then run `sync_prod_to_dev`.

`sync_prod_to_dev` runs `dumpdata` from the local code against production. If the local code has the new field and production does not, the export fails because the column does not exist in production.

### 5. One-time backfill command

`python manage.py backfill_reactivation_dates`, which defaults to a dry run. `--apply` writes the changes.

The backup and import files are only on the local machine. `data/` and `backups/` are ignored by git, so they are never deployed. Run the command locally with `DATABASE_URL` pointed at production.

1. **Locally, read-only:** build `data/reactivation_backfill.csv` with the columns `member_uuid`, `original_date_joined`, `date_reactivated`, `source`. It holds no names.
   - Take `original_date_joined` from the earliest production backup with a date before December 6, 2025. If there is none, use the import file.
   - `date_reactivated` is the current `date_joined`.
2. **The command:** reads the CSV and, for each `member_uuid`:
   - Skips the row and reports it if the current `date_joined` no longer equals the CSV's `date_reactivated`, meaning someone changed it since.
   - Otherwise sets `date_reactivated`, then restores `date_joined`.
   - Prints counts: updated, skipped, not found.
   - `--revert --apply` undoes it from the same CSV: for rows where `date_joined` equals `original_date_joined`, set `date_joined` back to `date_reactivated` and clear `date_reactivated`. There is no supported way to restore a production backup (`restore_dev_from_backup` refuses production), so this is the rollback.
3. Back up production, run a dry run against production, review the output, then run with `--apply`.

### 6. Reports and exports

These use `date_joined` and need **no code change**. After the backfill they show the original join date for the 53 members:

- Milestone / anniversaries export (Jmonth and Jyear, `excel.py` lines 401–407)
- Newsletter / member message export
- Expires in two months export
- Current members page, Add Payment "Member since", search results

The current board summary (`board_summary.py`) does not use `date_joined`.

These treat `date_joined` as "recently added". They include returning members today only because the join date was overwritten.

**Decided: badges**

Badges include members who **joined** in the date range **and** members **reactivated** in the date range.

| File | Change |
|---|---|
| `views/reports.py` `_members_for_badges` (lines 585–591) | Match `date_joined` in range **or** `date_reactivated` in range, still active with a member ID. Order by last name, then first name. |
| `views/reports.py` (lines 621 and 630) | "No new members in that date range." becomes "No new or reactivated members in that date range." |
| `templates/members/reports/badges.html` (line 18) | "Name badges for active members who joined or were reactivated in the selected range." |
| `templates/members/reports/landing.html` (line 89) | "Print name badges for new and reactivated members on Avery L4787 sheets (80 × 50 mm, 10 per sheet)." |

The badge's Since date stays `date_joined`, so a returning member's badge shows their original join date.

**Decided: new member export**

No change. It keeps only members who joined in the range.

**Decided: search "recent" filter**

The 30, 180, and 365 day filters include members who joined **or** were reactivated in that period.

| File | Change |
|---|---|
| `views/search.py` (lines 44–48) | Match `date_joined` or `date_reactivated` on or after the cutoff. Order newest first by `Coalesce("date_reactivated", "date_joined")`. Edit Member already rejects a reactivation date before the join date, so this puts each member at their latest date. |
| `templates/members/search.html` (line 152) | After "Joined: <date>", show " • Reactivated: <date>" when set, so a member joined in 2010 is not a mystery in a 30-day list |

## Files

| File | Change | Estimated lines |
|---|---|---|
| `members/models.py` | New field, `reactivate()` sets it | ~2 |
| `members/migrations/0006_member_date_reactivated.py` | Generated | ~15 |
| `members/views/members.py` | Reactivation keeps `date_joined` and sets `date_reactivated`. Edit view reads the field. | ~10 |
| `members/services.py` | `update_member` handles the field | ~8 |
| `members/views/payments.py` | Refuse inactive members on Add Payment | ~4 |
| `members/admin.py` | Mark active calls `reactivate()`, fieldset | ~6 |
| `members/templates/members/member_detail.html` | Last Reactivated row | ~5 |
| `members/templates/members/edit_member.html` | Last Reactivated field | ~8 |
| `members/bulk_restore.py` | Restore the field | ~1 |
| `members/reports/csv_backup.py` | Schema column and row value | ~2 |
| `members/management/commands/backfill_reactivation_dates.py` | One-time command with `--revert` | ~60 |
| `docs/DATABASE_SYNC_GUIDE.md` | Deploy, migrate, sync order | ~10 |
| `members/views/reports.py`, `badges.html`, `landing.html` | Badges include reactivated members, wording | ~8 |
| `members/views/search.py`, `search.html` | Recent filter includes reactivated members | ~5 |
| Tests | See below | ~120 |

### Tests

- Update `tests/test_views.py` line 811, which asserts `date_joined == date.today()` after reactivation. It should assert the original date is kept and `date_reactivated` is today.
- Add Payment refuses an inactive member at both the form step and the confirm step, and creates no payment.
- Existing inactive-member payment tests are unaffected: `tests/test_payment_service.py` calls `process_payment` directly, and `tests/test_views.py` and `tests/test_duplicate_payment_warnings.py` use the Reactivate Member flow.
- Admin "Mark selected members as active" reactivates inactive members with a member ID and `date_reactivated`, and skips active and deceased members.
- Edit Member: field shown only when set, saves a valid date, rejects a future date or one before `date_joined`, and leaves the date alone when the field is not posted.
- `bulk_load_from_json` restores `date_reactivated`, and loads an older backup without the key.
- Badges: a member who joined in the range and a member reactivated in the range are both included. A member who did neither is excluded. A reactivated member's badge shows their original join date as Since. A member who both joined and was reactivated in the range appears once.
- Search recent filter: a member who joined in the period and a member reactivated in the period are both listed, once each, newest first. A member who did neither is not listed.
- CSV backup includes the column.
- Backfill: dry run writes nothing, apply updates, a mismatched row is skipped, revert undoes apply.

## Steps

The full order across dev and production, with backups and syncs, is in `2026-12-20-rollout-order.md`.

1. Release A: field, migration, both reactivation paths, the Add Payment block, `bulk_restore.py`, `csv_backup.py`, the member detail row, the Edit Member field, the admin changes, badges including reactivated members, and the search recent filter including reactivated members, with tests. This stops join dates being overwritten. Badges and search ship in the same release, so members reactivated after this deploy still show up in both.
2. Update `DATABASE_SYNC_GUIDE.md` with the order above.
3. Build the backfill CSV locally from backups and the import files. Review it by hand.
4. Release B: the backfill command. Test it on dev, then run it on production. Confirm that no member created on the import day, December 6, 2025, has `date_joined` on or after that date.
5. Board report v2: see that plan's "Reactivation date" section.

## Out of scope

- A full status history table, which would record every join, inactivation, reactivation, and death. Add one only if the board needs more than the most recent reactivation.
- Restoring `date_inactivated`, which reactivation also clears.
- Updating `date_reactivated` when someone edits the date of the payment that reactivated the member.
- Editing the date for inactive members in the app. Use Django admin.
