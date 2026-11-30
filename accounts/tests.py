"""User accounts: Profile model, registration form, signup/login/logout views."""

import pytest
from django.contrib.auth.models import User
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from works.models import Author

from .forms import UserPasswordChangeForm, UserPasswordResetForm, UserRegistrationForm
from .models import Profile

SIGNUP_DATA = {
    "username": "ada",
    "first_name": "Ada",
    "last_name": "Lovelace",
    "email": "ada@example.com",
    "password1": "Analytical-Engine-1843",
    "password2": "Analytical-Engine-1843",
}


def make_user(username="ada", password="pw-123456"):
    return User.objects.create_user(username=username, password=password)


class ProfileModelTests(TestCase):
    def test_str_is_username(self):
        profile = Profile.objects.create(user=make_user())
        self.assertEqual(str(profile), "ada")

    def test_one_profile_per_user(self):
        user = make_user()
        Profile.objects.create(user=user)
        with self.assertRaises(IntegrityError):
            Profile.objects.create(user=user)

    def test_deleting_user_deletes_profile_and_author(self):
        user = make_user()
        Author.objects.create(name=Profile.objects.create(user=user))
        user.delete()
        self.assertFalse(Profile.objects.exists())
        self.assertFalse(Author.objects.exists())

    def test_ordered_by_user_pk(self):
        first, second = make_user("first"), make_user("second")
        p2 = Profile.objects.create(user=second)
        p1 = Profile.objects.create(user=first)
        self.assertEqual(list(Profile.objects.all()), [p1, p2])


class UserRegistrationFormTests(TestCase):
    def test_valid_data_creates_user(self):
        form = UserRegistrationForm(data=SIGNUP_DATA)
        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()
        self.assertEqual(user.first_name, "Ada")
        self.assertEqual(user.last_name, "Lovelace")
        self.assertEqual(user.email, "ada@example.com")
        self.assertTrue(user.check_password(SIGNUP_DATA["password1"]))

    def test_name_and_email_required(self):
        for field in ("first_name", "last_name", "email"):
            with self.subTest(field=field):
                form = UserRegistrationForm(data={**SIGNUP_DATA, field: ""})
                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)

    def test_invalid_email(self):
        form = UserRegistrationForm(data={**SIGNUP_DATA, "email": "not-an-email"})
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_password_mismatch(self):
        form = UserRegistrationForm(data={**SIGNUP_DATA, "password2": "different-1"})
        self.assertFalse(form.is_valid())
        self.assertIn("password2", form.errors)

    def test_duplicate_username(self):
        make_user("ada")
        form = UserRegistrationForm(data=SIGNUP_DATA)
        self.assertFalse(form.is_valid())
        self.assertIn("username", form.errors)

    def test_field_order(self):
        self.assertEqual(
            list(UserRegistrationForm().fields),
            ["username", "first_name", "last_name", "email", "password1", "password2"],
        )


class PasswordFormTests(TestCase):
    def test_password_change_form(self):
        user = make_user(password="old-pw-123456")
        new = "New-Password-2026"
        form = UserPasswordChangeForm(
            user,
            data={
                "old_password": "old-pw-123456",
                "new_password1": new,
                "new_password2": new,
            },
        )
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        user.refresh_from_db()
        self.assertTrue(user.check_password(new))

    def test_password_reset_form_requires_valid_email(self):
        self.assertTrue(UserPasswordResetForm(data={"email": "a@b.com"}).is_valid())
        self.assertFalse(UserPasswordResetForm(data={"email": "nope"}).is_valid())


class SignupViewTests(TestCase):
    url = reverse("accounts:signup")

    def test_url(self):
        self.assertEqual(self.url, "/accounts/signup/")

    def test_get_renders_form(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "registration/signup.html")
        self.assertIsInstance(response.context["signup_form"], UserRegistrationForm)

    def test_valid_post_creates_user_and_redirects_home(self):
        response = self.client.post(self.url, SIGNUP_DATA)
        self.assertRedirects(response, reverse("home"))
        self.assertTrue(User.objects.filter(username="ada").exists())

    def test_invalid_post_rerenders_with_errors(self):
        response = self.client.post(self.url, {**SIGNUP_DATA, "password2": "x"})
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "registration/signup.html")
        self.assertTrue(response.context["signup_form"].errors)
        self.assertFalse(User.objects.exists())


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.user = make_user(password="pw-123456")

    def test_settings(self):
        from django.conf import settings

        self.assertEqual(settings.LOGIN_URL, "accounts:login")
        self.assertEqual(settings.LOGIN_REDIRECT_URL, "home")
        self.assertEqual(settings.LOGOUT_REDIRECT_URL, "home")

    def test_login_page_renders(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "registration/login.html")
        self.assertContains(response, "<h2>Login</h2>", html=True)

    def test_login_page_when_authenticated(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("accounts:login"))
        self.assertContains(response, "You are already logged in.")

    def test_login_success_redirects_home(self):
        response = self.client.post(
            reverse("accounts:login"), {"username": "ada", "password": "pw-123456"}
        )
        self.assertRedirects(response, reverse("home"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_login_honours_next(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "ada", "password": "pw-123456", "next": "/about/"},
        )
        self.assertRedirects(response, "/about/")

    def test_login_failure_shows_error(self):
        response = self.client.post(
            reverse("accounts:login"), {"username": "ada", "password": "wrong"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please enter a correct username and password")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_redirects_home(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, reverse("home"))
        self.assertNotIn("_auth_user_id", self.client.session)


class ProfileViewTests(TestCase):
    url = reverse("accounts:profile_view")

    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={self.url}")

    @pytest.mark.xfail(
        reason="accounts/profile_view.html template does not exist yet", strict=True
    )
    def test_renders_for_logged_in_user(self):
        user = make_user()
        Profile.objects.create(user=user)
        self.client.force_login(user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)


class NavLinksTests(TestCase):
    def test_base_template_has_account_links(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, f'href="{reverse("accounts:signup")}"')
        self.assertContains(response, f'href="{reverse("accounts:login")}"')
        self.assertContains(response, f'action="{reverse("accounts:logout")}"')
