"""backfill_reactivation_dates restores date_joined and sets date_reactivated."""

import uuid
from datetime import date
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command

from members.models import Member, MemberType

ORIGINAL = date(2015, 8, 9)
REACTIVATED = date(2026, 7, 16)


@pytest.fixture
def member(db):
    member_type = MemberType.objects.create(
        member_type="Regular", member_dues=Decimal("30.00"), num_months=1
    )
    return Member.objects.create(
        first_name="Karl",
        last_name="Dearstyne",
        member_type=member_type,
        member_id=125,
        status="active",
        expiration_date=date(2026, 12, 31),
        date_joined=REACTIVATED,
    )


@pytest.fixture
def csv_path(tmp_path, member):
    path = tmp_path / "backfill.csv"
    path.write_text(
        "member_uuid,original_date_joined,date_reactivated,source\n"
        f"{member.member_uuid},{ORIGINAL},{REACTIVATED},backup\n"
    )
    return str(path)


def _run(*args):
    out = StringIO()
    call_command("backfill_reactivation_dates", *args, stdout=out)
    return out.getvalue()


def _dates(member):
    member.refresh_from_db()
    return member.date_joined, member.date_reactivated


@pytest.mark.django_db
def test_dry_run_writes_nothing(member, csv_path):
    out = _run("--csv", csv_path)
    assert "Dry-run: would update 1, skipped 0, not found 0." in out
    assert _dates(member) == (REACTIVATED, None)


@pytest.mark.django_db
def test_apply_restores_join_date(member, csv_path):
    out = _run("--csv", csv_path, "--apply")
    assert "Updated 1, skipped 0, not found 0." in out
    assert _dates(member) == (ORIGINAL, REACTIVATED)


@pytest.mark.django_db
def test_apply_twice_skips(member, csv_path):
    _run("--csv", csv_path, "--apply")
    out = _run("--csv", csv_path, "--apply")
    assert "Updated 0, skipped 1, not found 0." in out
    assert _dates(member) == (ORIGINAL, REACTIVATED)


@pytest.mark.django_db
def test_changed_join_date_is_skipped(member, csv_path):
    member.date_joined = date(2026, 8, 1)
    member.save()
    out = _run("--csv", csv_path, "--apply")
    assert "Skipped: Karl Dearstyne" in out
    assert _dates(member) == (date(2026, 8, 1), None)


@pytest.mark.django_db
def test_reactivated_again_is_skipped(member, csv_path):
    member.date_reactivated = date(2026, 12, 1)
    member.save()
    out = _run("--csv", csv_path, "--apply")
    assert "Updated 0, skipped 1, not found 0." in out
    assert _dates(member) == (REACTIVATED, date(2026, 12, 1))


@pytest.mark.django_db
def test_missing_member_is_not_found(tmp_path, db):
    path = tmp_path / "backfill.csv"
    path.write_text(
        "member_uuid,original_date_joined,date_reactivated,source\n"
        f"{uuid.uuid4()},{ORIGINAL},{REACTIVATED},backup\n"
    )
    assert "Updated 0, skipped 0, not found 1." in _run("--csv", str(path), "--apply")


@pytest.mark.django_db
def test_revert_undoes_apply(member, csv_path):
    _run("--csv", csv_path, "--apply")
    out = _run("--csv", csv_path, "--revert", "--apply")
    assert "Updated 1, skipped 0, not found 0." in out
    assert _dates(member) == (REACTIVATED, None)
