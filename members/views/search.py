from datetime import date, timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.db.models.functions import Coalesce
from django.shortcuts import render

from ..models import Member, Payment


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
    members = None

    # Get quick stats for the search page
    active_members_count = Member.objects.filter(status="active").count()
    total_payments_count = Payment.objects.count()

    # Calculate available IDs (1-1000 range)
    used_ids = Member.objects.get_taken_member_ids()
    available_ids_count = 1000 - len(used_ids)

    # Start with base queryset and apply status filter
    base_queryset = Member.objects.select_related("member_type")

    # Apply status filter
    if status_filter == "active":
        base_queryset = base_queryset.filter(status="active")
    elif status_filter == "inactive":
        base_queryset = base_queryset.filter(status="inactive")
    # "all" or any other value shows all members (no additional filter)

    # Handle recent filter (mutually exclusive with browse and query)
    if recent_filter and recent_filter in ("30", "180", "365"):
        cutoff_date = date.today() - timedelta(days=int(recent_filter))
        members = base_queryset.filter(
            Q(date_joined__gte=cutoff_date) | Q(date_reactivated__gte=cutoff_date)
        ).order_by(Coalesce("date_reactivated", "date_joined").desc())

    # Handle alphabet browsing
    elif browse_range:
        # Define the letter ranges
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

        if browse_range in range_mapping:
            letters = range_mapping[browse_range]
            # Create Q objects for each letter in the range
            letter_filters = Q()
            for letter in letters:
                letter_filters |= Q(last_name__istartswith=letter)

            members = base_queryset.filter(letter_filters).order_by(
                "last_name", "first_name"
            )

    # Perform search if query provided (takes precedence over browse)
    elif query:
        try:
            # Try to parse as member ID
            member_id = int(query)
            members = base_queryset.filter(member_id=member_id)
        except ValueError:
            # Search by name
            members = base_queryset.filter(
                Q(first_name__icontains=query) | Q(last_name__icontains=query)
            ).order_by("last_name", "first_name")

    context = {
        "query": query,
        "browse_range": browse_range,
        "status_filter": status_filter,
        "recent_filter": recent_filter,
        "members": members,
        "active_members_count": active_members_count,
        "total_payments_count": total_payments_count,
        "available_ids_count": available_ids_count,
    }

    return render(request, "members/search.html", context)
