# Plan: Board Summary Report v2 (membership health, charts)

**Date:** December 20, 2026  
**Status:** Revised — calendar dates, current member fields, no monthly chart or payment methods  
**Priority:** Medium

## Goal

1. Keep the start and end date calendar pickers.
2. Grow the one-page dues summary into a two-page board report: page 1 **At a Glance**, page 2 **Membership Health**.
3. Add progress bars. No new dependency.

The report shows **counts and amounts only, never member names**. Alano clubs serve 12-step communities, so name lists stay on staff-only pages.

## Decisions

| Question | Decision |
|---|---|
| Date range | Start Date and End Date calendar pickers, as before |
| Membership figures | As of the **report date**, using `status` and `Member.expiration_date` |
| Dues figures | Payments dated in the selected range |
| Length | Two pages |
| Extra statistics | New members, reactivated members, behind on dues, expected renewals in the next 60 days, tenure |
| Removed | Monthly dues chart, dues by payment method |
| Deferred | Historical membership as of a past date, renewal rate, lapsed count, membership-change chart, prepaid dues, missing contact info, comparison with last year |
| Depends on | Existing member and payment fields only. The reactivation date work is complete. No `new_expiration_date` backfill. |

## Part 1 — Date pickers

The form keeps Start Date and End Date. Defaults are the last 30 days through today. `_posted_date_range` validates the Preview POST, the Generate POST, and the `?format=pdf` GET used by the preview iframe.

## Part 2 — Statistics

### Current members

A current member is `status="active"`. Membership health uses `Member.expiration_date`, the same date the rest of the app already uses.

`Payment.new_expiration_date` is not used. Many historical payments do not have it, and the regular expiration date is enough for a report of the club as it stands now.

### Page 1 — At a Glance

| Item | Definition |
|---|---|
| Tile: Members | Current members on the report date |
| Tile: Dues received | Sum of payments in the range |
| Tile: New members | `date_joined` in the range |
| Tile: Reactivated | Current members whose `date_reactivated` is in the range |
| Dues by membership type | Existing rows. Each type has a progress bar sized to that type's share of total dues. A footnote says types are each member's current type. |

### Page 2 — Membership Health

| Item | Definition |
|---|---|
| Behind on dues | Among current members, as of the report date: current, 1–30 days, 31–60 days, 61–90 days past `expiration_date`. One stacked bar colored from green to red, with counts beneath. |
| Expected renewals | Current members whose `expiration_date` falls within the 60 days after the report date, and the dues at their membership type's rate |
| Tenure | Current members, grouped by years since `date_joined`: under 1, 1–2, 3–5, 6–10, over 10. Horizontal progress bars. |

A footnote on page 2 says membership figures are as of the report date. Dues figures cover the selected dates.

### Reactivation date

The reactivation backfill is complete. `date_joined` is the original join date. `date_reactivated` holds the most recent return.

- **New members** use `date_joined` only.
- **Reactivated** counts current members whose `date_reactivated` falls in the selected range. It records the most recent return only.

## Files

| File | Change | Estimated lines |
|---|---|---|
| `members/views/reports.py` | Date-range view, unchanged picker behavior | ~0 net |
| `members/templates/members/reports/board_summary.html` | Two-page description | ~2 |
| `members/reports/board_summary.py` | New data functions, two-page layout, progress bars | ~200 |
| `members/templates/members/reports/landing.html` | Card description | ~1 |
| `tests/test_board_summary.py` | Data definitions, PDF has two pages | ~150 |

If `board_summary.py` grows past roughly 400 lines, split it into `board_summary_data.py` (queries) and `board_summary.py` (drawing).

## Steps

1. **Page 1 data.** Current members, dues, new members, reactivated members, dues by type. Add tests.
2. **Page 2 data.** Behind on dues, expected renewals, tenure, with tests.
3. **Drawing.** Summary tiles, progress bars, delinquency stacked bar, page 2 layout.
4. **Check by hand.** Generate the report for a recent range against a copy of production data. Check dues totals against the Recent Payments report, and the members count against the current members list.

## Deferred ideas

- Members as of a past date, renewal rate, lapsed members, and a membership-change chart. These need a status or expiration history the app does not keep.
- Prepaid dues: money received in the range that pays for months after the end date.
- Active members missing email or phone.
- Comparison with the same period last year, shown as tile arrows and lighter chart bars.
- Counting every return directly, which needs a status history table. `date_reactivated` records only the most recent one.
- Monthly dues chart and dues by payment method.
