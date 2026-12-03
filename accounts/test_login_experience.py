"""Login UX on feature/user-login-experience: auth-aware nav bar, the
review_work permission, Profile.is_reviewer, and the password reset flow."""

from pathlib import Path

import pytest
from django.contrib.auth.models import Permission, User
from django.contrib.auth.tokens import default_token_generator
from django.contrib.contenttypes.models import ContentType
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from works.models import Work

from .models import Profile

ACCOUNTS_TEMPLATES = Path(__file__).resolve().parent / "templates"


def make_user(username="ada", password="pw-123456", **extra):
    return User.objects.create_user(username=username, password=password, **extra)


def grant_review(user):
    user.user_permissions.add(Permission.objects.get(codename="review_work"))
    # Permissions are cached on the instance; refetch so has_perm sees the grant.
    return User.objects.get(pk=user.pk)


def template_origin(response, name):
    """Path of the file that was actually loaded for template `name`."""
    for template in response.templates:
        if template.name == name:
            return Path(template.origin.name)
    raise AssertionError(f"{name} was not rendered")


class ReviewPermissionTests(TestCase):
    def test_review_work_permission_exists_on_work(self):
        perm = Permission.objects.get(codename="review_work")
        self.assertEqual(perm.content_type, ContentType.objects.get_for_model(Work))
        self.assertEqual(perm.name, "Can review works")

    def test_regular_user_lacks_permission(self):
        self.assertFalse(make_user().has_perm("works.review_work"))

    def test_granted_user_has_permission(self):
        self.assertTrue(grant_review(make_user()).has_perm("works.review_work"))

    def test_superuser_has_permission(self):
        admin = User.objects.create_superuser("root", "root@example.com", "pw")
        self.assertTrue(admin.has_perm("works.review_work"))


class ProfileIsReviewerTests(TestCase):
    def test_defaults_to_false(self):
        self.assertIs(Profile.objects.create(user=make_user()).is_reviewer, False)

    def test_can_be_set(self):
        profile = Profile.objects.create(user=make_user(), is_reviewer=True)
        profile.refresh_from_db()
        self.assertIs(profile.is_reviewer, True)


class NavBarTests(TestCase):
    """base.html shows links based on login state and the review_work perm."""

    signup = f'href="{reverse("accounts:signup")}"'
    login = f'href="{reverse("accounts:login")}"'
    logout = f'action="{reverse("accounts:logout")}"'
    submit = f'href="{reverse("submit_a_work")}"'
    review = f'href="{reverse("reviewer")}"'

    def get_home(self, user=None):
        if user is not None:
            self.client.force_login(user)
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        return response

    def assert_links(self, response, shown, hidden):
        for link in shown:
            with self.subTest(shown=link):
                self.assertContains(response, link)
        for link in hidden:
            with self.subTest(hidden=link):
                self.assertNotContains(response, link)

    def test_anonymous(self):
        self.assert_links(
            self.get_home(),
            shown=[self.signup, self.login],
            hidden=[self.logout, self.submit, self.review],
        )

    def test_logged_in_without_review_permission(self):
        self.assert_links(
            self.get_home(make_user()),
            shown=[self.logout, self.submit],
            hidden=[self.signup, self.login, self.review],
        )

    def test_logged_in_with_review_permission(self):
        self.assert_links(
            self.get_home(grant_review(make_user())),
            shown=[self.logout, self.submit, self.review],
            hidden=[self.signup, self.login],
        )

    def test_superuser_sees_review(self):
        admin = User.objects.create_superuser("root", "root@example.com", "pw")
        self.assertContains(self.get_home(admin), self.review)

    def test_is_reviewer_flag_alone_does_not_show_review(self):
        # Visibility is driven by the permission, not Profile.is_reviewer.
        user = make_user()
        Profile.objects.create(user=user, is_reviewer=True)
        self.assertNotContains(self.get_home(user), self.review)

    def test_sign_out_button_logs_out(self):
        self.client.force_login(make_user())
        response = self.client.post(reverse("accounts:logout"), follow=True)
        self.assertRedirects(response, reverse("home"))
        self.assertContains(response, self.login)
        self.assertNotContains(response, self.logout)


class ReviewerPageAccessTests(TestCase):
    url = reverse("reviewer")

    def test_reviewer_can_open_page(self):
        self.client.force_login(grant_review(make_user()))
        self.assertEqual(self.client.get(self.url).status_code, 200)

    @pytest.mark.xfail(
        reason="reviewer_view has no permission check; only the nav link is hidden",
        strict=True,
    )
    def test_anonymous_is_denied(self):
        self.assertNotEqual(self.client.get(self.url).status_code, 200)

    @pytest.mark.xfail(
        reason="reviewer_view has no permission check; only the nav link is hidden",
        strict=True,
    )
    def test_user_without_permission_is_denied(self):
        self.client.force_login(make_user())
        self.assertNotEqual(self.client.get(self.url).status_code, 200)


class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = make_user(email="ada@example.com")

    def test_urls(self):
        self.assertEqual(
            reverse("accounts:password_reset"), "/accounts/password_reset/"
        )
        self.assertEqual(
            reverse("accounts:password_reset_done"), "/accounts/password_reset/done/"
        )
        self.assertEqual(
            reverse("accounts:password_reset_complete"), "/accounts/reset/done/"
        )

    def test_form_page_renders(self):
        response = self.client.get(reverse("accounts:password_reset"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="email"')

    def test_done_page_renders(self):
        response = self.client.get(reverse("accounts:password_reset_done"))
        self.assertEqual(response.status_code, 200)

    @pytest.mark.xfail(
        reason="URLs are namespaced 'accounts:' but PasswordResetView and the email "
        "template reverse un-namespaced names -> NoReverseMatch",
        strict=True,
    )
    def test_submit_sends_email_and_redirects(self):
        response = self.client.post(
            reverse("accounts:password_reset"), {"email": "ada@example.com"}
        )
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["ada@example.com"])
        self.assertIn("/accounts/reset/", mail.outbox[0].body)

    @pytest.mark.xfail(
        reason="PasswordResetConfirmView redirects to un-namespaced "
        "'password_reset_complete' -> NoReverseMatch",
        strict=True,
    )
    def test_confirm_with_valid_link_changes_password(self):
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = default_token_generator.make_token(self.user)
        url = reverse("accounts:password_reset_confirm", args=[uid, token])
        response = self.client.get(url, follow=True)  # redirects to set-password
        new = "New-Password-2026"
        response = self.client.post(
            response.redirect_chain[-1][0],
            {"new_password1": new, "new_password2": new},
        )
        self.assertRedirects(response, reverse("accounts:password_reset_complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(new))

    def test_confirm_with_invalid_link_does_not_offer_form(self):
        url = reverse("accounts:password_reset_confirm", args=["bad", "bad-token"])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["validlink"])
        self.assertNotContains(response, 'name="new_password1"')


class PasswordResetTemplateTests(TestCase):
    """The project's own reset templates should be the ones rendered."""

    @pytest.mark.xfail(
        reason="django.contrib.admin precedes accounts in INSTALLED_APPS, so "
        "admin's registration/ templates shadow the accounts ones",
        strict=True,
    )
    def test_done_page_uses_accounts_template(self):
        response = self.client.get(reverse("accounts:password_reset_done"))
        origin = template_origin(response, "registration/password_reset_done.html")
        self.assertTrue(origin.is_relative_to(ACCOUNTS_TEMPLATES), origin)

    @pytest.mark.xfail(
        reason="django.contrib.admin precedes accounts in INSTALLED_APPS, so "
        "admin's registration/ templates shadow the accounts ones",
        strict=True,
    )
    def test_invalid_link_uses_accounts_template(self):
        url = reverse("accounts:password_reset_confirm", args=["bad", "bad-token"])
        self.assertContains(self.client.get(url), "Password reset failed")

    @pytest.mark.xfail(
        reason="PasswordResetView renders registration/password_reset_form.html; "
        "the branch adds registration/password_reset.html",
        strict=True,
    )
    def test_form_template_name_matches_view(self):
        self.assertTrue(
            (ACCOUNTS_TEMPLATES / "registration/password_reset_form.html").exists()
        )
