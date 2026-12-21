from datetime import date, timedelta
from zoneinfo import ZoneInfo

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import DatabaseError, transaction
from django.db.models import Prefetch, Q
from django.db.models.functions import ExtractDay
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from ..models import Member, Payment
from ..reports.badges import badge_content, generate_badges_pdf
from ..reports.board_summary import board_summary_data, generate_board_summary_pdf
from ..reports.csv_backup import build_csv_backup_zip, get_export_schema
from ..reports.excel import generate_expires_two_months_excel
from ..services import MemberService, PaymentService


@staff_member_required
def reports_landing_view(request):
    """Reports landing page with links to available reports"""
    return render(request, "members/reports/landing.html")


@staff_member_required
def available_badge_numbers_view(request):
    """Printable worksheet of the next available member IDs (badge numbers)."""
    _, badge_numbers = MemberService.get_suggested_ids(count=20)
    return render(
        request,
        "members/reports/available_badge_numbers.html",
        {
            "badge_numbers": badge_numbers,
            "report_date": date.today(),
        },
    )


@staff_member_required
def current_members_report_view(request):
    """Generate current members report with payment history"""

    # Get sort parameter from request (default to "name")
    sort_by = request.GET.get("sort", "name")

    # Get all active members with their last 3 payments in one query
    active_members = (
        Member.objects.filter(status="active")
        .select_related("member_type")
        .prefetch_related(
            Prefetch(
                "payments",
                queryset=Payment.objects.select_related("payment_method").order_by(
                    "-date"
                ),
                to_attr="recent_payments",
            )
        )
    )

    # Apply ordering based on sort parameter
    if sort_by == "id":
        active_members = active_members.order_by("member_id")
    else:  # default to "name"
        active_members = active_members.order_by("last_name", "first_name")

    # Build members list with payment data
    members = []
    total_life = 0

    for member in active_members:
        # Get last 3 payments (already prefetched)
        recent_payments = (
            member.recent_payments[:3] if hasattr(member, "recent_payments") else []
        )

        member_data = {"member": member, "payments": recent_payments}
        members.append(member_data)

        # Count life members
        if member.member_type and member.member_type.member_type.lower() == "life":
            total_life += 1

    context = {
        "members": members,
        "report_date": date.today(),
        "total_regular": len(members) - total_life,
        "total_life": total_life,
        "total_members": len(members),
        "current_sort": sort_by,
    }

    return render(request, "members/reports/current_members.html", context)


@staff_member_required
def member_report_one_line_view(request):
    """One-line current members report with amount due and last payment."""
    sort_by = request.GET.get("sort", "id")
    report_date = date.today()

    active_members = (
        Member.objects.filter(status="active")
        .select_related("member_type")
        .prefetch_related(
            Prefetch(
                "payments",
                queryset=Payment.objects.select_related("payment_method").order_by(
                    "-date"
                ),
                to_attr="recent_payments",
            )
        )
    )

    if sort_by == "name":
        active_members = active_members.order_by("last_name", "first_name")
    else:
        active_members = active_members.order_by("member_id")

    members = []
    total_life = 0

    for member in active_members:
        recent_payments = (
            member.recent_payments[:1] if hasattr(member, "recent_payments") else []
        )
        members.append(
            {
                "member": member,
                "payments": recent_payments,
                "amount_due": PaymentService.amount_to_catch_up(member, report_date),
            }
        )
        if member.member_type and member.member_type.member_type.lower() == "life":
            total_life += 1

    context = {
        "members": members,
        "report_date": report_date,
        "total_regular": len(members) - total_life,
        "total_life": total_life,
        "total_members": len(members),
        "current_sort": sort_by,
    }
    return render(request, "members/reports/member_report_one_line.html", context)


@staff_member_required
def recent_payments_report_view(request):
    """Recent payments report (last year) with CSV export"""
    one_year_ago = date.today() - timedelta(days=365)

    payments = (
        Payment.objects.filter(date__gte=one_year_ago)
        .select_related("member", "payment_method")
        .order_by("-date")
    )

    if request.GET.get("format") == "csv":
        from ..reports.csv import generate_payments_csv

        return generate_payments_csv(payments)

    context = {
        "payments": payments,
        "report_date": date.today(),
        "start_date": one_year_ago,
    }
    return render(request, "members/reports/recent_payments.html", context)


@staff_member_required
def newsletter_export_view(request):
    """Generate Excel export of active members for newsletter distribution"""
    active_members = Member.objects.filter(status="active").order_by("member_id")

    from ..reports.excel import generate_newsletter_excel

    return generate_newsletter_excel(active_members)


@staff_member_required
def new_member_export_view(request):
    """
    Generate Excel export of new members (active members who joined within date range).

    GET: Display date range selection form
    POST: Validate dates and generate Excel export
    """
    today = date.today()
    min_date = today - timedelta(days=180)  # 6 months ago

    if request.method == "POST":
        # Get form data
        start_date_str = request.POST.get("start_date")
        end_date_str = request.POST.get("end_date")

        form_errors = {}
        validation_errors = []

        # Validate dates are provided
        if not start_date_str:
            form_errors["start_date"] = "Start date is required."
        if not end_date_str:
            form_errors["end_date"] = "End date is required."

        if form_errors:
            context = {
                "today": today,
                "min_date": min_date,
                "form_errors": form_errors,
                "start_date": start_date_str or "",
                "end_date": end_date_str or "",
            }
            return render(request, "members/reports/new_member_export.html", context)

        # Parse dates
        try:
            start_date = date.fromisoformat(start_date_str)
            end_date = date.fromisoformat(end_date_str)
        except ValueError:
            form_errors["start_date"] = "Invalid date format."
            context = {
                "today": today,
                "min_date": min_date,
                "form_errors": form_errors,
                "start_date": start_date_str,
                "end_date": end_date_str,
            }
            return render(request, "members/reports/new_member_export.html", context)

        # Server-side validation
        # Check start date is not more than 6 months ago
        if start_date < min_date:
            validation_errors.append("Start date cannot be more than 6 months ago.")
            form_errors["start_date"] = "Start date cannot be more than 6 months ago."

        # Check end date is not in the future
        if end_date > today:
            validation_errors.append("End date cannot exceed today.")
            form_errors["end_date"] = "End date cannot exceed today."

        # Check end date is not before start date
        if end_date < start_date:
            validation_errors.append("End date must be on or after start date.")
            form_errors["end_date"] = "End date must be on or after start date."

        # If validation errors, return form with errors
        if form_errors or validation_errors:
            context = {
                "today": today,
                "min_date": min_date,
                "form_errors": form_errors,
                "start_date": start_date_str,
                "end_date": end_date_str,
            }
            if validation_errors:
                messages.error(request, " ".join(validation_errors))
            return render(request, "members/reports/new_member_export.html", context)

        # Validation passed - filter members and generate Excel
        # Filter active members where date_joined is within range
        new_members = Member.objects.filter(
            status="active",
            date_joined__gte=start_date,
            date_joined__lte=end_date,
        ).order_by("member_id")

        # Import and call Excel generation function
        from ..reports.excel import generate_new_member_excel

        return generate_new_member_excel(new_members)

    # GET request - display form
    context = {
        "today": today,
        "min_date": min_date,
        "start_date": "",
        "end_date": "",
    }
    return render(request, "members/reports/new_member_export.html", context)


def milestone_falls_in_range(milestone_date, start_date, end_date, current_year=None):
    """
    Check if milestone date (month/day) falls within selected range THIS YEAR.

    Args:
        milestone_date: Original milestone date (can be any year)
        start_date: Start date of the range
        end_date: End date of the range
        current_year: Year to use for milestone date (defaults to today's year)

    Returns:
        bool: True if milestone date (this year) falls within range, False otherwise
    """
    if current_year is None:
        current_year = date.today().year

    # Extract month and day from milestone_date
    milestone_month = milestone_date.month
    milestone_day = milestone_date.day

    # Handle leap year dates (Feb 29) - use Feb 28 in non-leap years
    try:
        milestone_this_year = date(current_year, milestone_month, milestone_day)
    except ValueError:
        # Leap year date in non-leap year - use Feb 28
        milestone_this_year = date(current_year, 2, 28)

    # Check if milestone date (this year) falls within selected range
    return start_date <= milestone_this_year <= end_date


@staff_member_required
def milestone_export_view(request):
    """
    Generate Excel export of active members whose milestone dates fall within date range.

    GET: Display date range selection form
    POST: Validate dates and generate Excel export
    """
    today = date.today()
    min_date = today - timedelta(days=180)  # 6 months ago
    max_date = today + timedelta(days=180)  # 6 months from today
    end_date_default = today + timedelta(days=30)  # Default: 30 days from today

    if request.method == "POST":
        # Get form data
        start_date_str = request.POST.get("start_date")
        end_date_str = request.POST.get("end_date")

        form_errors = {}
        validation_errors = []

        # Validate dates are provided
        if not start_date_str:
            form_errors["start_date"] = "Start date is required."
        if not end_date_str:
            form_errors["end_date"] = "End date is required."

        if form_errors:
            context = {
                "today": today,
                "min_date": min_date,
                "max_date": max_date,
                "end_date_default": end_date_default,
                "form_errors": form_errors,
                "start_date": start_date_str or "",
                "end_date": end_date_str or "",
            }
            return render(request, "members/reports/milestone_export.html", context)

        # Parse dates
        try:
            start_date = date.fromisoformat(start_date_str)
            end_date = date.fromisoformat(end_date_str)
        except ValueError:
            form_errors["start_date"] = "Invalid date format."
            context = {
                "today": today,
                "min_date": min_date,
                "max_date": max_date,
                "end_date_default": end_date_default,
                "form_errors": form_errors,
                "start_date": start_date_str,
                "end_date": end_date_str,
            }
            return render(request, "members/reports/milestone_export.html", context)

        # Server-side validation
        # Check start date is not more than 6 months ago
        if start_date < min_date:
            validation_errors.append("Start date cannot be more than 6 months ago.")
            form_errors["start_date"] = "Start date cannot be more than 6 months ago."

        # Check start date is not more than 6 months in the future
        if start_date > max_date:
            validation_errors.append(
                "Start date cannot be more than 6 months in the future."
            )
            form_errors["start_date"] = (
                "Start date cannot be more than 6 months in the future."
            )

        # Check end date is not more than 6 months ago
        if end_date < min_date:
            validation_errors.append("End date cannot be more than 6 months ago.")
            form_errors["end_date"] = "End date cannot be more than 6 months ago."

        # Check end date is not more than 6 months in the future
        if end_date > max_date:
            validation_errors.append(
                "End date cannot be more than 6 months in the future."
            )
            form_errors["end_date"] = (
                "End date cannot be more than 6 months in the future."
            )

        # Check end date is not before start date
        if end_date < start_date:
            validation_errors.append("End date must be on or after start date.")
            form_errors["end_date"] = "End date must be on or after start date."

        # If validation errors, return form with errors
        if form_errors or validation_errors:
            context = {
                "today": today,
                "min_date": min_date,
                "max_date": max_date,
                "end_date_default": end_date_default,
                "form_errors": form_errors,
                "start_date": start_date_str,
                "end_date": end_date_str,
            }
            if validation_errors:
                messages.error(request, " ".join(validation_errors))
            return render(request, "members/reports/milestone_export.html", context)

        # Validation passed - filter members by milestone dates falling in range THIS YEAR
        # Get all active members with milestone dates
        active_members_with_milestones = Member.objects.filter(
            status="active",
            milestone_date__isnull=False,
        )

        # Filter members whose milestone date (this year) falls within selected range
        current_year = today.year
        filtered_members = [
            member
            for member in active_members_with_milestones
            if milestone_falls_in_range(
                member.milestone_date, start_date, end_date, current_year
            )
        ]

        # Order by member_id
        filtered_members.sort(key=lambda m: m.member_id or 0)

        # Import and call Excel generation function
        from ..reports.excel import generate_milestone_excel

        return generate_milestone_excel(filtered_members)

    # GET request - display form
    context = {
        "today": today,
        "min_date": min_date,
        "max_date": max_date,
        "end_date_default": end_date_default,
        "start_date": "",
        "end_date": "",
    }
    return render(request, "members/reports/milestone_export.html", context)


@staff_member_required
def deactivate_expired_members_report_view(request):
    """
    Reports view for reviewing and deactivating expired members.

    GET: Display list of eligible members with checkboxes
    POST: Deactivate selected members
    """
    if request.method == "POST":
        # Handle deactivation
        member_uuids = request.POST.getlist("member_uuids")

        if not member_uuids:
            messages.warning(request, "No members selected for deactivation.")
            return redirect("members:deactivate_expired_members")

        # Get members and validate they're still eligible
        members = Member.objects.filter(member_uuid__in=member_uuids, status="active")

        deactivated_count = 0
        errors = []

        with transaction.atomic():
            for member in members:
                try:
                    # Double-check eligibility before deactivating
                    if member.is_expired_for_deactivation():
                        # Check for payments after expiration
                        has_payment_after = member.payments.filter(
                            date__gt=member.expiration_date
                        ).exists()

                        if not has_payment_after:
                            member.deactivate()
                            deactivated_count += 1
                        else:
                            errors.append(
                                f"{member.full_name} has a payment after expiration"
                            )
                    else:
                        errors.append(f"{member.full_name} is not expired 90+ days")
                except DatabaseError as e:
                    errors.append(f"Error deactivating {member.full_name}: {e!s}")

        if deactivated_count > 0:
            messages.success(
                request, f"Successfully deactivated {deactivated_count} member(s)."
            )

        if errors:
            for error in errors:
                messages.error(request, error)

        return redirect("members:deactivate_expired_members")

    # GET request - display list
    eligible_members = Member.objects.get_expired_without_payment()

    # Calculate days expired for each member
    members_with_info = []
    for member in eligible_members:
        members_with_info.append(
            {
                "member": member,
                "days_expired": member.days_expired(),
                "last_payment_date": member.last_payment_date,
            }
        )

    # Sort by days expired (most expired first)
    members_with_info.sort(key=lambda x: x["days_expired"], reverse=True)

    context = {
        "members": members_with_info,
        "total_count": len(members_with_info),
        "title": "Deactivate Expired Members",
    }

    return render(request, "members/reports/deactivate_expired.html", context)


@staff_member_required
def expires_two_months_export_view(request):
    """
    Generate Excel export of active members whose expiration dates are 60+ days ago.

    GET: Display simple export page
    POST: Generate Excel export
    """
    if request.method == "POST":
        # Calculate date threshold (60 days ago)
        today = date.today()
        sixty_days_ago = today - timedelta(days=60)

        # Filter active members expired 60+ days ago
        members = Member.objects.filter(
            status="active",
            expiration_date__lte=sixty_days_ago,
        ).order_by("member_id")

        # Generate Excel export
        return generate_expires_two_months_excel(members)

    # GET request - display simple export page
    return render(request, "members/reports/expires_two_months_export.html")


MONTH_NAMES = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def _posted_date_range(post, today):
    """Return (start, end, error) for a report date form."""
    try:
        start = date.fromisoformat(post.get("start_date", ""))
        end = date.fromisoformat(post.get("end_date", ""))
    except ValueError:
        return None, None, "Enter a valid start and end date."
    if end < start:
        return start, end, "End date must be on or after the start date."
    if end > today:
        return start, end, "End date cannot be after today."
    return start, end, None


def _members_for_badges(start, end):
    return Member.objects.filter(
        Q(date_joined__range=(start, end)) | Q(date_reactivated__range=(start, end)),
        status="active",
        member_id__isnull=False,
    ).order_by("last_name", "first_name")


def _badge_pdf_response(members, start, end, inline=False):
    pdf = generate_badges_pdf(members)
    filename = f"badges_{start.isoformat()}_{end.isoformat()}.pdf"
    disposition = "inline" if inline else "attachment"
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = f'{disposition}; filename="{filename}"'
    if inline:
        response["X-Frame-Options"] = "SAMEORIGIN"
    return response


@staff_member_required
def badges_view(request):
    """Preview and print Avery L4787 badges for members who joined or were reactivated in a date range."""
    today = date.today()
    start_date = today - timedelta(days=30)
    end_date = today
    badges = None

    if request.method == "GET" and request.GET.get("format") == "pdf":
        start_date, end_date, error = _posted_date_range(request.GET, today)
        if error:
            messages.error(request, error)
        else:
            members = _members_for_badges(start_date, end_date)
            if members:
                return _badge_pdf_response(members, start_date, end_date, inline=True)
            messages.warning(
                request, "No new or reactivated members in that date range."
            )

    elif request.method == "POST":
        start_date, end_date, error = _posted_date_range(request.POST, today)
        if error:
            messages.error(request, error)
        else:
            members = _members_for_badges(start_date, end_date)
            if not members:
                messages.warning(
                    request, "No new or reactivated members in that date range."
                )
            elif request.POST.get("action") == "generate":
                return _badge_pdf_response(members, start_date, end_date)
            else:
                badges = [
                    badge_content(m.first_name, m.last_name, m.member_id, m.date_joined)
                    for m in members
                ]

    return render(
        request,
        "members/reports/badges.html",
        {
            "today": today,
            "start_date": start_date,
            "end_date": end_date,
            "badges": badges,
        },
    )


def _board_summary_pdf_response(start, end, today, inline=False):
    summary = board_summary_data(start, end, today)
    pdf = generate_board_summary_pdf(summary)
    filename = f"board_summary_{start.isoformat()}_{end.isoformat()}.pdf"
    disposition = "inline" if inline else "attachment"
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = f'{disposition}; filename="{filename}"'
    if inline:
        response["X-Frame-Options"] = "SAMEORIGIN"
    return response


def _board_periods(today):
    end = today.replace(day=1) - timedelta(days=1)
    start = end.replace(day=1)
    periods = {}
    for key, label in (
        ("1", "Previous month"),
        ("2", "Previous 2 months"),
        ("3", "Previous 3 months"),
    ):
        periods[key] = (label, start, end)
        start = (start - timedelta(days=1)).replace(day=1)
    periods["ytd"] = ("Year to date", today.replace(month=1, day=1), today)
    return periods


@staff_member_required
def board_summary_view(request):
    """Preview the previous calendar month by default, using San Jose dates."""
    today = timezone.localdate(timezone=ZoneInfo("America/Los_Angeles"))
    periods = _board_periods(today)
    inline = request.method == "GET" and request.GET.get("format") == "pdf"
    period = (
        request.POST.get("period", "custom")
        if request.method == "POST" or inline
        else "1"
    )
    error = None
    if period in periods:
        _, start_date, end_date = periods[period]
    else:
        period = "custom"
        start_date, end_date, error = _posted_date_range(
            request.GET if inline else request.POST, today
        )

    if error:
        messages.error(request, error)
    elif inline or request.POST.get("action") == "generate":
        return _board_summary_pdf_response(start_date, end_date, today, inline=inline)

    return render(
        request,
        "members/reports/board_summary.html",
        {
            "today": today,
            "start_date": start_date,
            "end_date": end_date,
            "periods": periods,
            "period": period,
            "show_preview": not error,
        },
    )


@staff_member_required
def address_labels_view(request):
    """Preview and generate PDF address labels for milestone members."""
    today = date.today()
    context = {
        "months": [(i, name) for i, name in enumerate(MONTH_NAMES, 1)],
        "default_month": today.month,
    }

    if request.method == "POST":
        try:
            month = int(request.POST.get("month", 0))
            if not 1 <= month <= 12:
                raise ValueError
        except (ValueError, TypeError):
            messages.error(request, "Please select a valid month.")
            return redirect("members:address_labels")

        action = request.POST.get("action", "preview")
        month_name = MONTH_NAMES[month - 1]

        all_members = (
            Member.objects.filter(
                status="active",
                milestone_date__isnull=False,
                milestone_date__month=month,
            )
            .annotate(ms_day=ExtractDay("milestone_date"))
            .order_by("ms_day", "last_name", "first_name")
        )

        with_address = [m for m in all_members if m.home_address.strip()]
        without_address = [m for m in all_members if not m.home_address.strip()]

        if action == "generate":
            if not with_address:
                messages.warning(
                    request, f"No members with addresses for {month_name}."
                )
                return redirect("members:address_labels")

            from ..reports.address_labels import generate_address_labels_pdf

            return generate_address_labels_pdf(with_address, month_name, today.year)

        # Preview
        if not with_address and not without_address:
            messages.warning(
                request, f"No active members have milestones in {month_name}."
            )
            return redirect("members:address_labels")

        context.update(
            {
                "with_address": with_address,
                "without_address": without_address,
                "selected_month": month,
                "selected_month_name": month_name,
                "default_month": month,
            }
        )

    return render(request, "members/reports/address_labels.html", context)


@staff_member_required
def csv_backup_export_view(request):
    """CSV backup export: schema page with ZIP download (CSVs + schema JSON)."""
    if request.GET.get("download") == "zip":
        response = HttpResponse(
            build_csv_backup_zip(),
            content_type="application/zip",
        )
        response["Content-Disposition"] = (
            f'attachment; filename="csv_backup_{date.today().isoformat()}.zip"'
        )
        return response
    return render(
        request,
        "members/reports/csv_backup_export.html",
        {"schema": get_export_schema()},
    )
