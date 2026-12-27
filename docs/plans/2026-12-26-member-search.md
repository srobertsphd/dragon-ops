# Plan for a simpler Member Search

**December 26, 2026** · Phases 1 and 2 reviewed · Phase 3 implemented, awaiting review

## Goal

Someone at the desk can type a first name, last name, full name, or member number and see matches directly under the search field. They can open a record, return to the same results, and clear the search for the next person.

The three agreed changes are to put results first, collapse the filters into one control, and search as the user types with support for full names. Keep creation out of Member Search, including the no-results message. Leave the shared navigation and separate Add Member workflow alone.

## What the page would show

On arrival, focus the search box. Offer **Expired members** and **Expiring soon** as optional one-click lookups below it. Keep the statistics above the centered search controls on the idle page only. Skip a separate Browse Members button.

After a lookup, hide the shortcuts and statistics. Keep the query visible and keep Filters beside Clear. Show the count above the first match. For example, using fictional records,

```text
Member Search
[ Smith                       ] [ Search ] [ Clear ] [ Filters ]
2 matches

Member               Type       Status      Expiration
Alex Smith    #124   Regular    Active      Mar 31, 2027
Jordan Smith  #382   Senior     Active      Expired Nov 30, 2026
```

- Make the entire row a link to the existing member detail page. Keep membership type and email as secondary information to distinguish similar names. Omit the number when unassigned. Let rows wrap on small screens.
- Show status and expiration separately. An active record can have overdue dues. Use text for both, even when color is available.
- Open **Filters** on demand. When collapsed, show any applied restriction beside the count with a way to remove it. A zero-match search should keep the query and offer to clear restrictions or try another name or number.
- **Clear** resets the query, filters, and page number, restores the idle page, and returns focus to the field. Clearing the last character also restores the idle page when no filter is selected.

## Proposed filter defaults

Start with all statuses so staff can find returning members. Keep the existing All, Active, and Inactive choices. All includes deceased records, as it does today. Add an expiration selector with Any, Expired, and Expiring soon. The idle shortcuts apply the same filters as the selector.

| Lookup | Proposed rule | Order without a name |
| --- | --- | --- |
| Expired members | Active records with expiration before today | Most recently expired first |
| Expiring soon | Active records expiring today through 30 days from today, inclusive | Earliest expiration first |

Selecting an expiration window sets status to Active and shows that restriction beside the result count. Selecting × there clears filters and keeps the submitted name or ID. Clear resets the entire lookup. Choosing All or Inactive clears the window. A name or number can narrow either list. These are read-only lookups. They do not change membership status or the cutoffs in reports and deactivation tools.

Keep the existing last-name ranges and recent joins or reactivations inside an optional section of Filters for now. Those are standalone lists. Selecting one clears the text and expiration window, and starting a text search exits that list. Keep old `?browse=` and `?recent=` links working. Defer additional filters until staff identify a need.

## Implementation sequence

- [x] **Phase 1 — Simplify the page**
- [x] **Phase 2 — Improve search matching**
- [ ] **Phase 3 — Add expiration filters and shortcuts**
- [ ] **Phase 4 — Enable live search**

Work through one phase at a time. Add and run the relevant tests in each phase, then pause for review. Check off the phase above after review and provide a suggested commit message. The user handles all commits.

### Phase 1 — Simplify the page

- [x] Put matches immediately under the search field, collapse existing filters, and add Clear. Center the controls and align Member, Type, Status, and Expiration in a panel up to 960 pixels wide.
- [x] Use green for active and gray for inactive. Highlight active memberships expiring within 30 days in amber and overdue ones in red. Keep the status and warning text visible.
- [x] Keep the authenticated `members:search` GET route at `/search/` in `members/urls.py`. In `members/views/search.py`, derive a single lookup state from the request.
- [x] Only calculate active members, total payments, and available IDs for the idle page. Distinguish an empty result set from an unsubmitted search so zero matches never bring the statistics back.
- [x] In `members/templates/members/search.html`, keep the GET form and Search button. Use a native `<details>` disclosure for Filters and a reset link to the bare search URL. Keep the filters, count, rows, and empty message together in `search.html`. Retain the existing `member_uuid` links.
- [x] **Review** the idle page, matches, and zero results on desktop and mobile. Confirm Clear resets the form and no filters or statistics push the first match down.

### Phase 2 — Improve search matching

- [x] In `members/views/search.py`, separate parameter handling and queryset construction from rendering. Keep `select_related("member_type")`. Give a nonblank `q` precedence over stale `recent` or `browse` parameters.
- [x] Trim whitespace and collapse repeated spaces. Match digits with an optional leading `#` against the current `member_id` only. Encode the hash as `%23` in URLs. Never search `preferred_member_id` since numbers can be reassigned. Handle out-of-range numeric input without a database error.
- [x] Preserve partial, case-insensitive first and last name matching. Build a full-name alias for multiword queries with Django's `Concat` and `Value(" ")` for queries such as `Alex Sm`. The existing `Member.full_name` is a Python property.
- [x] Ranking was added during Phase 1 review. Use `Case` and `When` to rank exact names before prefixes and then other partial matches. Within each rank, show active members first, then sort by last name, first name, and UUID.
- [x] **Review** familiar names and numbers, including duplicate names and reassigned IDs. Confirm the most relevant matches appear first.

### Phase 3 — Add expiration filters and shortcuts

- [x] Add **Expired members** and **Expiring soon** to the idle page and the matching options to Filters. Retain the existing collapsed choices.
- [x] Use one GET form with `q`, `status`, and `expiry` (`expired` or `soon`) so a name or number can narrow a filtered list. Treat an explicit status or expiration restriction as a lookup even without text.
- [x] Apply date comparisons to `expiration_date` using the same definition of today as `Member.is_membership_expired()` in `members/models.py`. The app currently uses UTC.
- [x] Paginate broad results with Django's `Paginator` (25 per page), preserve filters in links, and reset to page one on edits. Reuse `members/includes/search_pagination.html` above and below the results.
- [ ] **Review** the 30-day boundaries, filtered searches, and shortcut results. Decide whether the older filters are still useful.

### Phase 4 — Enable live search

- [ ] Load `members/static/members/js/search.js` through the existing `extra_js` block in `members/templates/members/base.html` from the search template only. Wait about 250 ms after the last keystroke. Submit immediately on Enter or Search. Keep the normal GET workflow usable without JavaScript.
- [ ] Fetch the same authenticated URL with a fragment request header. Render the shared results partial for that header and the full page otherwise. Vary the response on the header. Keep the input and disclosure in place so typing retains focus. Include the idle shortcuts and statistics in the partial's idle branch so clearing a bookmarked search restores them too.
- [ ] Cancel superseded requests and ignore late responses, including after Clear. Update the URL with `history.replaceState` so Back from a member record restores the lookup without a history entry per letter. Announce the count via a polite live region. On failure, indicate that results could not refresh and allow a normal form submission.
- [ ] **Review** live search on desktop and mobile, including slow connections, Clear, Back, and the fallback with JavaScript disabled.

No schema migration, separate API, or new JavaScript framework is expected. Each step can be reviewed independently. If live updates cause trouble, disable the script and retain the standard search form.

## Verification

Add Django tests in `tests/test_member_search.py` and run them with the existing route and redirect tests.

```bash
uv run pytest tests/test_member_search.py tests/test_views.py tests/test_edit_member.py
```

- Check authentication for both response types, idle versus zero matches, results placement, and the absence of a creation prompt in the search content.
- Cover partial and full names, mixed case, extra spaces, exact-match ranking, duplicate names, inactive records without numbers, and a recycled number with and without `#`.
- Fix today in tests. Check yesterday, today, day 30, and day 31, plus an inactive expired record. Verify shortcut and filter results agree.
- Check legacy links, query precedence, filter removal, stable pagination, and equivalent full-page and fragment results.
- On desktop and a phone, try rapid typing on a slow connection, Clear during a request, keyboard navigation, opening a member and going Back, and searching with JavaScript disabled. Confirm the first match is visible without scrolling past filters or statistics.
