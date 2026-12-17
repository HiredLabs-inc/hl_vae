"""DES-011: dimension tables."""

from allauth.account.models import EmailAddress
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings

from accounts.models import Profile

from .models import (
    Discipline,
    Institution,
    Publication,
    Subject,
    Topic,
    Work,
    WorkType,
)

NAMED_MODELS = [WorkType, Institution, Publication, Subject, Discipline]


class DimensionTableStrTests(TestCase):
    def test_named_models_str(self):
        for model in NAMED_MODELS:
            with self.subTest(model=model.__name__):
                obj = model.objects.create(name="Example")
                self.assertEqual(str(obj), f"Example {obj.id}")

    def test_topic_str(self):
        topic = Topic.objects.create(
            subject=Subject.objects.create(name="Civil Engineering"),
            discipline=Discipline.objects.create(name="Engineering"),
        )
        self.assertEqual(str(topic), f"Engineering , Civil Engineering , #{topic.id}")


def make_profile(username="ada"):
    # accounts creates the Profile with the User (DES-012).
    return User.objects.create_user(username=username).profile


def make_work(**fields):
    if "author" not in fields:
        fields["author"] = make_profile()
    fields.setdefault("file", "uploads/paper.pdf")
    return Work.objects.create(**fields)


class WorkTests(TestCase):
    def test_work_str(self):
        self.assertEqual(str(make_work(title="On Engines")), "Title: On Engines")

    def test_work_defaults(self):
        work = make_work(title="Draft")
        self.assertIs(work.is_published, False)
        self.assertIs(work.is_approved, False)
        self.assertEqual(work.link, None)

    def test_author_is_profile(self):
        profile = make_profile()
        work = make_work(title="Draft", author=profile)
        work.refresh_from_db()
        self.assertIsInstance(work.author, Profile)
        self.assertEqual(work.author, profile)
        self.assertEqual(list(profile.work_set.all()), [work])

    def test_deleting_profile_deletes_works(self):
        profile = make_profile()
        make_work(title="Draft", author=profile)
        profile.delete()
        self.assertFalse(Work.objects.exists())

    def test_file_is_required(self):
        field = Work._meta.get_field("file")
        self.assertFalse(field.blank)
        self.assertFalse(field.null)
        self.assertEqual(field.upload_to, "uploads/")

    def test_link_is_optional(self):
        field = Work._meta.get_field("link")
        self.assertTrue(field.blank)
        self.assertTrue(field.null)

    def test_ordered_by_title(self):
        profile = make_profile()
        make_work(title="Zebra", author=profile, file="uploads/z.pdf")
        make_work(title="Apple", author=profile, file="uploads/a.pdf")
        titles = list(Work.objects.values_list("title", flat=True))
        self.assertEqual(titles, ["Apple", "Zebra"])

    def test_review_work_permission_declared(self):
        self.assertIn(("review_work", "Can review works"), Work._meta.permissions)


class ProfileOrderingTests(TestCase):
    def test_profiles_ordered_by_last_then_first_name(self):
        for username, first, last in [
            ("c", "Cy", "Young"),
            ("b", "Bo", "Adams"),
            ("a", "Al", "Adams"),
        ]:
            User.objects.create_user(
                username=username, first_name=first, last_name=last
            )
        names = [str(p) for p in Profile.objects.all()]
        self.assertEqual(names, ["a", "b", "c"])


class LookupsFixtureTests(TestCase):
    def test_loads_only_lookup_tables_and_can_be_reloaded(self):
        call_command("loaddata", "lookups", verbosity=0)
        call_command("loaddata", "lookups", verbosity=0)

        for model in (WorkType, Institution, Publication):
            with self.subTest(model=model.__name__):
                self.assertTrue(model.objects.exists())
        for model in (User, Profile, Work, Topic, Subject, Discipline):
            with self.subTest(model=model.__name__):
                self.assertFalse(model.objects.exists())


class SampleDataFixtureTests(TestCase):
    # The fixture stores PBKDF2 hashes; test settings only enable MD5.
    @override_settings(
        PASSWORD_HASHERS=["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
    )
    def test_loads_on_lookups_and_can_be_reloaded(self):
        for _ in range(2):
            call_command("loaddata", "lookups", "sample_data", verbosity=0)

        users = User.objects.all()
        self.assertEqual(users.count(), 3)
        for user in users:
            with self.subTest(user=user.username):
                self.assertTrue(Profile.objects.filter(user=user).exists())
                self.assertTrue(
                    EmailAddress.objects.filter(
                        user=user, email=user.email, verified=True, primary=True
                    ).exists()
                )
                self.assertTrue(user.check_password("password"))
        self.assertTrue(User.objects.get(username="admin@example.com").is_superuser)
        self.assertGreaterEqual(Work.objects.filter(is_approved=True).count(), 3)
        self.assertTrue(Work.objects.filter(is_approved=False).exists())
