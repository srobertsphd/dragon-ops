# Plan: Keep the original join date and record the reactivation date

**Date:** December 20, 2026  
**Status:** Planned — no code written  
**Priority:** Medium (blocks accurate "new" and "returning" counts in the board report v2 plan)

## Goal

1. `date_joined` always means the date the person **first** joined the club.
2. A new field, `date_reactivated`, holds the date of the **most recent** reactivation.
3. Restore the original `date_joined` for the 53 members whose date was overwritten by reactivation.

## Problem

The **Reactivate Member** flow sets `date_joined` to today:

- `members/views/members.py` line 282 fills the reactivation form with today's date.
- `members/views/members.py` line 807 saves `member.date_joined = date.today()`.

Recording a payment for an inactive member (`PaymentService.process_payment`) reactivates the member without changing `date_joined` and without saving any reactivation date.

So a returning member either looks brand new or looks like they never left, and nothing records when they came back.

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
- `Member.reactivate()` sets `date_reactivated` to today.

### 2. Reactivation paths

| Path | Change |
|---|---|
| Reactivate Member form (`views/members.py` around lines 282 and 807) | Fill the form with the member's existing `date_joined`. On save, keep `date_joined` and set `date_reactivated` to today. |
| `PaymentService.process_payment` when the member was inactive | Set `date_reactivated` to the payment date |
| Member detail page | Show "Reactivated: <date>" when it is set |

### 3. One-time backfill command

`python manage.py backfill_reactivation_dates`, which defaults to a dry run. `--apply` writes the changes.

The command does not read the backup or import files on the server. They are only on the local machine.

1. **Locally, read-only:** build `data/reactivation_backfill.csv` with the columns `member_uuid`, `original_date_joined`, `date_reactivated`, `source`.
   - Take `original_date_joined` from the earliest production backup with a date before December 6, 2025. If there is none, use the import file.
   - `date_reactivated` is the current `date_joined`.
2. **The command:** reads the CSV and, for each `member_uuid`:
   - Skips the row and reports it if the current `date_joined` no longer equals the CSV's `date_reactivated`, meaning someone changed it since.
   - Otherwise sets `date_reactivated`, then restores `date_joined`.
   - Prints counts: updated, skipped, not found.
3. Run the dry run against production, review the output, then run with `--apply`. Back up production first.

### 4. Places that treat `date_joined` as "recently added"

These include reactivated members today only because their join date was overwritten. After the fix, each needs a decision:

| Place | Current behavior | Question |
|---|---|---|
| Search "recent" filter (`views/search.py`) | Includes reactivated members | Also match on `date_reactivated`? Recommended: yes. |
| Badges report | Returning members get a new badge | Should returning members get badges? If yes, include `date_reactivated` in the range, and Since shows the original join date. |
| New member export | Includes returning members | Keep only true new members? |

## Files

| File | Change | Estimated lines |
|---|---|---|
| `members/models.py` | New field, `reactivate()` sets it | ~3 |
| `members/migrations/0006_member_date_reactivated.py` | Generated | ~15 |
| `members/views/members.py` | Keep `date_joined`, set `date_reactivated` | ~4 |
| `members/services.py` | Set `date_reactivated` on reactivating payment | ~1 |
| `members/templates/members/member_detail.html` | Show reactivated date | ~4 |
| `members/management/commands/backfill_reactivation_dates.py` | One-time command | ~50 |
| `views/search.py`, badges, new member export | Depends on the decisions above | ~5 |
| Tests | Reactivation keeps `date_joined`, payment reactivation sets the date, backfill dry run and apply, skip on mismatch | ~80 |

## Steps

1. Field, migration, and reactivation path changes, with tests. Deploy this first so no more join dates are overwritten.
2. Build the backfill CSV locally from backups and the import files. Review it by hand.
3. Write and test the backfill command.
4. Back up production, run a dry run, run with `--apply`, then confirm that no imported member has `date_joined` on or after December 6, 2025 unless they were created later.
5. Decide on search, badges, and new member export, then update them.
6. Update the board report v2 plan: "new members" uses `date_joined`, and "returning members" uses `date_reactivated` from now on, plus payment gaps for earlier periods.

## Out of scope

- A full status history table, which would record every join, inactivation, reactivation, and death. Add one only if the board needs more than the most recent reactivation.
- Restoring `date_inactivated`, which reactivation also clears.
