"""Inactive and deceased members must release member_id."""

from datetime import date
from decimal import Decimal
from io import StringIO

import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import Client

from members.models import Member, MemberType
from members.services import MemberService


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


def _member(member_type, member_id, status="active", first="Pat", last="Lee"):
    return Member.objects.create(
        first_name=first,
        last_name=last,
        member_type=member_type,
        member_id=member_id,
        preferred_member_id=member_id,
        status=status,
        expiration_date=date(2026, 12, 31),
        date_joined=date(2020, 1, 1),
        milestone_date=date(2019, 1, 1),
    )


def _leave_id_on_inactive(member):
    Member.objects.filter(pk=member.pk).update(status="inactive")
    member.refresh_from_db()
    return member


@pytest.mark.django_db
def test_save_releases_id_when_status_inactive(member_type):
    member = _member(member_type, 125)
    member.status = "inactive"
    member.save()
    member.refresh_from_db()
    assert member.member_id is None
    assert member.preferred_member_id == 125


@pytest.mark.django_db
def test_deactivate_releases_id(member_type):
    member = _member(member_type, 125)
    member.deactivate()
    member.refresh_from_db()
    assert member.status == "inactive"
    assert member.member_id is None
    assert member.preferred_member_id == 125


@pytest.mark.django_db
def test_admin_make_inactive_releases_id(admin_client, member_type):
    member = _member(member_type, 125)
    response = admin_client.post(
        "/admin/members/member/",
        {"action": "make_inactive", "_selected_action": [str(member.pk)]},
    )
    assert response.status_code == 302
    member.refresh_from_db()
    assert member.status == "inactive"
    assert member.member_id is None
    assert member.preferred_member_id == 125


@pytest.mark.django_db
def test_admin_mark_deceased_releases_id(admin_client, member_type):
    member = _member(member_type, 183)
    response = admin_client.post(
        "/admin/members/member/",
        {"action": "mark_deceased", "_selected_action": [str(member.pk)]},
    )
    assert response.status_code == 302
    member.refresh_from_db()
    assert member.status == "deceased"
    assert member.member_id is None
    assert member.preferred_member_id == 183


@pytest.mark.django_db
def test_leftover_inactive_id_is_not_suggested(member_type):
    member = _leave_id_on_inactive(_member(member_type, 125))
    assert member.member_id == 125
    _, suggested = MemberService.get_suggested_ids(count=200)
    assert 125 not in suggested
    assert Member.objects.is_member_id_available(125) is False


@pytest.mark.django_db
def test_add_member_rejects_leftover_inactive_id(staff_client, member_type):
    _leave_id_on_inactive(_member(member_type, 125))
    response = staff_client.post(
        "/add/?step=confirm",
        {
            "first_name": "Jose",
            "last_name": "Perez",
            "member_type": member_type.pk,
            "member_id": "125",
            "milestone_date": "2020-01-01",
            "date_joined": "2026-12-17",
        },
    )
    assert response.status_code == 200
    assert "already in use" in response.content.decode()
    assert Member.objects.filter(first_name="Jose", last_name="Perez").count() == 0


@pytest.mark.django_db
def test_edit_member_rejects_leftover_inactive_id(staff_client, member_type):
    _leave_id_on_inactive(_member(member_type, 125, first="Jeff", last="Jones"))
    active = _member(member_type, 130, first="Jose", last="Perez")
    response = staff_client.post(
        f"/edit/{active.member_uuid}/",
        {
            "first_name": "Jose",
            "last_name": "Perez",
            "member_type": member_type.pk,
            "member_id": "125",
            "milestone_date": "2019-01-01",
            "date_joined": "2020-01-01",
            "expiration_date": "2026-12-31",
        },
    )
    assert response.status_code == 200
    assert "already in use" in response.content.decode()
    active.refresh_from_db()
    assert active.member_id == 130


@pytest.mark.django_db
def test_release_command_dry_run_and_apply(member_type):
    member = _leave_id_on_inactive(
        _member(member_type, 125, first="Jeff", last="Jones")
    )
    out = StringIO()
    call_command("release_inactive_member_ids", stdout=out)
    member.refresh_from_db()
    assert member.member_id == 125
    assert "Dry-run: 1 member(s) would release an ID." in out.getvalue()

    out = StringIO()
    call_command("release_inactive_member_ids", "--apply", stdout=out)
    member.refresh_from_db()
    assert member.member_id is None
    assert member.preferred_member_id == 125
    assert "Released IDs for 1 member(s)." in out.getvalue()
