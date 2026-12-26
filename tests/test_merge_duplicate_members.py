"""merge_duplicate_members moves payments, keeps one record, and skips mismatches."""

import json
from datetime import date
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command

from members.models import Member, MemberType, Payment, PaymentMethod


@pytest.fixture
def member_type(db):
    return MemberType.objects.create(
        member_type="Regular", member_dues=Decimal("30.00"), num_months=1
    )


@pytest.fixture
def payment_method(db):
    return PaymentMethod.objects.create(payment_method="Cash")


def _member(member_type, **kwargs):
    values = {
        "first_name": "Pat",
        "last_name": "Keep",
        "member_type": member_type,
        "status": "inactive",
        "expiration_date": date(2026, 12, 31),
        "date_joined": date(2024, 1, 1),
        "email": "pat@example.com",
    }
    values.update(kwargs)
    return Member.objects.create(**values)


def _payment(member, payment_method, day):
    return Payment.objects.create(
        member=member,
        payment_method=payment_method,
        amount=Decimal("20.00"),
        date=day,
    )


def _write_decisions(path, keep, remove, payments, fields, move):
    expected = {}
    for member in [keep, *remove]:
        ids = list(member.payments.order_by("id").values_list("id", flat=True))
        expected[str(member.member_uuid)] = {"count": len(ids), "ids": ids}
    path.write_text(
        json.dumps(
            {
                "groups": [
                    {
                        "id": "pat",
                        "keep": str(keep.member_uuid),
                        "remove": [str(m.member_uuid) for m in remove],
                        "move_payments": move,
                        "expected_payments": expected,
                        "fields": fields,
                    }
                ]
            }
        )
    )
    return str(path)


def _run(*args):
    out = StringIO()
    call_command("merge_duplicate_members", *args, stdout=out)
    return out.getvalue()


def _fields(keep, **overrides):
    fields = {
        "first_name": keep.first_name,
        "last_name": keep.last_name,
        "email": keep.email,
        "member_type_id": keep.member_type_id,
        "status": keep.status,
        "member_id": keep.member_id,
        "preferred_member_id": keep.preferred_member_id,
        "expiration_date": str(keep.expiration_date),
        "milestone_date": str(keep.milestone_date) if keep.milestone_date else None,
        "date_joined": str(keep.date_joined),
        "date_inactivated": (
            str(keep.date_inactivated) if keep.date_inactivated else None
        ),
        "date_reactivated": (
            str(keep.date_reactivated) if keep.date_reactivated else None
        ),
        "home_address": keep.home_address,
        "home_city": keep.home_city,
        "home_state": keep.home_state,
        "home_zip": keep.home_zip,
        "home_phone": keep.home_phone,
    }
    fields.update(overrides)
    return fields


@pytest.mark.django_db
def test_payment_move(tmp_path, member_type, payment_method):
    keep = _member(member_type)
    extra = _member(member_type, first_name="Pat", last_name="Extra")
    payment = _payment(extra, payment_method, date(2025, 6, 13))
    path = _write_decisions(
        tmp_path / "decisions.json",
        keep,
        [extra],
        None,
        _fields(keep),
        [payment.id],
    )
    out = _run("--decisions", path, "--apply", "--rollback", str(tmp_path / "rb.json"))
    assert "Merged 1, skipped 0, not found 0." in out
    payment.refresh_from_db()
    assert payment.member_id == keep.member_uuid
    assert not Member.objects.filter(member_uuid=extra.member_uuid).exists()
    assert keep.payments.count() == 1


@pytest.mark.django_db
def test_oldest_join_date(tmp_path, member_type):
    keep = _member(member_type, date_joined=date(2024, 6, 1))
    extra = _member(member_type, last_name="Extra", date_joined=date(2018, 6, 25))
    path = _write_decisions(
        tmp_path / "decisions.json",
        keep,
        [extra],
        None,
        _fields(keep, date_joined="2018-06-25"),
        [],
    )
    _run("--decisions", path, "--apply", "--rollback", str(tmp_path / "rb.json"))
    keep.refresh_from_db()
    assert keep.date_joined == date(2018, 6, 25)


@pytest.mark.django_db
def test_active_status_wins(tmp_path, member_type):
    keep = _member(member_type, status="active", member_id=441, preferred_member_id=441)
    extra = _member(member_type, last_name="Extra", status="inactive")
    path = _write_decisions(
        tmp_path / "decisions.json",
        keep,
        [extra],
        None,
        _fields(keep, status="active", member_id=441),
        [],
    )
    _run("--decisions", path, "--apply", "--rollback", str(tmp_path / "rb.json"))
    keep.refresh_from_db()
    assert keep.status == "active"
    assert keep.member_id == 441
    assert not Member.objects.filter(member_uuid=extra.member_uuid).exists()


@pytest.mark.django_db
def test_dry_run_writes_nothing(tmp_path, member_type, payment_method):
    keep = _member(member_type, date_joined=date(2024, 6, 1))
    extra = _member(member_type, last_name="Extra")
    payment = _payment(extra, payment_method, date(2025, 6, 13))
    path = _write_decisions(
        tmp_path / "decisions.json",
        keep,
        [extra],
        None,
        _fields(keep, date_joined="2018-06-25"),
        [payment.id],
    )
    out = _run("--decisions", path)
    assert "Dry-run: would merge 1, skipped 0, not found 0." in out
    keep.refresh_from_db()
    extra.refresh_from_db()
    payment.refresh_from_db()
    assert keep.date_joined == date(2024, 6, 1)
    assert payment.member_id == extra.member_uuid
    assert Member.objects.filter(member_uuid=extra.member_uuid).exists()


@pytest.mark.django_db
def test_snapshot_mismatch_skip(tmp_path, member_type, payment_method):
    keep = _member(member_type)
    extra = _member(member_type, last_name="Extra")
    path = _write_decisions(
        tmp_path / "decisions.json",
        keep,
        [extra],
        None,
        _fields(keep),
        [],
    )
    _payment(extra, payment_method, date(2026, 1, 1))
    out = _run("--decisions", path, "--apply", "--rollback", str(tmp_path / "rb.json"))
    assert "Merged 0, skipped 1, not found 0." in out
    extra.refresh_from_db()
    assert extra.payments.count() == 1
