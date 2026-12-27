from datetime import date, timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Case, Q, When
from django.db.models.functions import Coalesce
from django.shortcuts import render
from django.utils import timezone

from ..models import Member, Payment


def _name_matches(queryset, query):
    """Prefer exact names, then prefixes, then other partial matches."""
    exact = Q(first_name__iexact=query) | Q(last_name__iexact=query)
    prefix = Q(first_name__istartswith=query) | Q(last_name__istartswith=query)
    return queryset.filter(
        Q(first_name__icontains=query) | Q(last_name__icontains=query)
    ).order_by(
        Case(When(exact, then=0), When(prefix, then=1), default=2),
        Case(When(status="active", then=0), default=1),
        "last_name",
        "first_name",
        "member_uuid",
    )


@login_required
def landing_view(request):
    """Landing page with system overview"""
    return render(request, "members/landing.html")


@login_required
def search_view(request):
    """Simple member search page with alphabet browsing and status filtering"""
    query = request.GET.get("q", "").strip()
    browse_range = request.GET.get("browse", "").strip()
    status_filter = request.GET.get("status", "all").strip()
    recent_filter = request.GET.get("recent", "").strip()
    range_mapping = {
        "A-C": ["A", "B", "C"],
        "D-F": ["D", "E", "F"],
        "G-I": ["G", "H", "I"],
        "J-L": ["J", "K", "L"],
        "M-O": ["M", "N", "O"],
        "P-R": ["P", "Q", "R"],
        "S-U": ["S", "T", "U"],
        "V-Z": ["V", "W", "X", "Y", "Z"],
    }

    recent_options = {"30": "Last 30 days", "180": "Last 6 months", "365": "Last year"}
    if status_filter not in ("active", "inactive"):
        status_filter = "all"
    if recent_filter not in recent_options:
        recent_filter = ""
    if browse_range not in range_mapping:
        browse_range = ""
    members = None

    # Start with base queryset and apply status filter
    base_queryset = Member.objects.select_related("member_type")

    # Apply status filter
    if status_filter == "active":
        base_queryset = base_queryset.filter(status="active")
    elif status_filter == "inactive":
        base_queryset = base_queryset.filter(status="inactive")
    # "all" or any other value shows all members (no additional filter)

    # Handle recent filter (mutually exclusive with browse and query)
    if recent_filter:
        cutoff_date = date.today() - timedelta(days=int(recent_filter))
        members = base_queryset.filter(
            Q(date_joined__gte=cutoff_date) | Q(date_reactivated__gte=cutoff_date)
        ).order_by(Coalesce("date_reactivated", "date_joined").desc())

    # Handle alphabet browsing
    elif browse_range:
        letters = range_mapping[browse_range]
        # Create Q objects for each letter in the range
        letter_filters = Q()
        for letter in letters:
            letter_filters |= Q(last_name__istartswith=letter)

        members = base_queryset.filter(letter_filters).order_by(
            "last_name", "first_name"
        )

    # Perform a name or number lookup
    elif query:
        try:
            # Try to parse as member ID
            member_id = int(query)
            members = base_queryset.filter(member_id=member_id)
        except ValueError:
            members = _name_matches(base_queryset, query)

    today = timezone.now().date()
    context = {
        "today": today,
        "soon_cutoff": today + timedelta(days=30),
        "query": query,
        "browse_range": browse_range,
        "status_filter": status_filter,
        "recent_filter": recent_filter,
        "members": members,
        "has_lookup": members is not None,
        "browse_ranges": range_mapping.keys(),
        "status_options": ("all", "active", "inactive"),
        "recent_options": recent_options,
        "recent_label": recent_options.get(recent_filter),
    }
    if members is None:
        context.update(
            active_members_count=Member.objects.filter(status="active").count(),
            total_payments_count=Payment.objects.count(),
            available_ids_count=1000 - len(Member.objects.get_taken_member_ids()),
        )

    return render(request, "members/search.html", context)
