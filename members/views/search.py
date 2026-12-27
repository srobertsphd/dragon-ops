from datetime import timedelta
from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Case, Q, Value, When
from django.db.models.functions import Coalesce, Concat, Trim
from django.shortcuts import render
from django.utils import timezone

from ..models import Member, Payment

BROWSE_RANGES = {
    "A-C": "ABC",
    "D-F": "DEF",
    "G-I": "GHI",
    "J-L": "JKL",
    "M-O": "MNO",
    "P-R": "PQR",
    "S-U": "STU",
    "V-Z": "VWXYZ",
}
RECENT_OPTIONS = {"30": "30 days", "180": "6 months", "365": "1 year"}
STATUS_OPTIONS = ("all", "active", "inactive")
EXPIRY_OPTIONS = {"expired": "Expired", "soon": "Expiring soon"}
NAME_ORDER = ("last_name", "first_name", "member_uuid")
MAX_MEMBER_ID = 1000


def _lookup(params):
    """Use one lookup per request, even for old links with multiple filters."""
    query = " ".join(params.get("q", "").split())
    if query:
        return "q", query

    for key, choices in (
        ("expiry", EXPIRY_OPTIONS),
        ("recent", RECENT_OPTIONS),
        ("browse", BROWSE_RANGES),
        ("status", STATUS_OPTIONS),
    ):
        value = params.get(key, "").strip()
        if value in choices:
            return key, value
    return "", ""


def _name_matches(queryset, query):
    """Prefer exact names, then prefixes, then other partial matches."""
    exact = Q(first_name__iexact=query) | Q(last_name__iexact=query)
    prefix = Q(first_name__istartswith=query) | Q(last_name__istartswith=query)
    partial = Q(first_name__icontains=query) | Q(last_name__icontains=query)
    if " " in query:
        queryset = queryset.alias(
            search_name=Concat(Trim("first_name"), Value(" "), Trim("last_name"))
        )
        exact |= Q(search_name__iexact=query)
        prefix |= Q(search_name__istartswith=query)
        partial |= Q(search_name__icontains=query)

    return queryset.filter(partial).order_by(
        Case(When(exact, then=0), When(prefix, then=1), default=2),
        Case(When(status="active", then=0), default=1),
        *NAME_ORDER,
    )


def _search_members(lookup, value, today, soon_cutoff):
    members = Member.objects.select_related("member_type")
    if lookup == "q":
        number = value.removeprefix("#").strip()
        if not number.isdecimal():
            return _name_matches(members, value)

        # Bound the conversion before passing a user-supplied integer to the DB.
        digits = number.lstrip("0")
        if not digits or len(digits) > len(str(MAX_MEMBER_ID)):
            return members.none()
        member_id = int(digits)
        if not 1 <= member_id <= MAX_MEMBER_ID:
            return members.none()
        return members.filter(member_id=member_id)

    if lookup == "expiry":
        active = members.filter(status="active")
        if value == "expired":
            return active.filter(expiration_date__lt=today).order_by(
                "-expiration_date", *NAME_ORDER
            )
        return active.filter(expiration_date__range=(today, soon_cutoff)).order_by(
            "expiration_date", *NAME_ORDER
        )

    if lookup == "recent":
        cutoff_date = today - timedelta(days=int(value))
        return members.filter(
            Q(date_joined__gte=cutoff_date) | Q(date_reactivated__gte=cutoff_date)
        ).order_by(Coalesce("date_reactivated", "date_joined").desc(), *NAME_ORDER)

    if lookup == "browse":
        letters = Q()
        for letter in BROWSE_RANGES[value]:
            letters |= Q(last_name__istartswith=letter)
        members = members.filter(letters)
    elif lookup == "status" and value != "all":
        members = members.filter(status=value)

    return members.order_by(*NAME_ORDER)


@login_required
def landing_view(request):
    """Landing page with system overview"""
    return render(request, "members/landing.html")


@login_required
def search_view(request):
    lookup, value = _lookup(request.GET)
    today = timezone.now().date()
    soon_cutoff = today + timedelta(days=30)
    context = {
        "lookup": lookup,
        "value": value,
        "query": value if lookup == "q" else "",
        "today": today,
        "soon_cutoff": soon_cutoff,
        "browse_ranges": BROWSE_RANGES.keys(),
        "status_options": STATUS_OPTIONS,
        "expiry_options": EXPIRY_OPTIONS,
        "recent_options": RECENT_OPTIONS,
    }
    if lookup:
        members = _search_members(lookup, value, today, soon_cutoff)
        page = Paginator(members, 50).get_page(request.GET.get("page"))
        context.update(
            members=page.object_list,
            page=page,
            page_query=urlencode({lookup: value}),
        )
    else:
        context.update(
            active_members_count=Member.objects.filter(status="active").count(),
            total_payments_count=Payment.objects.count(),
            available_ids_count=MAX_MEMBER_ID - len(Member.objects.get_taken_member_ids()),
        )

    return render(request, "members/search.html", context)
