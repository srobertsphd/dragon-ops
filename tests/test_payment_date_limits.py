"""Payment dates must fall in an allowed window so typos like year 0026 are rejected."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.models import User
from django.test import Client

from members.models import Member, MemberType, Payment, PaymentMethod
from members.utils import (
    EDIT_PAYMENT_EARLIEST,
    earliest_new_payment_date,
    payment_date_error,
)


class TestPaymentDateError:
    def test_today_allowed(self):
        assert payment_date_error(date.today(), earliest_new_payment_date()) is None

    def test_earliest_allowed(self):
        earliest = earliest_new_payment_date()
        assert payment_date_error(earliest, earliest) is None

    def test_day_before_earliest_rejected(self):
        earliest = earliest_new_payment_date()
        assert payment_date_error(earliest - timedelta(days=1), earliest)

    def test_future_rejected(self):
        tomorrow = date.today() + timedelta(days=1)
        assert payment_date_error(tomorrow, earliest_new_payment_date())

    def test_year_0026_rejected_even_for_edit(self):
        assert payment_date_error(date(26, 4, 26), EDIT_PAYMENT_EARLIEST)

    def test_1962_allowed_for_edit(self):
        assert payment_date_error(date(1962, 5, 15), EDIT_PAYMENT_EARLIEST) is None


@pytest.mark.django_db
class TestPaymentDateViews:
    @pytest.fixture
    def staff_client(self, db):
        User.objects.create_user(username="staff", password="pw", is_staff=True)
        client = Client()
        client.login(username="staff", password="pw")
        return client

    @pytest.fixture
    def member_type(self, db):
        return MemberType.objects.create(
            member_type="Regular", member_dues=Decimal("30.00"), num_months=1
        )

    @pytest.fixture
    def payment_method(self, db):
        return PaymentMethod.objects.create(payment_method="Cash")

    @pytest.fixture
    def member(self, db, member_type):
        return Member.objects.create(
            first_name="Ed",
            last_name="Test",
            member_type=member_type,
            status="active",
            expiration_date=date.today(),
            date_joined=date(2010, 1, 1),
        )

    def _payment_data(self, payment_method, payment_date):
        return {
            "amount": "30.00",
            "payment_date": payment_date,
            "payment_method": str(payment_method.pk),
            "receipt_number": "R-1",
        }

    def test_add_payment_rejects_year_0026(self, staff_client, member, payment_method):
        data = self._payment_data(payment_method, "0026-04-26")
        data["member_uuid"] = str(member.member_uuid)
        response = staff_client.post("/payments/add/?step=confirm", data, follow=True)
        assert "Check the year" in response.content.decode()
        assert "payment_data" not in staff_client.session

    def test_add_payment_form_sets_min_and_max(self, staff_client, member):
        response = staff_client.get(
            f"/payments/add/?step=form&member={member.member_uuid}"
        )
        content = response.content.decode()
        assert f'min="{earliest_new_payment_date().isoformat()}"' in content
        assert f'max="{date.today().isoformat()}"' in content

    def test_new_member_payment_rejects_old_date(
        self, staff_client, member_type, payment_method
    ):
        session = staff_client.session
        session["member_data"] = {"member_type_id": str(member_type.pk)}
        session.save()
        too_old = (earliest_new_payment_date() - timedelta(days=1)).isoformat()
        response = staff_client.post(
            "/add/?step=payment",
            self._payment_data(payment_method, too_old),
        )
        assert response.status_code == 302
        assert response.url == "/add/?step=payment"
        assert "payment_data" not in staff_client.session

    def test_edit_payment_keeps_1962_date(self, staff_client, member, payment_method):
        payment = Payment.objects.create(
            member=member,
            payment_method=payment_method,
            amount=Decimal("1000.00"),
            date=date(1962, 5, 15),
            receipt_number="222222",
        )
        staff_client.post(
            f"/payments/edit/{payment.pk}/",
            self._payment_data(payment_method, "1962-05-15"),
        )
        payment.refresh_from_db()
        assert payment.receipt_number == "R-1"

    def test_edit_payment_rejects_year_0026(self, staff_client, member, payment_method):
        payment = Payment.objects.create(
            member=member,
            payment_method=payment_method,
            amount=Decimal("100.00"),
            date=date(2026, 4, 26),
            receipt_number="596604",
        )
        response = staff_client.post(
            f"/payments/edit/{payment.pk}/",
            self._payment_data(payment_method, "0026-04-26"),
        )
        assert "Check the year" in response.content.decode()
        payment.refresh_from_db()
        assert payment.date == date(2026, 4, 26)
