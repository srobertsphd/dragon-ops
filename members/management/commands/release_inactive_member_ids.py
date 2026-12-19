from django.core.management.base import BaseCommand

from members.models import Member


class Command(BaseCommand):
    help = (
        "Release member_id from inactive or deceased members. Dry-run unless --apply."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Release held IDs. Without this flag, only list the records.",
        )

    def handle(self, *args, **options):
        members = list(
            Member.objects.filter(member_id__isnull=False)
            .exclude(status="active")
            .order_by("member_id")
        )
        if not members:
            self.stdout.write(
                "No inactive or deceased members are holding a member ID."
            )
            return

        for member in members:
            self.stdout.write(
                f"{member.full_name} status={member.status} "
                f"member_id={member.member_id} preferred={member.preferred_member_id}"
            )

        if not options["apply"]:
            self.stdout.write(f"Dry-run: {len(members)} member(s) would release an ID.")
            return

        for member in members:
            member.save()
        self.stdout.write(f"Released IDs for {len(members)} member(s).")
