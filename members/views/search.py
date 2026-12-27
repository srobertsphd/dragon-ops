from datetime import date, timedelta

from django.contrib.auth.decorators import login_required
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
RECENT_OPTIONS = {"30": "Last 30 days", "180": "Last 6 months", "365": "Last year"}
STATUS_OPTIONS = ("all", "active", "inactive")
MAX_MEMBER_ID = 1000


def _search_params(params):
    """Keep the form, filter links, and results on the same lookup."""
    query = " ".join(params.get("q", "").split())
    status = params.get("status", "all").strip()
    recent = params.get("recent", "").strip()
    browse = params.get("browse", "").strip()
    if query or recent not in RECENT_OPTIONS:
        recent = ""
    if query or recent or browse not in BROWSE_RANGES:
        browse = ""
    return {
        "query": query,
        "status_filter": status if status in STATUS_OPTIONS else "all",
        "recent_filter": recent,
        "browse_range": browse,
    }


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
        "last_name",
        "first_name",
        "member_uuid",
    )


def _search_members(*, query, status_filter, recent_filter, browse_range):
    members = Member.objects.select_related("member_type")
    if status_filter != "all":
        members = members.filter(status=status_filter)

    if query:
        number = query.removeprefix("#").strip()
        if not number.isdecimal():
            return _name_matches(members, query)

        # Bound the conversion before passing a user-supplied integer to the DB.
        digits = number.lstrip("0")
        if not digits or len(digits) > len(str(MAX_MEMBER_ID)):
            return members.none()
        member_id = int(digits)
        if not 1 <= member_id <= MAX_MEMBER_ID:
            return members.none()
        return members.filter(member_id=member_id)

    if recent_filter:
        cutoff_date = date.today() - timedelta(days=int(recent_filter))
        return members.filter(
            Q(date_joined__gte=cutoff_date) | Q(date_reactivated__gte=cutoff_date)
        ).order_by(Coalesce("date_reactivated", "date_joined").desc())

    if browse_range:
        letters = Q()
        for letter in BROWSE_RANGES[browse_range]:
            letters |= Q(last_name__istartswith=letter)
        return members.filter(letters).order_by("last_name", "first_name")

    return None


@login_required
def landing_view(request):
    """Landing page with system overview"""
    return render(request, "members/landing.html")


@login_required
def search_view(request):
    params = _search_params(request.GET)
    members = _search_members(**params)
    today = timezone.now().date()
    context = {
        **params,
        "today": today,
        "soon_cutoff": today + timedelta(days=30),
        "members": members,
        "has_lookup": members is not None,
        "browse_ranges": BROWSE_RANGES.keys(),
        "status_options": STATUS_OPTIONS,
        "recent_options": RECENT_OPTIONS,
        "recent_label": RECENT_OPTIONS.get(params["recent_filter"]),
    }
    if members is None:
        context.update(
            active_members_count=Member.objects.filter(status="active").count(),
            total_payments_count=Payment.objects.count(),
            available_ids_count=MAX_MEMBER_ID - len(Member.objects.get_taken_member_ids()),
        )

    return render(request, "members/search.html", context)
