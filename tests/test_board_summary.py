import re
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.test import Client
from reportlab.lib.pagesizes import letter

from members.models import Member, MemberType, Payment, PaymentMethod
from members.reports.board_summary import board_summary_data, generate_board_summary_pdf


def _page_count(pdf):
    return len(re.findall(rb"/Type\s*/Page(?!s)", pdf))


def _media_box(pdf):
    match = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", pdf)
    return float(match.group(1)), float(match.group(2))


def _summary(**overrides):
    data = {
        "report_date": date(2026, 10, 3),
        "start": date(2026, 9, 1),
        "end": date(2026, 9, 30),
        "current_members": 333,
        "new_members": 4,
        "reactivated": 2,
        "rows": [
            {"name": "Regular", "members": 12, "amount": Decimal("240.00")},
            {"name": "Fixed/Income", "members": 8, "amount": Decimal("160.50")},
            {"name": "Life", "members": 0, "amount": Decimal("0.00")},
        ],
        "behind": [
            {"name": "Current", "count": 300},
            {"name": "1–30 days", "count": 20},
            {"name": "31–60 days", "count": 8},
            {"name": "61+ days", "count": 5},
        ],
        "tenure": [
            {"name": "Under 1 year", "count": 20},
            {"name": "1–2 years", "count": 40},
            {"name": "3–5 years", "count": 80},
            {"name": "6–10 years", "count": 90},
            {"name": "Over 10 years", "count": 103},
        ],
        "total_members": 20,
        "total_amount": Decimal("400.50"),
    }
    data.update(overrides)
    return data


@pytest.mark.unit
class TestBoardSummaryPdf:
    def test_pdf_is_one_letter_portrait_page(self):
        pdf = generate_board_summary_pdf(_summary())
        width, height = _media_box(pdf)
        assert abs(width - letter[0]) < 1
        assert abs(height - letter[1]) < 1
        assert height > width
        assert _page_count(pdf) == 1

    def test_pdf_includes_heading_types_and_amounts(self):
        pdf = generate_board_summary_pdf(_summary())
        assert b"Board Summary Report" in pdf
        assert b"Active members" in pdf
        assert b"Membership Health" in pdf
        assert b"As of October 3, 2026" in pdf
        assert b"Dues status" in pdf
        assert b"90.1%" in pdf
        assert b"61+ days" in pdf
        assert b"Membership tenure" in pdf
        assert b"October 3, 2026" in pdf
        assert b"September 1, 2026 through September 30, 2026" in pdf
        assert b"Regular" in pdf
        assert b"Fixed/Income" in pdf
        assert b"$240.00" in pdf
        assert b"$160.50" in pdf
        assert b"$400.50" in pdf
        assert b"Upcoming renewals" not in pdf
        assert b"/Subtype /Image" in pdf
        assert b"Dues current" in pdf
        assert b"Past due" in pdf and b"(33)" in pdf
        assert b"31+ days overdue" in pdf and b"(13)" in pdf
        assert b"Monthly dues" not in pdf
        assert b"Dues by payment method" not in pdf

    def test_banner_with_no_active_members(self):
        summary = _summary(current_members=0)
        for row in summary["behind"] + summary["tenure"]:
            row["count"] = 0
        pdf = generate_board_summary_pdf(summary)
        assert b"N/A" in pdf
        assert _page_count(pdf) == 1

    def test_many_types_stay_on_one_page(self):
        rows = [
            {"name": f"Type {n}", "members": n, "amount": Decimal("10.00")}
            for n in range(1, 13)
        ]
        pdf = generate_board_summary_pdf(
            _summary(
                rows=rows,
                total_members=78,
                total_amount=Decimal("120.00"),
            )
        )
        assert _page_count(pdf) == 1
        assert all(row["name"].encode() in pdf for row in rows)
        assert b"$120.00" in pdf


@pytest.mark.django_db
@pytest.mark.integration
class TestBoardSummaryData:
    @pytest.fixture
    def payment_method(self, db):
        return PaymentMethod.objects.create(payment_method="Board Cash")

    def _type(self, name, dues="20.00"):
        return MemberType.objects.create(
            member_type=name,
            member_dues=Decimal(dues),
            num_months=1,
        )

    def _member(
        self,
        member_type,
        first,
        member_id,
        status="active",
        expiration=date(2026, 12, 31),
        joined=date(2020, 1, 1),
        reactivated=None,
    ):
        return Member.objects.create(
            member_id=member_id,
            first_name=first,
            last_name="Board",
            member_type=member_type,
            status=status,
            expiration_date=expiration,
            date_joined=joined,
            date_reactivated=reactivated,
        )

    def _pay(self, member, method, amount, paid_on):
        return Payment.objects.create(
            member=member,
            payment_method=method,
            amount=amount,
            date=paid_on,
            receipt_number=f"B{member.member_id or 0}{paid_on.strftime('%m%d')}{amount}",
        )

    def test_groups_dues_and_counts_people_once(self, payment_method):
        regular = self._type("ZZ Board Regular")
        fixed = self._type("ZZ Board Fixed")
        life = self._type("ZZ Board Life")
        active_before = Member.objects.filter(status="active").count()

        payer = self._member(regular, "Ann", 9101)
        self._member(regular, "Bea", 9102)
        self._member(fixed, "Cal", 9103)
        self._member(life, "Dee", 9104, status="inactive")
        inactive_payer = self._member(fixed, "Eve", None, status="inactive")

        start = date(1991, 6, 1)
        end = date(1991, 6, 30)
        self._pay(payer, payment_method, Decimal("20.00"), date(1991, 6, 1))
        self._pay(payer, payment_method, Decimal("15.00"), date(1991, 6, 30))
        self._pay(payer, payment_method, Decimal("100.00"), date(1991, 5, 31))
        self._pay(inactive_payer, payment_method, Decimal("40.00"), date(1991, 6, 15))

        data = board_summary_data(start, end, date(2026, 10, 3))
        by_name = {row["name"]: row for row in data["rows"]}

        assert by_name["ZZ Board Regular"]["members"] == 1
        assert by_name["ZZ Board Regular"]["amount"] == Decimal("35.00")
        assert by_name["ZZ Board Fixed"]["members"] == 1
        assert by_name["ZZ Board Fixed"]["amount"] == Decimal("40.00")
        assert by_name["ZZ Board Life"]["members"] == 0
        assert by_name["ZZ Board Life"]["amount"] == Decimal("0.00")
        assert data["current_members"] == active_before + 3
        assert data["total_amount"] >= Decimal("75.00")
        assert data["report_date"] == date(2026, 10, 3)

    def test_new_reactivated_behind_and_tenure(self, payment_method):
        regular = self._type("ZZ Board Health", dues="30.00")
        today = date(2026, 10, 3)
        start = date(2026, 9, 1)
        end = date(2026, 9, 30)
        self._member(
            regular,
            "New",
            9201,
            joined=date(2026, 9, 10),
            expiration=date(2026, 10, 31),
        )
        self._member(
            regular,
            "Back",
            9202,
            joined=date(2018, 1, 1),
            reactivated=date(2026, 9, 12),
            expiration=date(2026, 9, 20),
        )
        self._member(
            regular,
            "Late",
            9203,
            joined=date(2014, 10, 3),
            expiration=date(2026, 8, 15),
        )
        self._member(
            regular,
            "Old",
            9204,
            status="inactive",
            joined=date(2026, 9, 2),
            reactivated=date(2026, 9, 3),
            expiration=date(2026, 6, 30),
        )

        self._member(regular, "Overdue", 9205, expiration=today - timedelta(days=100))
        data = board_summary_data(start, end, today)
        behind = {row["name"]: row["count"] for row in data["behind"]}
        tenure = {row["name"]: row["count"] for row in data["tenure"]}

        assert data["new_members"] >= 1
        assert data["reactivated"] >= 1
        assert behind["1–30 days"] >= 1
        assert behind["31–60 days"] >= 1
        assert behind["61+ days"] >= 1
        assert tenure["Under 1 year"] >= 1
        assert tenure["6–10 years"] >= 1


@pytest.mark.django_db
@pytest.mark.integration
class TestBoardSummaryView:
    @pytest.fixture
    def client(self, db):
        User.objects.create_user(
            username="boardadmin", password="testpass", is_staff=True
        )
        client = Client()
        client.login(username="boardadmin", password="testpass")
        return client

    def test_page_requires_login(self, db):
        response = Client().get("/reports/board-summary/")
        assert response.status_code == 302

    def test_reports_page_links_to_board_summary(self, client):
        response = client.get("/reports/")
        assert response.status_code == 200
        assert b"Board Summary Report" in response.content
        assert b"/reports/board-summary/" in response.content
        assert b"btn-dark" in response.content

    @patch("members.views.reports.timezone.localdate", return_value=date(2027, 1, 7))
    def test_previous_month_previews_on_open(self, localdate, client):
        response = client.get("/reports/board-summary/")
        assert response.status_code == 200
        assert response.context["start_date"] == date(2026, 12, 1)
        assert response.context["end_date"] == date(2026, 12, 31)
        assert (
            b"format=pdf&amp;start_date=2026-12-01&amp;end_date=2026-12-31"
            in response.content
        )
        assert b"Download PDF" in response.content
        assert b'id="custom-dates" hidden disabled' in response.content

    @pytest.mark.parametrize(
        "period, start, end",
        [
            ("1", "2024-02-01", "2024-02-29"),
            ("2", "2024-01-01", "2024-02-29"),
            ("3", "2023-12-01", "2024-02-29"),
            ("ytd", "2024-01-01", "2024-03-07"),
        ],
    )
    def test_calendar_periods(self, client, period, start, end):
        with patch(
            "members.views.reports.timezone.localdate", return_value=date(2024, 3, 7)
        ):
            response = client.post(
                "/reports/board-summary/", {"action": "preview", "period": period}
            )
        assert response.context["period"] == period
        assert f"start_date={start}&amp;end_date={end}".encode() in response.content
        assert f'name="start_date" value="{start}"'.encode() in response.content
        assert f'name="end_date" value="{end}"'.encode() in response.content

    def test_end_date_before_start_is_rejected(self, client):
        response = client.post(
            "/reports/board-summary/",
            {"action": "preview", "start_date": "2026-05-02", "end_date": "2026-05-01"},
        )
        assert response.status_code == 200
        assert not response.context["show_preview"]
        assert b"End date must be on or after the start date." in response.content

    def test_end_date_after_today_is_rejected(self, client):
        tomorrow = date.today() + timedelta(days=1)
        response = client.post(
            "/reports/board-summary/",
            {
                "action": "preview",
                "start_date": date.today().isoformat(),
                "end_date": tomorrow.isoformat(),
            },
        )
        assert response.status_code == 200
        assert not response.context["show_preview"]
        assert b"End date cannot be after today." in response.content

    def test_preview_and_pdf_for_a_range_with_no_payments(self, client):
        response = client.post(
            "/reports/board-summary/",
            {
                "action": "preview",
                "start_date": "1991-06-01",
                "end_date": "1991-06-30",
            },
        )
        assert response.status_code == 200
        assert response.context["show_preview"]
        assert response.context["period"] == "custom"
        assert b'id="custom-dates" hidden' not in response.content
        assert b"board-summary-preview" in response.content
        assert b"Download PDF" in response.content

        pdf = client.get(
            "/reports/board-summary/",
            {"format": "pdf", "start_date": "1991-06-01", "end_date": "1991-06-30"},
        )
        assert pdf.status_code == 200
        assert pdf["Content-Type"] == "application/pdf"
        assert pdf["Content-Disposition"].startswith("inline;")
        assert _page_count(pdf.content) == 1
        width, height = _media_box(pdf.content)
        assert abs(width - letter[0]) < 1
        assert abs(height - letter[1]) < 1

        download = client.post(
            "/reports/board-summary/",
            {
                "action": "generate",
                "start_date": "1991-06-01",
                "end_date": "1991-06-30",
            },
        )
        assert download.status_code == 200
        assert download["Content-Type"] == "application/pdf"
        assert "attachment;" in download["Content-Disposition"]
        assert b"Board Summary Report" in download.content
        assert _page_count(download.content) == 1
