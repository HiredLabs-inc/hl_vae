"""Submitting a work credits the logged-in user's Profile, and the reviewer
page is gated by the works.review_work permission."""

import shutil
import tempfile

from django.contrib.auth.models import AnonymousUser, Permission, User
from django.contrib.messages import get_messages
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .forms import MAX_FILE_MB, WorkForm
from .models import Work, WorkType
from .views import is_reviewer

MEDIA_ROOT = tempfile.mkdtemp()


def make_user(username="ada", *, complete=True, reviewer=False):
    names = {"first_name": "Ada", "last_name": "Lovelace"} if complete else {}
    user = User.objects.create_user(username=username, **names)
    if reviewer:
        user.user_permissions.add(Permission.objects.get(codename="review_work"))
        user = User.objects.get(pk=user.pk)  # clear the permission cache
    return user


def message_texts(response):
    return [str(m) for m in get_messages(response.wsgi_request)]


def upload(name="paper.pdf", content=b"%PDF-1.4 test"):
    return SimpleUploadedFile(name, content, "application/pdf")


@override_settings(MEDIA_ROOT=MEDIA_ROOT)
class SubmitAWorkViewTests(TestCase):
    url = reverse("submit_a_work")

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_ROOT, ignore_errors=True)

    def setUp(self):
        self.work_type = WorkType.objects.create(name="Paper")

    def post(self, **overrides):
        data = {"title": "On Engines", "work_type": self.work_type.pk, **overrides}
        data.setdefault("file", upload())
        return self.client.post(self.url, data)

    def test_anonymous_is_sent_to_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(
            response,
            f"{reverse('account_login')}?next={self.url}",
            fetch_redirect_response=False,
        )

    def test_get_renders_multipart_form(self):
        self.client.force_login(make_user())
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "submit_a_work.html")
        self.assertIsInstance(response.context["form"], WorkForm)
        self.assertContains(response, 'enctype="multipart/form-data"')

    def test_valid_post_saves_work_credited_to_profile(self):
        user = make_user()
        self.client.force_login(user)
        response = self.post()
        work = Work.objects.get()
        self.assertRedirects(
            response,
            reverse("submit_a_work_done", args=[work.pk]),
            fetch_redirect_response=False,
        )
        self.assertEqual(work.title, "On Engines")
        self.assertEqual(work.author, user.profile)
        self.assertEqual(work.work_type, self.work_type)
        self.assertTrue(work.file.name.startswith("uploads/paper"))
        self.assertIs(work.is_approved, False)

    def test_incomplete_profile_is_sent_to_profile_edit(self):
        self.client.force_login(make_user(complete=False))
        response = self.post()
        self.assertRedirects(
            response,
            f"{reverse('accounts:profile_edit')}?next=%2Fsubmit_a_work%2F",
            fetch_redirect_response=False,
        )
        self.assertFalse(Work.objects.exists())

    def test_incomplete_profile_get_is_sent_to_profile_edit_with_message(self):
        self.client.force_login(make_user(complete=False))
        response = self.client.get(self.url)
        self.assertRedirects(
            response,
            f"{reverse('accounts:profile_edit')}?next=%2Fsubmit_a_work%2F",
            fetch_redirect_response=False,
        )
        self.assertIn("first and last name", message_texts(response)[0])

    def test_valid_post_shows_confirmation_message_and_page(self):
        self.client.force_login(make_user())
        response = self.client.post(
            self.url,
            {"title": "On Engines", "work_type": self.work_type.pk, "file": upload()},
            follow=True,
        )
        self.assertTemplateUsed(response, "submit_a_work_done.html")
        self.assertContains(response, "\u201cOn Engines\u201d has been submitted")
        self.assertContains(response, "Awaiting review")
        self.assertContains(response, "Ada Lovelace")

    def test_invalid_post_shows_error_message(self):
        self.client.force_login(make_user())
        response = self.post(title="")
        self.assertEqual(
            message_texts(response),
            ["Your work wasn't submitted. Please fix the errors below."],
        )
        self.assertContains(response, 'class="field-error"')

    def test_form_uses_date_pickers(self):
        self.client.force_login(make_user())
        response = self.client.get(self.url)
        self.assertContains(response, 'type="date" name="published_date"')
        self.assertContains(response, 'type="date" name="revised_date"')

    def test_missing_file_rerenders_form_with_error(self):
        self.client.force_login(make_user())
        response = self.post(file="")
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "submit_a_work.html")
        self.assertIn("file", response.context["form"].errors)
        self.assertFalse(Work.objects.exists())

    def test_uploaded_file_is_saved_whole(self):
        self.client.force_login(make_user())
        self.post(file=upload("PAPER.PDF"))
        with Work.objects.get().file.open() as saved:
            self.assertEqual(saved.read(), b"%PDF-1.4 test")

    def test_only_pdfs_are_accepted(self):
        self.client.force_login(make_user())
        for file in (
            upload("paper.docx"),
            upload(content=b"PK renamed Word file"),
        ):
            with self.subTest(name=file.name):
                response = self.post(file=file)
                self.assertEqual(
                    response.context["form"].errors["file"],
                    ["Upload your work as a PDF file."],
                )
        self.assertFalse(Work.objects.exists())

    def test_file_size_limit(self):
        limit = MAX_FILE_MB * 1024 * 1024
        for size, errors in (
            (limit, []),
            (limit + 1, ["This file is too large. The limit is 25 MB."]),
        ):
            with self.subTest(size=size):
                file = upload()
                file.size = size
                form = WorkForm(
                    {"title": "On Engines", "work_type": self.work_type.pk},
                    {"file": file},
                )
                self.assertEqual(form.errors.get("file", []), errors)

    def test_existing_file_is_kept_when_editing(self):
        work = Work(title="On Engines", file="uploads/old.docx")
        form = WorkForm(
            {"title": "On Engines", "work_type": self.work_type.pk}, instance=work
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["file"], "uploads/old.docx")

    def test_file_picker_offers_only_pdfs(self):
        self.client.force_login(make_user())
        response = self.client.get(self.url)
        self.assertContains(response, 'accept=".pdf,application/pdf"')
        self.assertContains(response, "as a PDF of up to 25 MB.")

    def test_missing_title_rerenders_form_with_error(self):
        self.client.force_login(make_user())
        response = self.post(title="")
        self.assertEqual(response.status_code, 200)
        self.assertIn("title", response.context["form"].errors)
        self.assertFalse(Work.objects.exists())

    def test_duplicate_link_is_rejected(self):
        user = make_user()
        self.client.force_login(user)
        link = "https://example.com/paper"
        Work.objects.create(
            title="First", author=user.profile, file="uploads/a.pdf", link=link
        )
        response = self.post(link=link)
        self.assertEqual(response.status_code, 200)
        self.assertIn("link", response.context["form"].errors)
        self.assertEqual(Work.objects.count(), 1)

    def test_author_cannot_be_set_through_form(self):
        self.assertNotIn("author", WorkForm().fields)
        user = make_user()
        other = make_user("bob")
        self.client.force_login(user)
        self.post(author=other.profile.pk)
        self.assertEqual(Work.objects.get().author, user.profile)

    def test_approval_flags_not_on_form(self):
        fields = WorkForm().fields
        self.assertNotIn("is_approved", fields)
        self.assertNotIn("is_published", fields)


class SubmitAWorkDoneViewTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.work = Work.objects.create(
            title="On Engines", author=self.user.profile, file="uploads/a.pdf"
        )
        self.url = reverse("submit_a_work_done", args=[self.work.pk])

    def test_anonymous_is_sent_to_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(
            response,
            f"{reverse('account_login')}?next={self.url}",
            fetch_redirect_response=False,
        )

    def test_author_sees_confirmation(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        file_url = reverse("work_file", args=[self.work.pk])
        self.assertContains(
            response, f'<dd><a href="{file_url}">On Engines</a></dd>', html=True
        )
        self.assertNotContains(response, "/media/")
        self.assertContains(response, f'href="{reverse("submit_a_work")}"')

    def test_other_user_gets_404(self):
        self.client.force_login(make_user("bob"))
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_missing_work_gets_404(self):
        self.client.force_login(self.user)
        url = reverse("submit_a_work_done", args=[self.work.pk + 1])
        self.assertEqual(self.client.get(url).status_code, 404)


class WorkFileViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = make_user()
        cls.visitors = {
            "anonymous": None,
            "other user": make_user("bob"),
            "author": cls.author,
            "reviewer": make_user("rex", reviewer=True),
        }

    def make_work(self, **fields):
        fields.setdefault("file", "uploads/a.pdf")
        return Work.objects.create(
            title="On Engines", author=self.author.profile, **fields
        )

    def get(self, work, user=None):
        self.client.logout()
        if user:
            self.client.force_login(user)
        return self.client.get(reverse("work_file", args=[work.pk]))

    def assert_opens(self, response):
        self.assertRedirects(
            response, "/media/uploads/a.pdf", fetch_redirect_response=False
        )

    def test_approved_file_opens_for_everyone(self):
        work = self.make_work(is_approved=True)
        for name, user in self.visitors.items():
            with self.subTest(visitor=name):
                self.assert_opens(self.get(work, user))

    def test_unapproved_file_opens_only_for_author_and_reviewers(self):
        work = self.make_work()
        for name in ("author", "reviewer"):
            with self.subTest(visitor=name):
                self.assert_opens(self.get(work, self.visitors[name]))
        for name in ("anonymous", "other user"):
            with self.subTest(visitor=name):
                self.assertEqual(self.get(work, self.visitors[name]).status_code, 404)

    def test_missing_work_or_file_gets_404(self):
        work = self.make_work(is_approved=True, file="")
        self.assertEqual(self.get(work).status_code, 404)
        work.pk += 1
        self.assertEqual(self.get(work).status_code, 404)

    def test_redirect_is_not_cached(self):
        response = self.get(self.make_work(is_approved=True))
        self.assertIn("no-store", response["Cache-Control"])

    def test_only_get_and_head_are_allowed(self):
        url = reverse("work_file", args=[self.make_work(is_approved=True).pk])
        self.assert_opens(self.client.head(url))
        self.assertEqual(self.client.post(url).status_code, 405)


class IsReviewerTests(TestCase):
    def test_user_with_permission_passes(self):
        self.assertIs(is_reviewer(make_user(reviewer=True)), True)

    def test_user_without_permission_is_denied(self):
        with self.assertRaises(PermissionDenied):
            is_reviewer(make_user())

    def test_anonymous_is_denied(self):
        with self.assertRaises(PermissionDenied):
            is_reviewer(AnonymousUser())

    def test_reviewer_group_without_permission_is_denied(self):
        # Membership in a group named "Reviewer" no longer grants access.
        user = make_user()
        user.groups.create(name="Reviewer")
        with self.assertRaises(PermissionDenied):
            is_reviewer(user)


class ReviewerViewTests(TestCase):
    url = reverse("reviewer")

    def test_anonymous_is_sent_to_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(
            response,
            f"{reverse('account_login')}?next={self.url}",
            fetch_redirect_response=False,
        )

    def test_user_without_permission_gets_403(self):
        self.client.force_login(make_user())
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_reviewer_sees_page(self):
        self.client.force_login(make_user(reviewer=True))
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "reviewer.html")

    def test_superuser_sees_page(self):
        admin = User.objects.create_superuser("root", "root@example.com", "pw")
        self.client.force_login(admin)
        self.assertEqual(self.client.get(self.url).status_code, 200)


class WorksViewTests(TestCase):
    def test_has_no_dummy_data(self):
        response = self.client.get(reverse("works"))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("work_number_1", response.context)
        self.assertContains(
            response, "<p>Lorem ipsum dolor sit amet, consectetur adipiscing elit.</p>"
        )
