"""Accounts (DES-012): email-first signup, login by email or code, logout,
password reset, the Profile and its banner, and purge_pending_signups."""

import re
import smtplib
from datetime import timedelta
from io import StringIO
from unittest import mock

from allauth.account import app_settings as account_settings
from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth.models import User
from django.core import mail, signing
from django.core.cache import cache
from django.core.management import call_command
from django.db import IntegrityError
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from works.models import Work

from . import signup, turnstile
from .adapter import AccountAdapter
from .models import PendingSignup, Profile

PASSWORD = "Analytical-Engine-1843"
TOKEN = {turnstile.RESPONSE_FIELD: "widget-token"}


def make_user(email="ada@example.com", password=PASSWORD, **extra):
    """A user as signup creates one: username = email, verified EmailAddress."""
    user = User.objects.create_user(
        username=email, email=email, password=password, **extra
    )
    EmailAddress.objects.create(user=user, email=email, verified=True, primary=True)
    return user


def link_in(message):
    return re.search(r"https?://\S+", message.body).group(0)


class AccountsTestCase(TestCase):
    """Turnstile passes unless a test says otherwise; rate limits start empty."""

    def setUp(self):
        cache.clear()  # allauth keeps rate-limit counters in the cache
        patcher = mock.patch.object(turnstile, "verify", return_value=True)
        self.verify = patcher.start()
        self.addCleanup(patcher.stop)


# --- Settings and URLs -------------------------------------------------------


class SettingsTests(TestCase):
    def test_login_settings(self):
        self.assertEqual(settings.LOGIN_URL, "account_login")
        self.assertEqual(settings.LOGIN_REDIRECT_URL, "home")
        self.assertEqual(settings.LOGOUT_REDIRECT_URL, "home")
        self.assertEqual(settings.ACCOUNT_LOGIN_METHODS, {"email"})
        self.assertIs(settings.ACCOUNT_PREVENT_ENUMERATION, True)
        self.assertIs(settings.ACCOUNT_LOGIN_BY_CODE_ENABLED, True)

    def test_urls(self):
        self.assertEqual(reverse("accounts:signup"), "/accounts/sign-up/")
        self.assertEqual(reverse("account_login"), "/accounts/login/")
        self.assertEqual(reverse("account_logout"), "/accounts/logout/")
        self.assertEqual(reverse("account_request_login_code"), "/accounts/login/code/")
        self.assertEqual(reverse("account_reset_password"), "/accounts/password/reset/")

    def test_allauth_signup_redirects_to_ours(self):
        response = self.client.get("/accounts/signup/?email=a%40b.c")
        self.assertRedirects(
            response,
            f"{reverse('accounts:signup')}?email=a%40b.c",
            target_status_code=200,
        )


class AllauthLayoutTests(TestCase):
    def test_allauth_pages_without_own_template_use_site_layout(self):
        from django.template.loader import render_to_string

        html = render_to_string("account/account_inactive.html")
        self.assertIn('class="site-header"', html)
        self.assertIn("· Veteran Academic Exchange</title>", html)


# --- Signup ------------------------------------------------------------------


class SignupTests(AccountsTestCase):
    url = reverse("accounts:signup")

    def post_email(self, email="Ada@Example.com", **extra):
        return self.client.post(self.url, {"email": email, **TOKEN, **extra})

    def test_page_renders_with_bot_check(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'name="email"')
        self.assertContains(response, 'class="cf-turnstile"')
        self.assertContains(response, settings.TURNSTILE_SITE_KEY)
        self.assertContains(response, "challenges.cloudflare.com/turnstile")
        self.assertContains(response, 'name="website"')

    def test_turnstile_script_only_on_bot_checked_pages(self):
        response = self.client.get(reverse("account_login"))
        self.assertNotContains(response, "challenges.cloudflare.com")

    def test_email_creates_pending_signup_not_user(self):
        response = self.post_email()
        self.assertRedirects(response, reverse("accounts:signup_sent"))
        self.assertFalse(User.objects.exists())
        pending = PendingSignup.objects.get()
        self.assertEqual(pending.email, "ada@example.com")
        self.assertEqual(pending.send_count, 1)
        self.assertIsNotNone(pending.last_sent_at)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["ada@example.com"])
        self.assertIn("/accounts/sign-up/complete/", link_in(mail.outbox[0]))

    def test_sent_page_shows_email(self):
        response = self.post_email(email="ada@example.com")
        response = self.client.get(response.url)
        self.assertContains(response, "ada@example.com")

    def test_existing_email_gets_same_response_and_other_email(self):
        make_user()
        new = self.post_email(email="new@example.com")
        existing = self.post_email(email="ADA@example.com")
        self.assertEqual(new.status_code, existing.status_code)
        self.assertEqual(new.url, existing.url)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("already has an account", mail.outbox[1].body)
        self.assertIn(reverse("account_login"), mail.outbox[1].body)
        self.assertIn(reverse("account_reset_password"), mail.outbox[1].body)
        self.assertFalse(PendingSignup.objects.filter(email="ada@example.com").exists())

    def test_resend_and_change_email(self):
        self.post_email()
        response = self.client.post(reverse("accounts:signup_sent"))
        self.assertContains(response, "We sent the email again.")
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(PendingSignup.objects.get().send_count, 2)
        response = self.client.post(reverse("accounts:signup_change_email"))
        self.assertRedirects(response, self.url)
        self.assertRedirects(self.client.get(reverse("accounts:signup_sent")), self.url)

    def test_failed_bot_check_is_rejected(self):
        self.verify.return_value = False
        response = self.post_email()
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "couldn&#x27;t confirm you&#x27;re a person")
        self.assertFalse(PendingSignup.objects.exists())
        self.assertEqual(mail.outbox, [])

    def test_filled_honeypot_is_rejected(self):
        response = self.post_email(website="http://spam.example")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(PendingSignup.objects.exists())

    def test_smtp_error_shows_retry_not_500(self):
        with mock.patch(
            "allauth.account.adapter.DefaultAccountAdapter.send_mail",
            side_effect=smtplib.SMTPException("down"),
        ):
            response = self.post_email()
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "couldn&#x27;t send the email just now")
        self.assertNotContains(response, "We sent an email to")
        self.assertContains(response, "Try again")
        self.assertIn("SMTPException", PendingSignup.objects.get().last_error)

    def test_too_many_emails_to_one_address(self):
        for _ in range(5):
            self.post_email()
        response = self.post_email()
        self.assertContains(response, "Too many emails")
        self.assertEqual(len(mail.outbox), 5)

    def test_rate_limit_per_ip_returns_429(self):
        for i in range(20):
            self.post_email(email=f"user{i}@example.com")
        response = self.post_email(email="one-more@example.com")
        self.assertEqual(response.status_code, 429)

    def test_logged_in_user_is_sent_home(self):
        self.client.force_login(make_user())
        self.assertRedirects(self.client.get(self.url), reverse("home"))


class SignupCompleteTests(AccountsTestCase):
    def start(self, email="ada@example.com"):
        self.client.post(reverse("accounts:signup"), {"email": email, **TOKEN})
        return link_in(mail.outbox[-1])

    def set_password(self, link, password=PASSWORD, **kwargs):
        return self.client.post(
            link, {"new_password1": password, "new_password2": password}, **kwargs
        )

    def test_link_shows_set_password_form(self):
        response = self.client.get(self.start())
        self.assertContains(response, 'name="new_password1"')
        self.assertContains(response, "ada@example.com")

    def test_password_creates_verified_user_with_profile_and_logs_in(self):
        response = self.set_password(self.start(email="Ada@Example.COM"))
        self.assertRedirects(response, reverse("accounts:profile_edit"))
        user = User.objects.get()
        self.assertEqual(user.username, "ada@example.com")
        self.assertEqual(user.email, "ada@example.com")
        self.assertTrue(user.check_password(PASSWORD))
        address = EmailAddress.objects.get(user=user)
        self.assertTrue(address.verified and address.primary)
        self.assertTrue(Profile.objects.filter(user=user).exists())
        self.assertIsNotNone(PendingSignup.objects.get().completed_at)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)
        self.assertContains(self.client.get(reverse("home")), "Add your name")

    def test_weak_or_mismatched_password_is_rejected(self):
        link = self.start()
        self.assertEqual(self.set_password(link, password="123").status_code, 200)
        response = self.client.post(
            link, {"new_password1": PASSWORD, "new_password2": PASSWORD + "x"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.exists())

    def test_reused_link_and_double_submit_create_one_user(self):
        link = self.start()
        self.set_password(link)
        self.client.logout()
        response = self.set_password(link)
        self.assertContains(response, "This link was already used")
        self.assertEqual(User.objects.count(), 1)

    def test_tampered_link(self):
        link = self.start()
        response = self.client.get(link.rstrip("/") + "x/")
        self.assertContains(response, "This link doesn't work")

    def test_expired_link(self):
        link = self.start()
        later = timezone.now() + timedelta(seconds=signup.LINK_MAX_AGE + 60)
        with mock.patch(
            "django.core.signing.time.time", return_value=later.timestamp()
        ):
            response = self.client.get(link)
        self.assertContains(response, "This link has expired")
        self.assertContains(response, "?email=ada%40example.com")

    def test_replaced_link(self):
        link = self.start()
        PendingSignup.objects.all().delete()
        self.start()  # a new row, so the old link's id no longer matches
        response = self.client.get(link)
        self.assertContains(response, "This link doesn't work")

    def test_token_without_expected_keys(self):
        token = signing.dumps(["not", "a", "dict"], salt=signup.TOKEN_SALT)
        url = reverse("accounts:signup_complete", args=[token])
        self.assertContains(self.client.get(url), "This link doesn't work")


# --- Login -------------------------------------------------------------------


class LoginTests(AccountsTestCase):
    url = reverse("account_login")

    def setUp(self):
        super().setUp()
        self.user = make_user()

    def login(self, login="ada@example.com", password=PASSWORD, **extra):
        return self.client.post(
            self.url, {"login": login, "password": password, **extra}
        )

    def test_page_links(self):
        response = self.client.get(self.url)
        self.assertContains(response, f'href="{reverse("account_reset_password")}"')
        self.assertContains(response, f'href="{reverse("account_request_login_code")}')
        self.assertContains(response, f'href="{reverse("accounts:signup")}"')
        self.assertContains(response, 'name="remember"')

    def test_login_by_email_is_case_insensitive(self):
        response = self.login(login="ADA@Example.com")
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_username_field_is_not_offered(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'type="email"')
        self.assertNotContains(response, 'name="username"')

    def test_next_is_honoured(self):
        response = self.login(next="/about/")
        self.assertRedirects(response, "/about/")

    def test_wrong_password_shows_generic_error(self):
        response = self.login(password="wrong")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "email address and/or password")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_remember_me_off_gives_browser_session_cookie(self):
        self.login()
        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_remember_me_on_keeps_session(self):
        self.login(remember="on")
        self.assertFalse(self.client.session.get_expire_at_browser_close())

    def test_admin_login_still_works_by_username(self):
        self.assertTrue(
            self.client.login(username="ada@example.com", password=PASSWORD)
        )


class LoginByCodeTests(AccountsTestCase):
    url = reverse("account_request_login_code")
    confirm_url = reverse("account_confirm_login_code")

    def setUp(self):
        super().setUp()
        self.user = make_user()

    def request_code(self, email="ada@example.com", **extra):
        return self.client.post(self.url, {"email": email, **TOKEN, **extra})

    def code(self):
        return re.search(r"^\s*([A-Z0-9-]{6,})\s*$", mail.outbox[-1].body, re.M)[1]

    def test_page_has_bot_check(self):
        self.assertContains(self.client.get(self.url), 'class="cf-turnstile"')

    def test_right_code_logs_in(self):
        response = self.request_code()
        self.assertRedirects(response, self.confirm_url)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["ada@example.com"])
        response = self.client.post(self.confirm_url, {"code": self.code()})
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_wrong_code_and_too_many_attempts_fail(self):
        self.request_code()
        code = self.code()
        for _ in range(account_settings.LOGIN_BY_CODE_MAX_ATTEMPTS - 1):
            response = self.client.post(self.confirm_url, {"code": "WRONG1"})
            self.assertEqual(response.status_code, 200)
        self.client.post(self.confirm_url, {"code": "WRONG1"})
        # Attempts used up: even the right code no longer works.
        self.client.post(self.confirm_url, {"code": code})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_expired_code_fails(self):
        self.request_code()
        code = self.code()
        later = timezone.now() + timedelta(minutes=10)
        with mock.patch("time.time", return_value=later.timestamp()):
            self.client.post(self.confirm_url, {"code": code})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_unknown_email_gets_same_response(self):
        known = self.request_code()
        self.client.logout()
        unknown = self.request_code(email="nobody@example.com")
        self.assertEqual(known.status_code, unknown.status_code)
        self.assertEqual(known.url, unknown.url)
        self.assertEqual(mail.outbox[-1].to, ["nobody@example.com"])
        self.assertIn("/accounts/signup/", mail.outbox[-1].body)

    def test_failed_bot_check_is_rejected(self):
        self.verify.return_value = False
        response = self.request_code()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(mail.outbox, [])


class LogoutTests(AccountsTestCase):
    url = reverse("account_logout")

    def setUp(self):
        super().setUp()
        self.client.force_login(make_user())

    def test_post_logs_out(self):
        response = self.client.post(self.url)
        self.assertRedirects(response, reverse("home"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_get_shows_confirm_page_and_keeps_session(self):
        response = self.client.get(self.url)
        self.assertContains(response, "Are you sure you want to log out?")
        self.assertIn("_auth_user_id", self.client.session)


class PasswordResetTests(AccountsTestCase):
    url = reverse("account_reset_password")

    def setUp(self):
        super().setUp()
        self.user = make_user()

    def request_reset(self, email="ada@example.com"):
        return self.client.post(self.url, {"email": email, **TOKEN})

    def test_page_has_bot_check(self):
        self.assertContains(self.client.get(self.url), 'class="cf-turnstile"')

    def test_full_flow_logs_in(self):
        response = self.request_reset()
        self.assertRedirects(response, reverse("account_reset_password_done"))
        self.assertEqual(len(mail.outbox), 1)
        link = link_in(mail.outbox[0])
        self.assertIn("/accounts/password/reset/key/", link)
        response = self.client.get(link, follow=True)
        form_url = response.redirect_chain[-1][0]
        new = "New-Password-2026"
        response = self.client.post(
            form_url, {"password1": new, "password2": new}, follow=True
        )
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(new))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)
        self.assertIn("was reset", mail.outbox[-1].body)

    def test_unknown_email_gets_same_response(self):
        known = self.request_reset()
        unknown = self.request_reset(email="nobody@example.com")
        self.assertEqual(known.url, unknown.url)
        self.assertIn("No account", mail.outbox[-1].subject)

    def test_failed_bot_check_is_rejected(self):
        self.verify.return_value = False
        response = self.request_reset()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(mail.outbox, [])

    def test_change_password_when_logged_in(self):
        self.client.force_login(self.user)
        new = "Changed-Password-2026"
        response = self.client.post(
            reverse("account_change_password"),
            {"oldpassword": PASSWORD, "password1": new, "password2": new},
        )
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(new))
        self.assertIn("was changed", mail.outbox[-1].body)


# --- Bot check ---------------------------------------------------------------


class TurnstileTests(TestCase):
    def test_empty_token_fails_without_calling_cloudflare(self):
        with mock.patch("accounts.turnstile.requests.post") as post:
            self.assertFalse(turnstile.verify(""))
        post.assert_not_called()

    def test_success(self):
        with mock.patch("accounts.turnstile.requests.post") as post:
            post.return_value.json.return_value = {"success": True}
            self.assertTrue(turnstile.verify("tok", "1.2.3.4"))
        _, kwargs = post.call_args
        self.assertEqual(kwargs["data"]["remoteip"], "1.2.3.4")
        self.assertEqual(kwargs["data"]["secret"], settings.TURNSTILE_SECRET_KEY)
        self.assertEqual(kwargs["timeout"], 5)

    def test_failure_and_network_error_fail_closed(self):
        import requests

        with mock.patch("accounts.turnstile.requests.post") as post:
            post.return_value.json.return_value = {"success": False}
            self.assertFalse(turnstile.verify("tok"))
            post.side_effect = requests.ConnectionError
            self.assertFalse(turnstile.verify("tok"))


class ClientIpTests(TestCase):
    def ip(self, **meta):
        request = RequestFactory().get("/", **meta)
        return AccountAdapter(request).get_client_ip(request)

    def test_uses_last_forwarded_for_entry(self):
        self.assertEqual(
            self.ip(HTTP_X_FORWARDED_FOR="6.6.6.6, 1.2.3.4", REMOTE_ADDR="10.0.0.1"),
            "1.2.3.4",
        )

    def test_falls_back_to_remote_addr(self):
        self.assertEqual(self.ip(REMOTE_ADDR="10.0.0.1"), "10.0.0.1")


# --- Profile -----------------------------------------------------------------


class ProfileModelTests(TestCase):
    def test_created_with_user(self):
        user = make_user()
        self.assertEqual(Profile.objects.get(user=user), user.profile)

    def test_created_for_superuser_and_admin_users(self):
        call_command(
            "createsuperuser",
            interactive=False,
            username="root@example.com",
            email="root@example.com",
            stdout=StringIO(),
        )
        self.assertTrue(Profile.objects.filter(user__username="root@example.com"))
        self.client.force_login(User.objects.get(username="root@example.com"))
        self.client.post(
            reverse("admin:auth_user_add"),
            {
                "username": "added@example.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
                "usable_password": "true",
            },
        )
        self.assertTrue(Profile.objects.filter(user__username="added@example.com"))

    def test_str_is_username(self):
        self.assertEqual(str(make_user().profile), "ada@example.com")

    def test_initials(self):
        for first, last, expected in [
            ("Dana", "Morales", "DM"),
            (" dana", "morales", "DM"),
            ("Dana", "", "D"),
            ("", " ", ""),
        ]:
            with self.subTest(first=first, last=last):
                profile = Profile(user=User(first_name=first, last_name=last))
                self.assertEqual(profile.initials, expected)

    def test_one_profile_per_user(self):
        with self.assertRaises(IntegrityError):
            Profile.objects.create(user=make_user())

    def test_deleting_user_deletes_profile_and_works(self):
        user = make_user()
        Work.objects.create(title="On Engines", author=user.profile, file="a.pdf")
        user.delete()
        self.assertFalse(Profile.objects.exists())
        self.assertFalse(Work.objects.exists())

    def test_is_complete_needs_first_and_last_name(self):
        user = make_user()
        self.assertFalse(user.profile.is_complete)
        user.first_name = "Ada"
        self.assertFalse(user.profile.is_complete)
        user.last_name = "  "
        self.assertFalse(user.profile.is_complete)
        user.last_name = "Lovelace"
        self.assertTrue(user.profile.is_complete)


class ProfileBannerTests(TestCase):
    def test_hidden_when_logged_out(self):
        self.assertNotContains(self.client.get(reverse("home")), "Add your name")

    def test_shown_until_first_and_last_name_set(self):
        user = make_user(first_name="Ada")
        self.client.force_login(user)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Add your name")
        self.assertContains(response, f'href="{reverse("accounts:profile_edit")}"')
        User.objects.filter(pk=user.pk).update(last_name="Lovelace")
        self.assertNotContains(self.client.get(reverse("home")), "Add your name")

    def test_dismiss_hides_for_session(self):
        self.client.force_login(make_user())
        response = self.client.post(
            reverse("accounts:dismiss_profile_banner"), {"next": "/about/"}
        )
        self.assertRedirects(response, "/about/")
        self.assertNotContains(self.client.get(reverse("home")), "Add your name")

    def test_dismiss_ignores_offsite_next(self):
        self.client.force_login(make_user())
        response = self.client.post(
            reverse("accounts:dismiss_profile_banner"), {"next": "https://evil.example"}
        )
        self.assertRedirects(response, reverse("home"))

    def test_user_without_profile_row_still_renders(self):
        user = make_user()
        Profile.objects.filter(user=user).delete()
        self.client.force_login(user)
        self.assertContains(self.client.get(reverse("home")), "Add your name")


class ProfilePageTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)

    def test_view_requires_login(self):
        self.client.logout()
        url = reverse("accounts:profile_view")
        self.assertRedirects(
            self.client.get(url), f"{reverse('account_login')}?next={url}"
        )

    def test_view_renders(self):
        response = self.client.get(reverse("accounts:profile_view"))
        self.assertContains(response, "ada@example.com")
        self.assertContains(response, f'href="{reverse("accounts:profile_edit")}"')
        self.assertContains(response, f'href="{reverse("account_change_password")}"')

    def test_edit_saves_name(self):
        response = self.client.post(
            reverse("accounts:profile_edit"),
            {"first_name": " Ada ", "last_name": "Lovelace"},
        )
        self.assertRedirects(response, reverse("accounts:profile_view"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.get_full_name(), "Ada Lovelace")
        self.assertTrue(self.user.profile.is_complete)

    def test_edit_requires_both_names(self):
        response = self.client.post(
            reverse("accounts:profile_edit"), {"first_name": "Ada", "last_name": ""}
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)

    def test_edit_returns_to_next(self):
        url = f"{reverse('accounts:profile_edit')}?next=/submit_a_work/"
        response = self.client.get(url)
        self.assertContains(response, 'name="next" value="/submit_a_work/"')
        response = self.client.post(
            url,
            {"first_name": "Ada", "last_name": "Lovelace", "next": "/submit_a_work/"},
        )
        self.assertRedirects(response, "/submit_a_work/", fetch_redirect_response=False)

    def test_edit_ignores_offsite_next(self):
        response = self.client.post(
            reverse("accounts:profile_edit"),
            {
                "first_name": "Ada",
                "last_name": "Lovelace",
                "next": "https://evil.test/",
            },
        )
        self.assertRedirects(response, reverse("accounts:profile_view"))


# --- purge_pending_signups ---------------------------------------------------


class PurgePendingSignupsTests(TestCase):
    def setUp(self):
        now = timezone.now()
        self.old = PendingSignup.objects.create(email="old@example.com")
        self.new = PendingSignup.objects.create(email="new@example.com")
        self.done = PendingSignup.objects.create(
            email="done@example.com", completed_at=now
        )
        PendingSignup.objects.filter(pk__in=[self.old.pk, self.done.pk]).update(
            created_at=now - timedelta(days=31)
        )
        PendingSignup.objects.filter(pk=self.new.pk).update(
            created_at=now - timedelta(days=5)
        )

    def run_command(self, *args):
        out = StringIO()
        call_command("purge_pending_signups", *args, stdout=out)
        return out.getvalue()

    def remaining(self):
        return set(PendingSignup.objects.values_list("email", flat=True))

    def test_deletes_old_uncompleted_rows_only(self):
        self.assertIn("Deleted 1", self.run_command())
        self.assertEqual(self.remaining(), {"new@example.com", "done@example.com"})

    def test_days_option(self):
        self.run_command("--days", "3")
        self.assertEqual(self.remaining(), {"done@example.com"})

    def test_dry_run_deletes_nothing(self):
        out = self.run_command("--dry-run")
        self.assertIn("old@example.com", out)
        self.assertIn("Would delete 1", out)
        self.assertEqual(len(self.remaining()), 3)
