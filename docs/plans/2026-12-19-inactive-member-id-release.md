# Plan: Release member IDs when a member is inactive

**Date:** December 19, 2026  
**Status:** Code deployed (`fc35367`). Held IDs 125, 183, and 350 released in production. Jose Perez cleanup done. Complete.  
**Priority:** High

## Goal

An inactive or deceased member must not keep `member_id`. The old number stays in `preferred_member_id` for reactivation. Any stored `member_id` counts as taken, matching the database unique constraint.

This plan also records the December 19, 2026 production incident, why it did not show up during the first year of use, the code changes, and the one-time data cleanup.

## What happened

On December 19, 2026, a new member, Jose Perez, was entered with member ID **125**. The add-member form requires an ID, so the clerk did enter one.

The save did this:

1. Inserted the member row with no `member_id` yet.
2. Tried to assign 125.
3. Hit the database unique constraint, because inactive **Jeff Jones** still has `member_id = 125`.
4. Never created the payment.
5. Left an active Jose Perez with no ID and no payment.

A retry created a second Jose Perez. Editing either record and typing 125 returned a 500, because the edit check only looks at **active** members, then the database unique constraint failed. A different unused number saved.

The database rule is: `member_id` is unique across **all** members. The app rule is: only **active** members hold a number. Those two rules disagree whenever an inactive member still has a `member_id`.

### Production snapshot, December 19, 2026

Inactive members still holding a number:

| Member | Status | Held number | Last updated (UTC) | `date_inactivated` |
|---|---|---|---|---|
| Jeff Jones | inactive | 125 | 2026-09-01 14:43:08 | empty |
| Doug Lucken | inactive | 350 | 2026-09-03 13:53:29 | empty |
| Diana Barraza | inactive | 183 | 2026-11-03 15:40:04 | empty |

No deceased member currently holds a number. 891 members are inactive. Only these 3 still have `member_id`.

Jose Perez records:

| UUID | Created (UTC) | Member ID | Payments |
|---|---|---|---|
| `bdfb6a1c-97b2-4650-a843-e584935eeb72` | 2026-12-19 14:26:58 | none | 0 |
| `1eee5226-37ff-47d5-b046-dfe46791fa07` | 2026-12-19 15:03:52 | 130 | 0 |

The reports deactivate path already does the right thing: copy `member_id` to `preferred_member_id`, clear `member_id`, set status inactive, set `date_inactivated`.

Other paths do not:

- Django admin **Mark selected members as inactive** only updates status and `date_inactivated`.
- Django admin **Mark selected members as deceased** has the same gap.
- The admin change form can set status to inactive and leave `member_id` filled. That save does not set `date_inactivated` unless someone fills it in.

The three leftover records match an admin change-form save: status inactive, `member_id` still set, `date_inactivated` empty. Admin bulk **Mark inactive** would have set `date_inactivated`. The reports deactivate path would have cleared `member_id` and set `date_inactivated`.

Availability checks also ignore leftover numbers. Suggested IDs, add-member validation, edit validation, and reactivation all treat a number as free if no **active** member has it.

On December 19, suggested IDs started: 63, 91, **125**, 131, 135, ... **183** was also in the first 20. **350** was not in the first 20.

## Why this has not happened in the past year

The app has been in production since the December 6, 2025 data load. The leftover-ID collision needed three things at once: an inactive member still holding a number, the app treating that number as free, and a clerk assigning that exact number. Those three things lined up on December 19.

### 1. The December 2025 import released inactive numbers

The import writes inactive members with `member_id = None` and stores the old number in `preferred_member_id`. After that load, historical inactive members were not holding badge numbers.

At import, 125 belonged to **active** Jeff Jones, 183 belonged to **active** Tasha Applegate, and 350 belonged to **active** Doug Lucken. Those numbers were legitimately taken.

### 2. The normal deactivate report releases the number

The staff path used for expired members is Reports → Deactivate Expired Members. That path calls `Member.deactivate()`, which clears `member_id`.

On September 1, 2026, 13 members were deactivated in one batch around 14:43:56–14:43:58 UTC. All 13 have `member_id` cleared, preferred ID saved, and `date_inactivated = 2026-09-01`. That is the reports path working as designed.

726 inactive members currently have `date_inactivated` set. The common deactivation path has been releasing numbers.

### 3. The leftover numbers appeared only recently

The three stuck records were last updated in September and November 2026, not throughout the year:

- Jeff Jones, September 1, 2026, 48 seconds **before** the reports deactivate batch. He was expired past 90 days, but he was not in that batch. His record stayed inactive with 125 still stored and `date_inactivated` empty.
- Doug Lucken, September 3, 2026. Expiration was July 31, 2026, so he was only about 34 days expired and would not have been eligible for the 90-day deactivate report. He was marked inactive outside that report and kept 350.
- Diana Barraza, November 3, 2026. Expiration was June 30, 2026, so she was eligible for the deactivate report, but her record has the same admin-style shape: inactive, 183 still stored, `date_inactivated` empty.

Until those dates, 125, 183, and 350 were either held by active members or already released. There was no leftover number for a new member to collide with.

Admin **Mark inactive** has existed since December 6, 2025, and it also fails to release the number. Production currently has **zero** inactive members who both hold a number and have `date_inactivated` set. So that bulk admin action is not what left these three records. The records match individual admin status edits.

### 4. The bug only fires when someone assigns that exact leftover number

Add Member defaults to the next suggested ID. On December 19 that default was 63, not 125.

From September 1 through December 17, new active members were given other numbers: 13, 11, 77, 92, 103, 9, 69, 21, 54, 111, 59, 81, 82, 133, 36, 85, 93, 89, 51, 94. None of those is 125, 183, or 350.

125 was sitting in Quick Select as a free-looking number. The collision waited until a clerk assigned 125 to Jose Perez.

So this is a latent bug, not a year-long stream of failures. The common paths released IDs. Three later admin-style status changes left three numbers stuck. The first reuse of one of those numbers was December 19.

## Proposed code changes

Lean change set. About 8 files, roughly 150–220 lines including tests. No code changes until this plan is approved.

1. **`members/models.py`** (~20 lines)  
   On save, if status is not `active` and `member_id` is set, copy it to `preferred_member_id` when preferred is empty, then clear `member_id`. Update `is_member_id_available()`, `get_next_available_id()`, and `get_active_member_ids()` so any stored `member_id` is taken.

2. **`members/admin.py`** (~15 lines)  
   Make inactive / deceased call the same release logic. Do not use `queryset.update()` for those actions, because `update()` skips `save()`.

3. **`members/services.py`** (~8 lines)  
   Suggested IDs and edit uniqueness: a number is taken if any member currently stores it.

4. **`members/views/members.py`** (~8 lines)  
   Add-member and reactivation uniqueness: same rule, any stored `member_id`.

5. **`members/views/search.py`** (~3 lines)  
   Available-ID count uses the same taken-ID set.

6. **New command** `members/management/commands/release_inactive_member_ids.py` (~50 lines)  
   Dry-run by default. `--apply` releases numbers on inactive and deceased members that still hold one. Keep `preferred_member_id`. Do not change status or payments.

7. **Tests** (~80–120 lines)  
   Cover deactivate, admin inactive/deceased, admin form save, leftover inactive ID blocking add/edit, and the release command dry-run vs apply.

Related incident fixes, if approved in the same pass:

- Wrap new-member create + ID + payment in one transaction, and assign the ID in the first insert, so a failed save cannot leave a member with no ID and no payment.
- Catch the unique-constraint error on edit and show “already in use” instead of a 500.

## Plan to release numbers currently held

This is a data step, separate from the code deploy. Re-query production immediately before applying, in case the list changed.

1. Deploy the code first, so a later admin status change cannot put a number back on an inactive member.
2. Run the command in dry-run against production and confirm the list. Expected from December 19: 125 Jeff Jones, 183 Diana Barraza, 350 Doug Lucken.
3. Confirm none of those numbers is also held by an active member. On December 19 none were.
4. Run with `--apply`. For each row: keep or set `preferred_member_id` to the old number, set `member_id` to empty.
5. Verify: no inactive or deceased member still has `member_id`; 125, 183, and 350 appear as available; Jeff Jones still shows preferred 125.
6. After that, Jose Perez can be given 125 if that is still the intended badge. The duplicate Jose Perez record and the missing payment still need a separate cleanup decision.

Do not run the production update until that step is approved.

## Out of scope unless requested

- Cleaning up the two Jose Perez records and adding the missing payment
- Admin **Mark active**, which can currently set status active without assigning a number
- Changing the documented recycling rule that inactive numbers may be reused, once those numbers are actually released

## Approval

- [x] Code: release `member_id` whenever status is not active
- [x] Code: treat any stored `member_id` as taken
- [x] Code: related create/edit hardening
- [x] Data: dry-run release of currently held inactive IDs
- [x] Data: apply release on production
- [x] Data: Jose Perez duplicate / payment cleanup
