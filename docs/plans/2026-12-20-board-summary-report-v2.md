# Plan: Board Summary Report v2 (month ranges, membership health, charts)

**Date:** December 20, 2026  
**Status:** Planned — no code written  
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
| Delinquency measured as of | The report **end date**, rebuilt from payment history |
| Length | Two pages |
| Extra statistics | Membership change chart, dues by payment method, tenure, plus renewal rate, monthly dues chart, expected renewals in the next 60 days |
| Deferred | Prepaid dues covering future months, missing contact info counts, comparison with last year |
| Depends on | The reactivation date plan (`2026-12-20-reactivation-date-backfill.md`). See "Reactivation date" below. |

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

### Being a member on a given date

`status` and `date_inactivated` are not reliable history. Reactivating a member clears `date_inactivated`, and the December 19 plan found admin paths that set a member inactive without filling it in. The report derives membership from payment history instead.

- **Expiration as of D:** the latest `Payment.new_expiration_date` among the member's payments dated on or before D.
- **Members as of D:** members who joined on or before D, are not deceased, and whose expiration as of D is no more than 90 days before D. This matches the 90-day deactivation rule.

All counts below use these two definitions. Payments without `new_expiration_date` depend on the `backfill_payment_expiration` command having filled them in. Before building, run a count in production of payments where this field is still empty.

### Page 1 — At a Glance

| Item | Definition |
|---|---|
| Tile: Members | Members as of the end date |
| Tile: Dues received | Sum of payments in the range |
| Tile: New members | `date_joined` in the range |
| Tile: Renewal rate | Of members whose expiration as of the start date falls inside the range, the percent with a later payment by the end date plus 90 days, capped at the report date |
| Chart: Monthly dues | One vertical bar per month in the range. A range of one month shows a single bar and its total. |
| Dues by membership type | Existing rows. The grey header bar becomes a progress bar sized to that type's share of total dues. A footnote says types are each member's current type. |
| Dues by payment method | Count and amount for each `PaymentMethod`, with progress bars |

### Page 2 — Membership Health

| Item | Definition |
|---|---|
| Membership change chart | Members at the start date, plus new members, plus returning members, minus lapsed members, gives members at the end date. Bars: grey start, green new, light green returning, red lapsed, grey end. |
| Lapsed | Members on the start date who are no longer members on the end date |
| Returning | Members on the end date who were not members on the start date and joined before the range |
| Behind on dues | As of the end date, among members: current, 1–30 days, 31–60 days, 61–90 days past expiration. One stacked bar colored from green to red, with counts beneath. |
| Expected renewals | Members whose expiration as of the end date falls within the 60 days after the end date, and the dues at their membership type's rate |
| Tenure | Members as of the end date, grouped by years since `date_joined`: under 1, 1–2, 3–5, 6–10, over 10. Horizontal progress bars. |

The membership change chart must balance. A test checks start plus new plus returning minus lapsed equals end.

### Reactivation date

- **Run the reactivation backfill before trusting any numbers from step 2 on.** Until it runs, 53 members have their reactivation date stored as `date_joined`. They are left out of "members as of D" for earlier dates, counted as New instead of Returning, and given the wrong tenure.
- **New members** use `date_joined` only.
- **Returning** stays defined by payment history, as above. `date_reactivated` holds only the most recent return, so it cannot count every return in a multi-year range. A test checks that every member with `date_reactivated` in the range who is a member on the end date and joined before the range is counted as Returning.

## Files

| File | Change | Estimated lines |
|---|---|---|
| `members/views/reports.py` | Month helpers, view switched to month parameters | ~45 |
| `members/templates/members/reports/board_summary.html` | Month dropdowns, note, "Report covers..." line, optional script | ~40 changed |
| `members/reports/board_summary.py` | New data functions, two-page layout, charts and progress bars | ~250 |
| `members/templates/members/reports/landing.html` | Card description | ~1 |
| `tests/test_board_summary.py` | Data definitions, balancing check, PDF has two pages | ~150 |
| `tests/test_reports_views.py` | Month validation, current month rejected, bypass through GET and hidden fields | ~60 |

If `board_summary.py` grows past roughly 400 lines, split it into `board_summary_data.py` (queries) and `board_summary.py` (drawing).

## Steps

1. **Month picker.** Helpers, view, template, and view tests. Release this on its own.
2. **Correct the members count.** Requires the reactivation backfill to have run in production. Add the expiration-as-of-date helper and report members as of the end date instead of today. Add tests.
3. **Page 2 data.** New members, lapsed, returning, behind on dues, tenure, expected renewals, with tests.
4. **Page 1 additions.** Dues by payment method, renewal rate, monthly dues.
5. **Drawing.** Summary tiles, progress bars, monthly dues chart, membership change chart, delinquency stacked bar, page 2 layout.
6. **Check by hand.** Generate the report for November 2026, all of 2026, and one 36-month range against a copy of production data. Check the totals against the Recent Payments report.

## Deferred ideas

- Prepaid dues: money received in the range that pays for months after the end date.
- Active members missing email or phone.
- Comparison with the same months last year, shown as tile arrows and lighter chart bars.
- Counting every return directly, which needs a status history table. `date_reactivated` records only the most recent one.
