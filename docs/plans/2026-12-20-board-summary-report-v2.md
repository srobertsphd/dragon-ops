# Plan: Board Summary Report v2 (month ranges, membership health, charts)

**Date:** December 20, 2026  
**Status:** Revised — use current member fields; no payment-expiration history  
**Priority:** Medium

## Goal

1. Replace the start and end date pickers with a **From month** and **Through month** picker. Only completed months can be chosen.
2. Grow the one-page dues summary into a two-page board report: page 1 **At a Glance**, page 2 **Membership Health**.
3. Add charts and progress bars using ReportLab's built-in graphics (`reportlab.graphics`). No new dependency.

The report shows **counts and amounts only, never member names**. Alano clubs serve 12-step communities, so name lists stay on staff-only pages.

## Decisions

| Question | Decision |
|---|---|
| Current, incomplete month | Not listed. A note under the pickers explains why. |
| Membership figures | As of the **report date**, using `status` and `Member.expiration_date` |
| Dues figures | Payments dated in the selected months |
| Length | Two pages |
| Extra statistics | Dues by payment method, monthly dues chart, new members, reactivated members, behind on dues, expected renewals in the next 60 days, tenure |
| Deferred | Historical membership as of a past date, renewal rate, lapsed count, membership-change chart, prepaid dues, missing contact info, comparison with last year |
| Depends on | Existing member and payment fields only. The reactivation date work is complete. No `new_expiration_date` backfill. |

## Part 1 — Month picker

### UI

Two Bootstrap `<select class="form-select">` controls, **From** and **Through**, in the existing `col-md-5` pair. On phones they stack.

```
   From *                      Through *
   [ January 2026       ▾ ]    [ November 2026      ▾ ]
   December 2026 isn't listed because the month isn't finished yet.

   Report covers Jan 1, 2026 – Nov 30, 2026 (11 months)
   [← Cancel]                                [Preview]
```

- Options: the last 36 completed months, newest first. Each option looks like `<option value="2026-11">November 2026</option>`.
- Default: From is January of the year containing the last completed month. Through is the last completed month. In January this selects the whole previous year.
- The "Report covers..." line is rendered by the server after Preview. It is repeated next to **Generate PDF**.
- `<input type="month">` was rejected because desktop Safari shows it as a plain text box. Separate month and year dropdowns were rejected because they allow invalid combinations.
- Optional script, about 12 lines: update the "Report covers..." line as the dropdowns change, and disable Preview when From is after Through. Options carry `data-first` and `data-last` labels formatted by the server, so the script has no date logic. The page works without it.

### Server

New helpers in `members/views/reports.py`:

- `_completed_months(today, count=36)` returns a list of `(value, label)` pairs. The same list fills the dropdowns and validates input.
- `_posted_month_range(data, today)` returns `(start, end, error)`.
  - Rejects any `start_month` or `end_month` not in `_completed_months`.
  - Rejects From after Through.
  - `start` is the 1st of the From month. `end` is the last day of the Through month, from `calendar.monthrange`.

`board_summary_view` uses `_posted_month_range` for the Preview POST, the Generate POST, and the `?format=pdf` GET used by the preview iframe. The form, hidden fields, and iframe URL pass `start_month` and `end_month` instead of dates. `_posted_date_range` stays unchanged for the badges report.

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
| Chart: Monthly dues | One vertical bar per month in the range. A range of one month shows a single bar and its total. |
| Dues by membership type | Existing rows. The grey header bar becomes a progress bar sized to that type's share of total dues. A footnote says types are each member's current type. |
| Dues by payment method | Count and amount for each `PaymentMethod`, with progress bars |

### Page 2 — Membership Health

| Item | Definition |
|---|---|
| Behind on dues | Among current members, as of the report date: current, 1–30 days, 31–60 days, 61–90 days past `expiration_date`. One stacked bar colored from green to red, with counts beneath. |
| Expected renewals | Current members whose `expiration_date` falls within the 60 days after the report date, and the dues at their membership type's rate |
| Tenure | Current members, grouped by years since `date_joined`: under 1, 1–2, 3–5, 6–10, over 10. Horizontal progress bars. |

A footnote on page 2 says membership figures are as of the report date. Dues figures cover the selected months.

### Reactivation date

The reactivation backfill is complete. `date_joined` is the original join date. `date_reactivated` holds the most recent return.

- **New members** use `date_joined` only.
- **Reactivated** counts current members whose `date_reactivated` falls in the selected months. It records the most recent return only.

## Files

| File | Change | Estimated lines |
|---|---|---|
| `members/views/reports.py` | Month helpers, view switched to month parameters | ~45 |
| `members/templates/members/reports/board_summary.html` | Month dropdowns, note, "Report covers..." line, optional script | ~40 changed |
| `members/reports/board_summary.py` | New data functions, two-page layout, charts and progress bars | ~250 |
| `members/templates/members/reports/landing.html` | Card description | ~1 |
| `tests/test_board_summary.py` | Data definitions, PDF has two pages | ~150 |
| `tests/test_reports_views.py` | Month validation, current month rejected, bypass through GET and hidden fields | ~60 |

If `board_summary.py` grows past roughly 400 lines, split it into `board_summary_data.py` (queries) and `board_summary.py` (drawing).

## Steps

1. **Month picker.** Helpers, view, template, and view tests. Release this on its own.
2. **Page 1 data.** Current members, dues, new members, reactivated members, dues by type, dues by payment method, monthly dues. Add tests.
3. **Page 2 data.** Behind on dues, expected renewals, tenure, with tests.
4. **Drawing.** Summary tiles, progress bars, monthly dues chart, delinquency stacked bar, page 2 layout.
5. **Check by hand.** Generate the report for November 2026, all of 2026, and one 36-month range against a copy of production data. Check dues totals against the Recent Payments report, and the members count against the current members list.

## Deferred ideas

- Members as of a past date, renewal rate, lapsed members, and a membership-change chart. These need a status or expiration history the app does not keep.
- Prepaid dues: money received in the range that pays for months after the end date.
- Active members missing email or phone.
- Comparison with the same months last year, shown as tile arrows and lighter chart bars.
- Counting every return directly, which needs a status history table. `date_reactivated` records only the most recent one.
