# Plan: Merge confirmed duplicate member records

**Date:** December 26, 2026  
**Status:** Planned. Confirmed. No code written. No records changed.  
**Priority:** High

## Goal

Merge the 26 confirmed duplicate groups into one record each, leave the 5 confirmed household groups separate, and keep a rollback path because production has no supported restore.

The human-readable record of the data changes is `data/duplicate_merge_summary_2026-12-26.md`. That file is gitignored with the rest of `data/`. This plan is the tracked copy of the work.

## Confirmed decisions

All 31 groups on the December 26 review canvas are confirmed. Notes on top of the canvas suggestions:

1. Jim Gleeson phone is `(408) 912-0102`.
2. Jessica last name is Jarred.
3. Louis Vidal Jr. stays inactive. Fold in Louie Vidal (`884cb474-02da-42ae-83c8-6e9404789056`). Ignore Louie’s email and postal address. Include join date May 1, 2022. Inactivation is Jul 14, 2026. Mar 7, 2026 is Louis Vidal’s join and payment date, not an inactivation date.
4. Katie Williams keeps inactivation Jun 16, 2026 and reactivation Feb 26, 2026. Mar 15, 2025 is Katryna’s payment date; that payment moves onto Katie.
5. Patty Huges uses `1432 West San Carlos St.#508`.
6. Tiffany last name is Vargas. Address is `1644 S. King Rd, San Jose 95122`.
7. Will Wall also folds in William Wall (`4bf2954b-52ab-4404-8b15-934fc87c5c90`). Keep the active #54 contact info unless a field is blank.
8. Inactive merges take the latest `date_inactivated` in the group.

Leave separate:

- Juan and Judy Gonzalez
- Bill and Steven Greenwalt
- Daniel Martinez and Melinda Hinojasa
- J.R and Olga Ramirez
- Mario Fausto and Virginia Gonzalez

The 53 restored join dates stay as they are, except Mark Anthony Medina. His restored date is Jul 17, 2024. The confirmed merge uses Jun 15, 2022 from Mark Mendia. Lisa Romero, Tiffany Vargas, and Katie Williams already have the oldest join date in their groups, so those restored dates stay.

## Production snapshot

Read December 26, 2026 with `DATABASE_URL="$DATABASE_URL_PROD"`. Payment counts matched the review. Joey Martinez #333 was updated that day at 14:29 UTC and still had 17 payments.

Skip a group later if a UUID is missing or a payment count changed since this snapshot.

## Merge rules

- Keep one record. Move every payment onto it before deleting extras. `Payment.member` uses `on_delete=PROTECT`.
- Match by `member_uuid`, not by name.
- Date joined = oldest date in the group.
- Sobriety date = most recent date, except Mark Anthony Medina stays April 8, 2022.
- If any record is active, the result stays active and keeps that member number.
- Fill a blank phone or email from the other record.
- Expiration = latest expiration in the group. Do not recalculate expiration from payment amounts.
- Keep the keep-record name, type, address, and phone unless a confirmed note or a canvas spelling fix says otherwise.
- If the result is inactive, `date_inactivated` = latest inactivation date in the group.
- If the result is active, leave `date_inactivated` empty and keep the kept record’s `date_reactivated`.
- After payments move, delete the extra records.

## Command

One-time command, dry-run by default, same pattern as `members/management/commands/backfill_reactivation_dates.py`.

```bash
# dry-run
DATABASE_URL="$DATABASE_URL_PROD" uv run python manage.py merge_duplicate_members

# write, only after the dry-run is reviewed
DATABASE_URL="$DATABASE_URL_PROD" uv run python manage.py merge_duplicate_members --apply
```

Never edit `.env` to point at production. Set `DATABASE_URL` for that command only.

Rehearse on a fresh production-to-dev copy before any production `--apply`. Dev can be restored. Production cannot. A successful dev run does not replace the production dry-run.

Decision file: `data/duplicate_merge_decisions.json`. Each group stores keep UUID, remove UUIDs, expected payment counts, expected payment IDs, and the exact field values to write.

On `--apply`, write `data/duplicate_merge_rollback_<timestamp>.json` with:

- original field values of every kept record
- full deleted member rows
- each moved payment ID and its original `member_uuid`

There is no supported production restore. `restore_dev_from_backup` refuses production. The rollback file is the undo path.

Skip a group if a UUID is missing or a payment count changed. Dry-run writes nothing.

## Merges

Payment IDs and UUIDs below are the December 26, 2026 snapshot.

### 3.1 · 1 Lisa Romero
Keep `8e4a0d79-ea66-4162-8298-cfbe9c6db425` (#441, active, 4 payments).  
Remove `79fc0c00-d181-4162-97b2-72ac175c60ca` (1 payment).  
Write: joined Jun 25, 2018; sobriety Jul 15, 1999; email `lisaromero99@gmail.com`; phone `(408) 829-0484`; expires Sep 30, 2026; type Fixed/Income.  
Move payment `1036`. Result: 5 payments.

### 3.1 · 2 Robert Mitchell
Keep `1b9005bf-5f0a-4e37-922f-07f55c9899d3` (#227, active, 2 payments).  
Remove `21714ab5-29d1-4471-b1be-58abc25c1db5` (0 payments).  
Write: joined Feb 19, 2024; email `robert.tbft@outlook.com`; address `5001 Cribari Vale, San Jose 95135`; expires Feb 28, 2027.  
Nothing to move.

### 3.1 · 3 Stacy Avery
Keep `2853123d-8de6-4e5d-a6bb-3a44a0d8bf4e` (inactive, 1 payment).  
Remove `4aff864a-d866-4339-98c5-dce29119d827` (0 payments).  
Write: joined Mar 30, 2022; sobriety Jul 4, 2026; phone `(402) 881-9466`; address `671 Iris Ave.  #17, Sunnyvale 94086`; expires Jul 31, 2026; inactivated Nov 1, 2026.  
Nothing to move.

### 3.1 · 4 Mario Hernandez
Keep `fd994db0-3e14-4815-a6ae-592232b8c55e` (#195, active, 8 payments).  
Remove `819aef5a-dc0b-419d-b9de-d9b3408e7c75` (0 payments).  
Write: joined Aug 24, 2016; fill phone `(408) 726-8244`; keep `4138 Voltaire St., San Jose 95148`; expires Jun 30, 2027.  
Nothing to move.

### 3.1 · 5 Mark Anthony Medina
Keep `79e30ebd-d731-4a41-8ce4-bf01edab7a57` (#348, active, 1 payment).  
Remove `0691fd84-6e1a-4489-9504-dfc6f4a583cb` (0 payments).  
Write: joined Jun 15, 2022; sobriety stays Apr 8, 2022; expires Sep 30, 2026.  
Nothing to move.

### 3.1 · 6 Michael Cogliandro
Keep `1940be63-7e72-49fd-bb5e-d55f0a7fd88a` (#76, active, 1 payment).  
Remove `082dd81c-48f8-4c26-92a1-d9d6bd275320` (0 payments).  
Write: joined Oct 10, 2016; fill phone `(408) 849-9865`; keep Life and `3044 Everdale Dr.`; expires Dec 31, 2099.  
Nothing to move.

### 3.1 · 7 Johnathan Keim
Keep `2040b124-8b96-4a1b-9788-cfd33e95c588` (#8, active, 6 payments).  
Remove `354b255a-fd71-4563-8192-afcf92b6bfb2` (0 payments).  
Write: joined Jul 2, 2024; sobriety May 28, 2026; keep Regular; expires Jan 31, 2027.  
Nothing to move.

### 3.1 · 8 Laura Amy Patterson
Keep `9812e451-16ae-4a18-90fa-01e73c2b052e` (inactive, 1 payment).  
Remove `236cdee0-e5a2-45c2-a310-9b6001e376e4` (0 payments).  
Write: first name `Laura Amy`, last name `Patterson`; joined Feb 9, 2020; sobriety Oct 25, 2025; phone `(408) 613-6770`; address `2367 Sunny Vista Dr., San Jose 95128`; type Regular; expires Dec 31, 2025; inactivated Apr 16, 2026.  
Nothing to move.

### 3.1 · 9 Jim Gleeson
Keep `29fbd925-700e-414f-b85c-3713a6431efb` (inactive, 0 payments).  
Remove `24daf317-b53e-4d52-8bee-bef9617cb055` (1 payment).  
Write: first name Jim; phone `(408) 912-0102`; expires Jul 31, 2026; inactivated Nov 1, 2026.  
Move payment `883`. Result: 1 payment.

### 3.1 · 10 Jenett Spindel
Keep `468a6a80-0ee6-49cf-8f86-4faabf7ec68e` (inactive, 3 payments).  
Remove `2fe58b07-e242-4d04-9533-b1c5a02cba4b` (0 payments).  
Write: last name Spindel; joined Jul 7, 2018; sobriety Dec 1, 2023; phone `(408) 478-0591`; address `5874 Southwind Dr., San Jose 95138`; expires Mar 31, 2026; inactivated Jul 14, 2026.  
Nothing to move.

### 3.1 · 11 Jessica Jarred
Keep `3c73b528-80e9-4c51-89fd-63dfdf477528` (#96, active, 15 payments).  
Remove `947c712b-d4be-4e3a-83e3-c474444d4a29` (0 payments).  
Write: last name `Jarred`; joined Mar 16, 2023; sobriety Jun 17, 2026; keep `1418 Bellevue Ave.  #202, Burlingame 94010`; expires Dec 31, 2026.  
Nothing to move.

### 3.1 · 12 Tony Lawrence
Keep `3f90ff9a-d4b9-46bf-8013-02f8706ebfed` (inactive, 2 payments).  
Remove `95433164-c54b-4c2e-b4fb-4674a9699027` (0 payments).  
Write: last name Lawrence; joined May 18, 2011; expires Jun 30, 2026; inactivated Nov 1, 2026.  
Nothing to move.

### 3.1 · 13 Francine Gutierrez
Keep `f41adcba-272d-4b40-8325-958a1b36c6c2` (#26, active, 8 payments).  
Remove `40452706-d4a3-4b63-a125-6dd5a60838d4` (0 payments).  
Write: last name Gutierrez; joined Nov 3, 2015; sobriety Apr 11, 2024; keep `1762 Swanston Way, San Jose 95132`; expires Feb 28, 2027.  
Nothing to move.

### 3.1 · 14 Joey Martinez
Keep `41e1ed00-e3ca-4784-98da-31d354753b84` (#333, active, 17 payments).  
Remove `9749a5c4-722f-4f7c-acbd-34733545ee78` and `eafcb180-ea8f-4d3c-9b1e-fc998108fdaa` (0 payments each).  
Write: joined May 31, 2010; sobriety Jun 11, 2007; fill phone `(408) 561-6274`; fill address `1295 S. Almaden Ave, San Jose 95110`; keep `inkman141@gmail.com`; expires Dec 31, 2026.  
Nothing to move.

### 3.1 · 15 Robert Gutierrez
Keep `4c8c6d63-cabd-4d83-9dd2-eb292a1208e1` (inactive, 1 payment).  
Remove `938cd0d2-ab76-44db-825a-d57bf30c184a` (0 payments).  
Write: last name Gutierrez; joined Sep 19, 2023; keep Regular; expires Oct 31, 2025; inactivated Feb 21, 2026.  
Nothing to move.

### 3.1 · 16 Louis Vidal Jr.
Keep `9e31f2a4-40cb-4548-9195-ed99097be5ff` (inactive, 0 payments).  
Remove `5cbecffe-c6d0-4be1-a803-699f59ee2bb4` (1 payment) and `884cb474-02da-42ae-83c8-6e9404789056` (0 payments).  
Write: last name `Vidal Jr.`; joined May 1, 2022; sobriety Dec 12, 2019; email `vidallouis49@gmail.com`; phone `(408) 791-5206`; address `3492 Sugarcreek Dr., San Jose 95121`; type Regular; expires Mar 31, 2026; inactivated Jul 14, 2026. Ignore Louie’s email and `1298 Tripp Ave #6`.  
Move payment `1919`. Result: 1 payment. Stays inactive.

### 3.1 · 17 Katie Williams
Keep `5f139a3f-fb9f-47c4-95a3-ffcb84ab28ce` (inactive, 1 payment).  
Remove `ed5769a8-91e7-4890-936e-992dc68fa9f4` (1 payment).  
Write: first name Katie; joined May 3, 2024; expires Feb 28, 2026; inactivated Jun 16, 2026; keep `date_reactivated` Feb 26, 2026.  
Move payment `771`. Result: 2 payments.

### 3.1 · 18 Patty Huges
Keep `6e294717-3fa3-440e-8c0a-496dabf2e9f9` (inactive, 0 payments).  
Remove `9c2e4002-7af0-48fd-b78c-d38ca854288a` (0 payments).  
Write: joined Feb 4, 2018; sobriety Jul 4, 2018; address `1432 West San Carlos St.#508, San Jose 95126`; keep Fixed/Income; expires Dec 31, 2022; inactivated Mar 31, 2023.  
Nothing to move.

### 3.1 · 19 Stefanie Caudillo
Keep `888fd4b7-917c-424f-b1fc-f3c47704154f` (inactive, 0 payments).  
Remove `737f44bc-cb55-4407-8eee-1d5497feada5` (0 payments).  
Write: last name Caudillo; joined Jul 1, 2017; sobriety Jul 27, 1999; phone `(408) 576-9997`; expires Mar 31, 2019; inactivated Jun 29, 2019.  
Nothing to move.

### 3.1 · 20 Tiffany Vargas
Keep `c65f9904-794e-49c5-b41a-1d9444c5d93c` (#100, active, 3 payments).  
Remove `da09d6b6-08d3-46ba-9353-a75c8aeabe80` (0 payments).  
Write: last name `Vargas`; address `1644 S. King Rd, San Jose, CA 95122`; joined Aug 5, 2021; expires May 31, 2027.  
Nothing to move.

### 3.2 · 6 Edgar Wilson
Keep `39f5288b-4749-4799-9d8a-eeaff458b600` (inactive, 0 payments).  
Remove `f6dcc73a-a1fa-4ef5-8ac9-62f3c8545f0c` (0 payments).  
Write: first name Edgar; joined Aug 18, 2012; sobriety Mar 11, 1990; address `3173 Gavota Ave, San Jose 95124`; expires Oct 31, 2013. Both inactivation dates are empty.  
Nothing to move.

### 3.3 · 1 Will Wall
Keep `2d8f9d3a-3388-4211-8c6b-53cf10bd86bc` (#54, active, 4 payments).  
Remove `11f16736-fdce-4907-95f4-9e9b24933763` and `4bf2954b-52ab-4404-8b15-934fc87c5c90` (0 payments each).  
Write: first name Will; joined Feb 4, 2023; sobriety Oct 2, 2025; keep email `wdwall213@gmail.com`, phone `(408) 609-0964`, address `3396 Burgundy Dr., San Jose 95132`, type Senior; expires Dec 31, 2026.  
Nothing to move.

### 3.3 · 2 Richard Potter
Keep `e848c3fe-1e8b-4ad7-b542-e8c66189a73e` (#23, active, 1 payment).  
Remove `dbb22bfe-079e-4c63-bf5d-8f8e335c1418` (1 payment).  
Write: joined May 6, 2025; keep email, phone, Los Gatos address, sobriety Jun 22, 2015; expires Oct 31, 2026.  
Move payment `1561`. Result: 2 payments.

### 3.3 · 3 William Martinez
Keep `d09d93d7-6ba0-4a89-8bbb-a5ac7a75deb9` (inactive, 1 payment).  
Remove `a3e94ba3-ced1-42a4-8eea-a02f084dd38e` (1 payment).  
Write: joined Jan 3, 2026; sobriety Dec 17, 2025; fill email `williammartinez007@gmail.com`; fill phone `(669) 362-2825`; keep `196 E. San Fernando St, San Jose 95112`; type Senior; expires Jun 30, 2026; inactivated Nov 1, 2026.  
Move payment `1727`. Result: 2 payments.

### 3.3 · 4 Denise Watson
Keep `0720422e-d208-4958-93bb-976125b46302` (inactive, 0 payments).  
Remove `0bb6d93d-37e9-4bba-8957-8a9368e293fa` (0 payments).  
Write: last name Watson; joined Sep 1, 2013; sobriety Jun 22, 2015; fill phone `(408) 471-2928`; address `555 Umbarger Rd.  #101, San Jose 95111`; expires Jun 30, 2016; inactivated Sep 28, 2016.  
Nothing to move.

### 3.3 · 5 Norma Pena
Keep `c95a0de9-b8d9-4a4b-9659-7b0508039f3c` (inactive, 0 payments).  
Remove `1bb6d30a-33b1-4aef-bf6b-639539fb5d21` (0 payments).  
Write: last name Pena; joined Dec 30, 2016; sobriety Dec 11, 2017; address `567 North 2nd St. Apt # 1, San Jose 95112`; expires Nov 30, 2018; inactivated Feb 28, 2019.  
Nothing to move.

## Leave separate

- Juan `4b92b6e0-b211-4222-94fd-6b9b8117f1d9` and Judy Gonzalez `13a9d346-a6d6-4166-ac39-5ada36048729`
- Bill `c99de4b8-edc0-42ba-b5a7-8c9cf8b7d667` and Steven Greenwalt `8029eaa3-09f9-4157-8816-f59e7181a2a9`
- Daniel Martinez `9fca03b1-d8d5-4f8a-a791-75c0a28d0d0e` and Melinda Hinojasa `e1e61de6-5f8c-4c44-a267-f6220bcd291d`
- J.R `98e97b11-c2e7-42c4-9ffe-d9e01f414651` and Olga Ramirez `5fe3f9f3-9dda-44e6-82b0-ec396595abfd`
- Mario Fausto `81f2c435-7e6f-40e4-a23e-c772fcdca174` and Virginia Gonzalez `3a552dbf-9a5e-4a3b-8584-6f2301cd541d`

## Tests

`tests/test_merge_duplicate_members.py`:

- payment move onto the kept record before delete
- oldest join date
- active status winning, including keeping that member number
- dry run writing nothing
- snapshot mismatch skip when a payment count changed

## Files

No code until this plan is approved for implementation.

1. `data/duplicate_merge_decisions.json` — new
2. `members/management/commands/merge_duplicate_members.py` — new
3. `tests/test_merge_duplicate_members.py` — new
4. `data/duplicate_merge_summary_2026-12-26.md` — written
5. `docs/plans/2026-12-26-duplicate-member-merge.md` — this file

## Dev rehearsal

On December 26, 2026, current dev already matched production for this merge: 1,215 members, 1,908 payments, all 55 merge UUIDs present, and matching status, member number, join date, and payment count. Refresh dev from production again immediately before the rehearsal, because production can still change.

Dev restore path if the rehearsal is wrong: `uv run python manage.py restore_dev_from_backup` or `uv run python manage.py sync_prod_to_dev`.

## Order

1. Write the decision file from the December 26 production snapshot.
2. Write the command and tests.
3. Run `uv run pytest tests/test_merge_duplicate_members.py`.
4. Back up production: `uv run python manage.py backup_database --db-type prod`.
5. Sync that production copy to dev: `uv run python manage.py sync_prod_to_dev`.
6. Dry-run on dev and review the output.
7. Apply on dev: `uv run python manage.py merge_duplicate_members --apply`.
8. Spot-check the 26 kept records, the 6 moved payments, and that the 29 extras are gone.
9. Dry-run on production and review the output.
10. Only then `--apply` on production.
11. Back up production again.
12. Spot-check production the same way as step 8.
13. Keep the before backup, after backup, dry-run output, apply output, and rollback file with this plan.

## Address and phone choices

See `data/duplicate_merge_summary_2026-12-26.md` for the full A/B report. The kept values are the ones written in the merge list above.

## History after the merge

The live member table keeps current values only. Deleted duplicate rows will not remain in `members_member`. Payments remain, attached to the kept UUID. `updated_at` will change on the kept row. It will not store the old duplicate values.

Until a later history design is chosen, the record of this operation is this plan, the dated summary, the production backups, and the rollback file.
