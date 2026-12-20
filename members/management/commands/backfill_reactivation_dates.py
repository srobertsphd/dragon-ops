import csv
from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction

from members.models import Member


class Command(BaseCommand):
    help = (
        "Restore original date_joined and set date_reactivated from a CSV. "
        "Dry-run unless --apply."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--csv",
            default="data/reactivation_backfill.csv",
            help="CSV with member_uuid, original_date_joined, date_reactivated.",
        )
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Write the changes. Without this flag, only report them.",
        )
        parser.add_argument(
            "--revert",
            action="store_true",
            help="Undo a previous --apply from the same CSV.",
        )

    def handle(self, *args, **options):
        with open(options["csv"], newline="") as f:
            rows = list(csv.DictReader(f))

        revert = options["revert"]
        updated = skipped = not_found = 0
        with transaction.atomic():
            for row in rows:
                original = date.fromisoformat(row["original_date_joined"])
                reactivated = date.fromisoformat(row["date_reactivated"])
                member = Member.objects.filter(member_uuid=row["member_uuid"]).first()
                if member is None:
                    not_found += 1
                    self.stdout.write(f"Not found: {row['member_uuid']}")
                    continue

                # Both dates must match, so a member reactivated again since the
                # CSV was built keeps their newer date_reactivated.
                if revert:
                    expected = (original, reactivated)
                    new = (reactivated, None)
                else:
                    expected = (reactivated, None)
                    new = (original, reactivated)
                current = (member.date_joined, member.date_reactivated)
                if current != expected:
                    skipped += 1
                    self.stdout.write(
                        f"Skipped: {member.full_name} date_joined={current[0]} "
                        f"date_reactivated={current[1]}"
                    )
                    continue

                updated += 1
                self.stdout.write(
                    f"{member.full_name}: date_joined {current[0]} -> {new[0]}, "
                    f"date_reactivated {current[1]} -> {new[1]}"
                )
                if options["apply"]:
                    member.date_joined, member.date_reactivated = new
                    member.save(
                        update_fields=["date_joined", "date_reactivated", "updated_at"]
                    )

        prefix = "Updated" if options["apply"] else "Dry-run: would update"
        self.stdout.write(
            f"{prefix} {updated}, skipped {skipped}, not found {not_found}."
        )
