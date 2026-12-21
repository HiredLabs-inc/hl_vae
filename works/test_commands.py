"""The load_sample_data command loads the sample works with their files."""

import io
import shutil
import tempfile

from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from .forms import WorkForm
from .management.commands.load_sample_data import FILES_DIR
from .models import Work


class LoadSampleDataTests(TestCase):
    def setUp(self):
        media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media_root, ignore_errors=True)
        settings = override_settings(DEBUG=True, MEDIA_ROOT=media_root)
        settings.enable()
        self.addCleanup(settings.disable)

    def load(self):
        call_command("load_sample_data", stdout=io.StringIO())

    def test_every_sample_work_has_its_file(self):
        self.load()
        works = Work.objects.all()
        self.assertTrue(works.exists())
        for work in works:
            with self.subTest(work=work.title):
                self.assertTrue(default_storage.exists(work.file.name))
                with work.file.open() as f:
                    self.assertEqual(f.read(5), b"%PDF-")

    def test_every_committed_file_is_used(self):
        self.load()
        used = {
            name.rsplit("/", 1)[1]
            for name in Work.objects.values_list("file", flat=True)
        }
        self.assertEqual(used, {p.name for p in FILES_DIR.glob("*.pdf")})

    def test_loading_twice_keeps_the_same_names(self):
        self.load()
        self.load()
        for work in Work.objects.all():
            with self.subTest(work=work.title):
                self.assertTrue(default_storage.exists(work.file.name))
        self.assertEqual(
            len(default_storage.listdir("uploads/samples")[1]),
            len(list(FILES_DIR.glob("*.pdf"))),
        )

    def test_sample_files_pass_the_upload_checks(self):
        for path in FILES_DIR.glob("*.pdf"):
            with self.subTest(file=path.name):
                upload = SimpleUploadedFile(path.name, path.read_bytes())
                form = WorkForm({"title": "Sample"}, {"file": upload})
                self.assertNotIn("file", form.errors)

    @override_settings(DEBUG=False)
    def test_refuses_with_debug_off(self):
        with self.assertRaisesMessage(CommandError, "local development only"):
            self.load()
        self.assertFalse(Work.objects.exists())
