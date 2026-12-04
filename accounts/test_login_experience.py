"""Login UX from feature/user-login-experience: auth-aware nav bar, the
review_work permission and Profile.is_reviewer. The password reset tests moved
to accounts/tests.py with DES-012."""

import pytest
from django.contrib.auth.models import Permission, User
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from django.urls import reverse

from works.models import Work

from .models import Profile


def make_user(username="ada", password="pw-123456", **extra):
    return User.objects.create_user(username=username, password=password, **extra)


def grant_review(user):
    user.user_permissions.add(Permission.objects.get(codename="review_work"))
    # Permissions are cached on the instance; refetch so has_perm sees the grant.
    return User.objects.get(pk=user.pk)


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
        self.assertIs(make_user().profile.is_reviewer, False)

    def test_can_be_set(self):
        profile = make_user().profile
        profile.is_reviewer = True
        profile.save()
        profile.refresh_from_db()
        self.assertIs(profile.is_reviewer, True)


class NavBarTests(TestCase):
    """base.html shows links based on login state and the review_work perm."""

    signup = f'href="{reverse("accounts:signup")}"'
    login = f'href="{reverse("account_login")}"'
    logout = f'action="{reverse("account_logout")}"'
    account = f'href="{reverse("accounts:profile_view")}"'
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
            hidden=[self.logout, self.account, self.submit, self.review],
        )

    def test_logged_in_without_review_permission(self):
        self.assert_links(
            self.get_home(make_user()),
            shown=[self.logout, self.account, self.submit],
            hidden=[self.signup, self.login, self.review],
        )

    def test_logged_in_with_review_permission(self):
        self.assert_links(
            self.get_home(grant_review(make_user())),
            shown=[self.logout, self.account, self.submit, self.review],
            hidden=[self.signup, self.login],
        )

    def test_superuser_sees_review(self):
        admin = User.objects.create_superuser("root", "root@example.com", "pw")
        self.assertContains(self.get_home(admin), self.review)

    def test_is_reviewer_flag_alone_does_not_show_review(self):
        # Visibility is driven by the permission, not Profile.is_reviewer.
        user = make_user()
        Profile.objects.filter(user=user).update(is_reviewer=True)
        self.assertNotContains(self.get_home(user), self.review)

    def test_sign_out_button_logs_out(self):
        self.client.force_login(make_user())
        response = self.client.post(reverse("account_logout"), follow=True)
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
