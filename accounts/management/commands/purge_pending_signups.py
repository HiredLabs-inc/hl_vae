"""Delete abandoned signups (DES-012).

A PendingSignup that was never completed and was created more than --days ago
(30 by default) is deleted. Completed rows are kept as a record.
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import PendingSignup


class Command(BaseCommand):
    help = "Delete uncompleted signups older than --days (default 30)."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30)
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="List the rows that would be deleted and change nothing.",
        )

    def handle(self, *args, days, dry_run, **options):
        cutoff = timezone.now() - timedelta(days=days)
        rows = PendingSignup.objects.filter(
            completed_at__isnull=True, created_at__lt=cutoff
        ).order_by("created_at")
        if dry_run:
            for row in rows:
                self.stdout.write(f"{row.email}  created {row.created_at:%Y-%m-%d}")
            self.stdout.write(f"Would delete {rows.count()} pending signup(s).")
            return
        count, _ = rows.delete()
        self.stdout.write(f"Deleted {count} pending signup(s).")
