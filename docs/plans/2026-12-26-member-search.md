# Plan for a simpler Member Search

**December 26, 2026** · Complete · All three phases reviewed

## Goal

Someone at the desk can type a first name, last name, full name, or member number and press **Enter** or click **Search** to see matches directly under the search field. Typing alone leaves the displayed results unchanged. They can open a record, return to the same results, and clear the search for the next person.

Every new search or lookup replaces the previous one. Staff never need to clear a previous lookup before searching. Keep creation out of Member Search, including the no-results message. Leave the shared navigation and separate Add Member workflow alone.

## Page layout

On arrival, focus the search box. Offer **Expired members** and **Expiring soon** as optional one-click lookups below it. Keep the statistics above the centered search controls on the idle page only. Skip a separate Browse Members button.

After a lookup, hide the shortcuts and statistics. Keep the query visible and keep More Lookups beside Clear. Show the count above the first match. For example, using fictional records,

```text
Member Search
[ Smith                       ] [ Search ] [ Clear ] [ More Lookups ]
2 matches

Member #   Member         Type       Status      Expiration
   124     Alex Smith     Regular    Active      Mar 31, 2027
   382     Jordan Smith   Senior     Active      Expired Nov 30, 2026
```

- Make the entire row a link to the existing member detail page. Keep membership type and email as secondary information to distinguish similar names. Omit the number when unassigned. Let rows wrap on small screens.
- Show status and expiration separately. An active record can have overdue dues. Use text for both, even when color is available.
- Open **More Lookups** to choose a standalone list. Keep the match count simple. If a search has no matches, keep the query visible and suggest trying another name or number.
- **Clear** returns to the initial page and focuses the search field.

## Independent lookups

Name and number searches cover all statuses. Under **More Lookups**, All shows the full directory, including deceased records. Active and Inactive each show their own list. The expiration shortcuts open the same lists as the menu.

| Lookup | Rule | Order |
| --- | --- | --- |
| Expired members | Active records with expiration before today | Most recently expired first |
| Expiring soon | Active records expiring today through 30 days from today, inclusive | Earliest expiration first |

Last-name ranges and recent joins or reactivations also open standalone lists. Only Previous and Next carry the current lookup forward. Older links with multiple parameters use the first valid choice in this order — name or number, expiration, recent membership, last-name range, then status. These lookups leave member records and reports unchanged.

## Implementation sequence

- [x] **Phase 1 — Simplify the page**
- [x] **Phase 2 — Improve search matching**
- [x] **Phase 3 — Add expiration lookups and shortcuts**

### Phase 1 — Simplify the page

- [x] Put matches immediately under the search field, collapse additional lookups, and add Clear. Center the controls and align Member, Type, Status, and Expiration in a panel up to 960 pixels wide.
- [x] Use green for active and gray for inactive. Highlight active memberships expiring within 30 days in amber and overdue ones in red. Keep the status and warning text visible.
- [x] Keep the authenticated `members:search` GET route at `/search/` in `members/urls.py`. In `members/views/search.py`, derive a single lookup state from the request.
- [x] Only calculate active members, total payments, and available IDs for the idle page. Distinguish an empty result set from an unsubmitted search so zero matches never bring the statistics back.
- [x] In `members/templates/members/search.html`, keep the GET form and Search button. Use a native `<details>` disclosure for More Lookups and a reset link to the bare search URL. Keep the lookups, count, rows, and empty message together in `search.html`. Retain the existing `member_uuid` links.
- [x] **Review** the idle page, matches, and zero results on desktop and mobile. Confirm Clear resets the form and no lookup controls or statistics push the first match down.

### Phase 2 — Improve search matching

- [x] In `members/views/search.py`, separate parameter handling and queryset construction from rendering. Keep `select_related("member_type")`. Give a nonblank `q` precedence over stale `recent` or `browse` parameters.
- [x] Trim whitespace and collapse repeated spaces. Match digits with an optional leading `#` against the current `member_id` only. Encode the hash as `%23` in URLs. Never search `preferred_member_id` since numbers can be reassigned. Handle out-of-range numeric input without a database error.
- [x] Preserve partial, case-insensitive first and last name matching. Build a full-name alias for multiword queries with Django's `Concat` and `Value(" ")` for queries such as `Alex Sm`. The existing `Member.full_name` is a Python property.
- [x] Ranking was added during Phase 1 review. Use `Case` and `When` to rank exact names before prefixes and then other partial matches. Within each rank, show active members first, then sort by last name, first name, and UUID.
- [x] **Review** familiar names and numbers, including duplicate names and reassigned IDs. Confirm the most relevant matches appear first.

### Phase 3 — Add expiration lookups and shortcuts

- [x] Add **Expired members** and **Expiring soon** to the idle page and the matching options to More Lookups. Retain the existing collapsed choices.
- [x] Submit only `q` from the search form. Each menu link sends exactly one lookup parameter.
- [x] Apply date comparisons to `expiration_date` using the same definition of today as `Member.is_membership_expired()` in `members/models.py`. The app currently uses UTC.
- [x] Paginate broad results with Django's `Paginator` (50 per page). Label navigation buttons Previous and Next. Start each new lookup on page one. Reuse `members/includes/search_pagination.html` above and below the results.
- [x] **Review** the 30-day boundaries, independent searches, and shortcut results. Keep the existing browse and recent membership lists.

## Verification

Run the member search tests with the existing route and redirect tests.

```bash
uv run pytest tests/test_member_search.py tests/test_views.py tests/test_edit_member.py
```

- Check authentication, idle versus zero matches, results placement, and the absence of a creation prompt in the search content.
- Cover partial and full names, mixed case, extra spaces, exact-match ranking, duplicate names, inactive records without numbers, and a recycled number with and without `#`.
- Fix today in tests. Check yesterday, today, day 30, and day 31, plus an inactive expired record. Verify shortcut and menu results agree.
- Check legacy links, query precedence, independent lookups, and stable pagination.
- On desktop and mobile, verify that entering or editing text leaves results unchanged until submission. Test Enter, Search, Clear, keyboard navigation, and returning from a member record. Confirm the first match is visible without scrolling past lookup options or statistics.
