"""Load the sample data, with the PDFs its works point at. Local development only."""

from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.files.storage import default_storage
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

FILES_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "files"
UPLOAD_DIR = "uploads/samples"


class Command(BaseCommand):
    help = (
        "Load the lookups and sample_data fixtures and copy the sample works' "
        "PDFs into storage. Refuses to run with DEBUG off."
    )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError(
                "Sample data is for local development only, and DEBUG is off."
            )
        call_command("loaddata", "lookups", "sample_data", verbosity=0)
        files = sorted(FILES_DIR.glob("*.pdf"))
        for path in files:
            name = f"{UPLOAD_DIR}/{path.name}"
            default_storage.delete(name)  # replace an earlier copy, don't rename
            with path.open("rb") as f:
                default_storage.save(name, File(f))
        self.stdout.write(
            self.style.SUCCESS(f"Loaded the sample data and {len(files)} sample PDFs.")
        )
