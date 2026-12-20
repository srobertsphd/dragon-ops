"""Reactivation keeps date_joined and records date_reactivated."""

import io
import json
import zipfile
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.models import User
from django.test import Client

from members.bulk_restore import bulk_load_from_json
from members.models import Member, MemberType, Payment

JOINED = date(2020, 1, 1)


@pytest.fixture
def member_type(db):
    return MemberType.objects.create(
        member_type="Regular",
        member_dues=Decimal("30.00"),
        num_months=1,
    )


@pytest.fixture
def staff_client(db):
    user = User.objects.create_user(
        username="staffuser", password="testpass", is_staff=True
    )
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def admin_client(db):
    user = User.objects.create_superuser(
        username="adminuser", password="testpass", email="admin@example.com"
    )
    client = Client()
    client.force_login(user)
    return client


def _member(member_type, member_id, status="active", first="Pat", last="Lee", **kw):
    fields = {
        "first_name": first,
        "last_name": last,
        "member_type": member_type,
        "member_id": member_id,
        "preferred_member_id": member_id,
        "status": status,
        "expiration_date": date.today() + timedelta(days=90),
        "date_joined": JOINED,
        "milestone_date": date(2019, 1, 1),
    }
    fields.update(kw)
    return Member.objects.create(**fields)


def _edit_data(**kw):
    data = {
        "first_name": "Pat",
        "last_name": "Lee",
        "member_type": "",
        "member_id": "125",
        "milestone_date": "2019-01-01",
        "date_joined": JOINED.isoformat(),
        "expiration_date": "2026-12-31",
    }
    data.update(kw)
    return data


@pytest.mark.django_db
def test_reactivate_form_prefills_existing_join_date(staff_client, member_type):
    member = _member(member_type, None, status="inactive")
    session = staff_client.session
    session["reactivate_member_uuid"] = str(member.member_uuid)
    session.save()
    staff_client.get("/add/?step=form")
    assert staff_client.session["member_data"]["date_joined"] == "2020-01-01"


@pytest.mark.django_db
def test_admin_make_active_reactivates_inactive_only(admin_client, member_type):
    inactive = _member(member_type, 125, status="inactive")
    active = _member(member_type, 130, first="Ann")
    deceased = _member(member_type, 140, status="deceased", first="Dee")
    response = admin_client.post(
        "/admin/members/member/",
        {
            "action": "make_active",
            "_selected_action": [str(m.pk) for m in (inactive, active, deceased)],
        },
    )
    assert response.status_code == 302
    for m in (inactive, active, deceased):
        m.refresh_from_db()
    assert inactive.status == "active"
    assert inactive.member_id == 125
    assert inactive.date_reactivated == date.today()
    assert inactive.date_joined == JOINED
    assert active.date_reactivated is None
    assert deceased.status == "deceased"
    assert deceased.date_reactivated is None


@pytest.mark.django_db
def test_add_payment_form_refuses_inactive(staff_client, member_type):
    member = _member(member_type, None, status="inactive")
    response = staff_client.get(f"/payments/add/?member={member.member_uuid}")
    assert response.status_code == 302
    assert response.url == f"/{member.member_uuid}/"
    response = staff_client.get(response.url)
    assert "Inactive members must be reactivated first." in response.content.decode()


@pytest.mark.django_db
def test_add_payment_confirm_refuses_inactive(staff_client, member_type):
    member = _member(member_type, None, status="inactive")
    response = staff_client.post(
        "/payments/add/?step=confirm",
        {
            "member_uuid": str(member.member_uuid),
            "amount": "30.00",
            "payment_date": date.today().isoformat(),
            "receipt_number": "R-1",
        },
    )
    assert response.status_code == 302
    assert response.url == f"/{member.member_uuid}/"
    assert Payment.objects.count() == 0


@pytest.mark.django_db
class TestEditMemberReactivationDate:
    def test_field_shown_only_when_set(self, staff_client, member_type):
        member = _member(member_type, 125)
        assert (
            "Last Reactivated"
            not in staff_client.get(f"/edit/{member.member_uuid}/").content.decode()
        )
        member.date_reactivated = date(2026, 6, 1)
        member.save()
        assert (
            "Last Reactivated"
            in staff_client.get(f"/edit/{member.member_uuid}/").content.decode()
        )

    def test_saves_valid_date(self, staff_client, member_type):
        member = _member(member_type, 125, date_reactivated=date(2026, 6, 1))
        staff_client.post(
            f"/edit/{member.member_uuid}/",
            _edit_data(member_type=member_type.pk, date_reactivated="2026-05-01"),
        )
        member.refresh_from_db()
        assert member.date_reactivated == date(2026, 5, 1)

    @pytest.mark.parametrize(
        ("value", "error"),
        [
            ((date.today() + timedelta(days=1)).isoformat(), "cannot be in the future"),
            ("2019-12-31", "cannot be before date joined"),
        ],
    )
    def test_rejects_invalid_date(self, staff_client, member_type, value, error):
        member = _member(member_type, 125, date_reactivated=date(2026, 6, 1))
        response = staff_client.post(
            f"/edit/{member.member_uuid}/",
            _edit_data(member_type=member_type.pk, date_reactivated=value),
        )
        assert error in response.content.decode()
        member.refresh_from_db()
        assert member.date_reactivated == date(2026, 6, 1)

    def test_unchanged_when_not_posted(self, staff_client, member_type):
        member = _member(member_type, 125, date_reactivated=date(2026, 6, 1))
        staff_client.post(
            f"/edit/{member.member_uuid}/",
            _edit_data(member_type=member_type.pk, first_name="Patty"),
        )
        member.refresh_from_db()
        assert member.first_name == "Patty"
        assert member.date_reactivated == date(2026, 6, 1)


@pytest.mark.django_db
@pytest.mark.parametrize("value", ["2026-06-01", None])
def test_bulk_load_restores_date_reactivated(tmp_path, member_type, value):
    fields = {
        "member_id": 125,
        "first_name": "Pat",
        "last_name": "Lee",
        "member_type": member_type.pk,
        "status": "active",
        "expiration_date": "2026-12-31",
        "date_joined": "2020-01-01",
    }
    if value:
        fields["date_reactivated"] = value
    pk = "11111111-1111-1111-1111-111111111111"
    path = tmp_path / "backup.json"
    path.write_text(
        json.dumps([{"model": "members.member", "pk": pk, "fields": fields}])
    )
    bulk_load_from_json(str(path))
    expected = date.fromisoformat(value) if value else None
    assert Member.objects.get(pk=pk).date_reactivated == expected


@pytest.mark.django_db
class TestBadgesIncludeReactivated:
    def _badges(self, staff_client):
        today = date.today()
        return staff_client.post(
            "/reports/badges/",
            {
                "action": "preview",
                "start_date": (today - timedelta(days=30)).isoformat(),
                "end_date": today.isoformat(),
            },
        ).context["badges"]

    def test_joined_or_reactivated_in_range(self, staff_client, member_type):
        today = date.today()
        _member(member_type, 1, first="New", last="Adams", date_joined=today)
        _member(member_type, 2, first="Back", last="Brown", date_reactivated=today)
        _member(member_type, 3, first="Old", last="Clark")
        _member(
            member_type,
            4,
            first="Both",
            last="Davis",
            date_joined=today,
            date_reactivated=today,
        )
        badges = self._badges(staff_client)
        assert [b["name"] for b in badges] == ["New A.", "Back B.", "Both D."]
        assert badges[1]["since"] == "1/1/2020"


@pytest.mark.django_db
def test_search_recent_includes_reactivated(staff_client, member_type):
    today = date.today()
    _member(member_type, 1, first="New", date_joined=today - timedelta(days=5))
    _member(member_type, 2, first="Back", date_reactivated=today)
    _member(member_type, 3, first="Old")
    response = staff_client.get("/search/?recent=30")
    assert [m.first_name for m in response.context["members"]] == ["Back", "New"]
    assert "Reactivated:" in response.content.decode()


@pytest.mark.django_db
def test_csv_backup_includes_date_reactivated(staff_client, member_type):
    _member(member_type, 1, date_reactivated=date(2026, 6, 1))
    response = staff_client.get("/reports/csv-backup/", {"download": "zip"})
    with zipfile.ZipFile(io.BytesIO(response.content)) as zf:
        header, row = zf.read("members.csv").decode().splitlines()[:2]
    columns = header.split(";")
    assert columns.index("date_reactivated") == columns.index("date_inactivated") + 1
    assert row.split(";")[columns.index("date_reactivated")] == "2026-06-01"
