import json
from datetime import date, datetime
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from members.models import Member, Payment

DATE_FIELDS = {
    "expiration_date",
    "milestone_date",
    "date_joined",
    "date_inactivated",
    "date_reactivated",
}
MEMBER_FIELDS = [
    "member_uuid",
    "member_id",
    "preferred_member_id",
    "first_name",
    "last_name",
    "email",
    "member_type_id",
    "status",
    "expiration_date",
    "milestone_date",
    "date_joined",
    "date_inactivated",
    "date_reactivated",
    "home_address",
    "home_city",
    "home_state",
    "home_zip",
    "home_phone",
    "created_at",
    "updated_at",
]


def _parse(name, value):
    if value is None or name not in DATE_FIELDS:
        return value
    return date.fromisoformat(value)


def _dump_member(member):
    row = {}
    for name in MEMBER_FIELDS:
        value = getattr(member, name)
        if isinstance(value, (date, datetime)):
            value = value.isoformat()
        elif name == "member_uuid":
            value = str(value)
        row[name] = value
    return row


class Command(BaseCommand):
    help = "Merge confirmed duplicate members. Dry-run unless --apply."

    def add_arguments(self, parser):
        parser.add_argument(
            "--decisions",
            default="data/duplicate_merge_decisions.json",
            help="JSON decision file keyed by member_uuid.",
        )
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Write the changes. Without this flag, only report them.",
        )
        parser.add_argument(
            "--rollback",
            default="",
            help="Rollback file path. Default: data/duplicate_merge_rollback_<timestamp>.json",
        )

    def handle(self, *args, **options):
        with open(options["decisions"]) as f:
            groups = json.load(f)["groups"]

        merged = skipped = not_found = 0
        rollback = {"kept": [], "deleted": [], "payments": []}
        with transaction.atomic():
            for group in groups:
                result = self._merge_group(group, options["apply"], rollback)
                if result == "merged":
                    merged += 1
                elif result == "skipped":
                    skipped += 1
                else:
                    not_found += 1
            if not options["apply"]:
                transaction.set_rollback(True)

        if options["apply"] and merged:
            path = options["rollback"] or (
                "data/duplicate_merge_rollback_"
                f"{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.json"
            )
            Path(path).write_text(json.dumps(rollback, indent=2) + "\n")
            self.stdout.write(f"Rollback file: {path}")

        prefix = "Merged" if options["apply"] else "Dry-run: would merge"
        self.stdout.write(
            f"{prefix} {merged}, skipped {skipped}, not found {not_found}."
        )

    def _merge_group(self, group, apply, rollback):
        keep_uuid = group["keep"]
        remove_uuids = group["remove"]
        members = {
            str(m.member_uuid): m
            for m in Member.objects.filter(member_uuid__in=[keep_uuid, *remove_uuids])
        }
        missing = [u for u in [keep_uuid, *remove_uuids] if u not in members]
        if missing:
            self.stdout.write(f"Not found: {group['id']} {', '.join(missing)}")
            return "not_found"

        for uuid, expected in group["expected_payments"].items():
            ids = list(
                members[uuid].payments.order_by("id").values_list("id", flat=True)
            )
            if len(ids) != expected["count"] or ids != expected["ids"]:
                self.stdout.write(
                    f"Skipped: {group['id']} payment snapshot changed for {uuid}"
                )
                return "skipped"

        keep = members[keep_uuid]
        move_ids = group["move_payments"]
        self.stdout.write(
            f"{group['id']}: keep {keep.full_name} {keep_uuid}, "
            f"remove {len(remove_uuids)}, move {len(move_ids)} payment(s)"
        )
        if not apply:
            return "merged"

        rollback["kept"].append(_dump_member(keep))
        for uuid in remove_uuids:
            rollback["deleted"].append(_dump_member(members[uuid]))
        for payment in Payment.objects.filter(id__in=move_ids):
            rollback["payments"].append(
                {"id": payment.id, "member_uuid": str(payment.member_id)}
            )
            payment.member = keep
            payment.save(update_fields=["member", "updated_at"])

        for name, value in group["fields"].items():
            setattr(keep, name, _parse(name, value))
        keep.save()

        for uuid in remove_uuids:
            members[uuid].delete()
        return "merged"
