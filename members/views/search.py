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


def _search_params(params):
    """Keep the form, filter links, and results on the same lookup."""
    query = " ".join(params.get("q", "").split())
    status = params.get("status", "all").strip()
    recent = params.get("recent", "").strip()
    browse = params.get("browse", "").strip()
    expiry = params.get("expiry", "").strip()
    if expiry not in EXPIRY_OPTIONS:
        expiry = ""
    if expiry:
        status = "active"
    if query or expiry or recent not in RECENT_OPTIONS:
        recent = ""
    if query or expiry or recent or browse not in BROWSE_RANGES:
        browse = ""
    return {
        "query": query,
        "expiry": expiry,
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
        *NAME_ORDER,
    )


def _search_members(
    *, query, status_filter, recent_filter, browse_range, expiry, today, soon_cutoff
):
    members = Member.objects.select_related("member_type")
    if status_filter != "all":
        members = members.filter(status=status_filter)

    if expiry == "expired":
        members = members.filter(expiration_date__lt=today).order_by(
            "-expiration_date", *NAME_ORDER
        )
    elif expiry == "soon":
        members = members.filter(expiration_date__range=(today, soon_cutoff)).order_by(
            "expiration_date", *NAME_ORDER
        )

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

    if expiry:
        return members

    if recent_filter:
        cutoff_date = today - timedelta(days=int(recent_filter))
        return members.filter(
            Q(date_joined__gte=cutoff_date) | Q(date_reactivated__gte=cutoff_date)
        ).order_by(Coalesce("date_reactivated", "date_joined").desc(), *NAME_ORDER)

    if browse_range:
        letters = Q()
        for letter in BROWSE_RANGES[browse_range]:
            letters |= Q(last_name__istartswith=letter)
        return members.filter(letters).order_by(*NAME_ORDER)

    if status_filter != "all":
        return members.order_by(*NAME_ORDER)

    return None


def _filter_label(params):
    expiry = params["expiry"]
    status_filter = params["status_filter"]
    recent_filter = params["recent_filter"]
    browse_range = params["browse_range"]
    if expiry == "expired":
        return "Active · Expired"
    if expiry == "soon":
        return "Active · Expiring within 30 days"
    labels = []
    if status_filter != "all":
        labels.append(f"{status_filter.title()} only")
    if recent_filter:
        labels.append(f"Joined or reactivated · {RECENT_OPTIONS[recent_filter]}")
    elif browse_range:
        labels.append(f"Last names {browse_range}")
    return " · ".join(labels)


@login_required
def landing_view(request):
    """Landing page with system overview"""
    return render(request, "members/landing.html")


@login_required
def search_view(request):
    params = _search_params(request.GET)
    today = timezone.now().date()
    soon_cutoff = today + timedelta(days=30)
    members = _search_members(**params, today=today, soon_cutoff=soon_cutoff)
    lookup = {
        "q": params["query"],
        "recent": params["recent_filter"],
        "browse": params["browse_range"],
    }
    filters = {key: value for key, value in lookup.items() if value}
    context = {
        **params,
        "today": today,
        "soon_cutoff": soon_cutoff,
        "members": None,
        "has_lookup": members is not None,
        "browse_ranges": BROWSE_RANGES.keys(),
        "status_options": STATUS_OPTIONS,
        "expiry_options": EXPIRY_OPTIONS,
        "recent_options": RECENT_OPTIONS,
        "lookup_suffix": "&" + urlencode(filters) if filters else "",
        "filter_label": _filter_label(params),
    }
    if members is None:
        context.update(
            active_members_count=Member.objects.filter(status="active").count(),
            total_payments_count=Payment.objects.count(),
            available_ids_count=MAX_MEMBER_ID - len(Member.objects.get_taken_member_ids()),
        )
    else:
        page = Paginator(members, 25).get_page(request.GET.get("page"))
        if params["status_filter"] != "all":
            filters["status"] = params["status_filter"]
        if params["expiry"]:
            filters["expiry"] = params["expiry"]
        context.update(
            members=page.object_list,
            page=page,
            page_query=urlencode(filters),
        )

    return render(request, "members/search.html", context)
