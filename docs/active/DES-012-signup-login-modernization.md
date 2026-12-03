# DES-012: Signup, login and logout modernization

- **Status:** In Progress
- **Area:** Accounts
- **Created:** 2026-12-03
- **Updated:** 2026-12-03
- **Related:** Replaces the auth flow added in PRs #24 and #27 (`accounts`
  app). Modelled on hl_main's `docs/designs/completed/signup-login-redesign.md`.
  Secrets follow [DES-003](../archive/DES-003-env-config-and-secrets.md), and
  stage comes from [DES-008](../archive/DES-008-gcp-infrastructure.md).
  Follow-ups: DES-013 (profile design), DES-014 (change email) and BUG-002
  (`reviewer_view` permission).

## Summary

Rebuild signup, login, logout and password reset to match hl_main's flow.
Users sign up with only an email address. A Cloudflare Turnstile bot check
runs first, then a verification link is emailed, and the user sets a password
after clicking it. The email address is the username. Users log in with a
password or with a one-time code sent to their email. A profile is optional:
a banner reminds logged-in users to add their name.

**Scope:** only the `accounts` app and project-level files (settings,
`hl_vae/urls.py`, `base.html`, `templates/`, `site.css`, `.env.example`,
`infra/README.md`). Nothing in `works` changes.

## Motivation / Problem

The current flow in `accounts/` works for a demo, but it isn't ready for real
users:

1. **Manual usernames.** Signup asks for a username as well as first name,
   last name, email and a password twice. Login is by username, so users have
   to remember a second identifier.
2. **No email verification.** A `User` is created as soon as the form is
   submitted. Nothing proves the address belongs to the user, so password
   reset can go to someone else's inbox.
3. **No bot protection.** The signup and reset forms have no bot check and no
   rate limit.
4. **Password reset is broken.** The auth URLs are included under the
   `accounts:` namespace, but Django's `PasswordResetView`,
   `PasswordResetConfirmView` and the email template reverse un-namespaced
   names, which raises `NoReverseMatch`. `django.contrib.admin` comes before
   `accounts` in `INSTALLED_APPS`, so admin's `registration/` templates hide
   ours. The reset email template also has a syntax error (`token =token`).
   The strict xfails in `accounts/test_login_experience.py` record each of
   these.
5. **No `Profile` is created at signup**, and `accounts/profile_view.html`
   doesn't exist (an xfail in `accounts/tests.py`).
6. **Email isn't configured outside dev.** `dev.py` uses the console
   backend. `cloud.py` sets no `EMAIL_*`, so stage can't send a reset email.
7. **Login is a dead end.** It doesn't link to signup or "forgot password", has
   no "remember me", and its error alert has a typo (`alert=danger`).

## Goals and Non-goals

**Goals**

- The email address is the user's only identifier. Login is by email with a
  password or an emailed code.
- Signup asks for an email first. The bot check (Turnstile and a honeypot)
  runs, a signed link is emailed, and the user sets a password after clicking
  it. No `User` is created until the link is followed, so bots don't fill the
  database.
- Signup doesn't reveal whether an email is registered. The response is the
  same either way, and an existing account gets a "log in or reset your
  password" email instead.
- Password reset works, has a bot check, and logs the user in when it's done.
- Logout stays a POST, and the nav shows *Log in / Sign up* or *My account /
  Log out*.
- Sign-in attempts and outgoing emails are rate-limited.
- Stage sends real email from `info@hiredlabs.org`.
- A `Profile` always exists for every user. Filling it in is optional, and a
  banner reminds logged-in users whose profile is incomplete.
- Abandoned `PendingSignup` rows can be cleaned up with a management command.
- The pages are plain Django templates styled with `site.css`. There's no
  build step, as in DES-010.

**Non-goals**

- **Any change to the `works` app.** That includes gating *Submit a work* on
  login or a complete profile, which will be added there separately.
- Forced onboarding or a profile wizard. hl_main has one; VAE doesn't need
  one.
- A full profile design (which fields, and what "complete" means beyond a
  name). That's DES-013 (Idea).
- Changing the email address on an account. That's DES-014 (Idea); admins can
  change it meanwhile.
- `reviewer_view`'s missing permission check. That's BUG-002, fixed
  separately.
- A custom user model. VAE keeps `auth.User` with username = email.
- Social login (Google and so on), MFA and passkeys. Allauth supports all of
  them, so they can be added later without rework.
- hl_main's reminder emails and *Stuck signups* staff page. VAE's volume
  doesn't justify them yet.
- Migrating existing users. Stage data is wiped before this ships.
- Final copy and visual polish beyond clean, usable forms.

## Proposed Design

### Library: django-allauth (as in hl_main)

Add `django-allauth` (latest 65.x, which supports Django 5.x) and `requests`
to `pyproject.toml`. Only `allauth` and `allauth.account` go into
`INSTALLED_APPS`, not `socialaccount`. Allauth provides login by email, login
by code, password reset with a bot check, password change, rate limits, email
address records and logout. That's the same base as hl_main, so the two
projects stay similar.

Settings in `base.py` (no environment reads, per DES-003):

```python
INSTALLED_APPS += ["allauth", "allauth.account"]  # placed after accounts
MIDDLEWARE += ["allauth.account.middleware.AccountMiddleware"]

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",           # admin login
    "allauth.account.auth_backends.AuthenticationBackend",  # email login
]

ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*"]  # unused: signup is ours (below)
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_EMAIL_VERIFICATION = "mandatory"   # every user is created verified anyway
ACCOUNT_PREVENT_ENUMERATION = True
ACCOUNT_LOGIN_ON_PASSWORD_RESET = True
ACCOUNT_LOGIN_BY_CODE_ENABLED = True
ACCOUNT_SESSION_REMEMBER = None            # show a "Remember me" checkbox
ACCOUNT_LOGOUT_ON_GET = False
ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"    # overridden to http in dev.py
ACCOUNT_ADAPTER = "accounts.adapter.AccountAdapter"
ACCOUNT_FORMS = {
    "reset_password": "accounts.forms.BotCheckedResetPasswordForm",
    "request_login_code": "accounts.forms.BotCheckedRequestLoginCodeForm",
}

LOGIN_URL = "account_login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "home"
```

**Turnstile keys follow DES-003.** `base.py` doesn't define them.

- `test.py` hard-codes Cloudflare's always-pass test keys.
- `dev.py` reads `TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET_KEY` from `.env`,
  with the test keys as `env()` defaults. `.env.example` lists them.
- `cloud.py` requires both from the Secret Manager payload, so stage fails to
  start without them.
- `build.py` (collectstatic only) doesn't need them, because nothing renders a
  template.

Allauth's setting names changed in 65.x (`ACCOUNT_LOGIN_METHODS` and
`ACCOUNT_SIGNUP_FIELDS` replace hl_main's `ACCOUNT_AUTHENTICATION_METHOD` and
friends). Check them, along with the `request_login_code` form key and
rate-limit key, against the installed version during implementation. Also
check whether `django.contrib.sites` and `SITE_ID` are still needed without
`socialaccount`.

### User model: `auth.User`, with username = email

Keep Django's built-in `User`, as hl_main does. A custom user model was
rejected in review: it's too disruptive (resetting the `accounts` and `works`
migrations) for little benefit. The adapter sets `user.username = user.email`
(lower-cased), so nobody ever types a username and admin login still works.
`User.username` is limited to 150 characters, so the signup email field is
too.

### Signup: email first, password after the link

This is ported from hl_main's `userprofile/signup.py`, minus onboarding and
reminders.

```
/accounts/sign-up/           email + Turnstile + honeypot
        │  POST (rate-limited per IP and per address)
        ▼
  new address ─► PendingSignup row, email a signed link (7-day expiry)
  existing    ─► email "you already have an account: log in / reset password"
        │  (the same redirect either way)
        ▼
/accounts/sign-up/sent/      "Check your email", with Resend and "Use a different email"
        │  user clicks the link
        ▼
/accounts/sign-up/complete/<token>/   set a password (entered twice, Django validators)
        │  POST: in one transaction, lock the PendingSignup row, create the User
        │  (username = email), the verified primary EmailAddress and the Profile,
        │  then mark the row completed
        ▼
  logged in ─► home, showing the "complete your profile" banner
```

- **New model `accounts.PendingSignup`:** `email` (unique, max 150),
  `created_at`, `last_sent_at`, `send_count`, `last_error` and
  `completed_at`. There's no `reminder_sent_at`, because there are no
  reminders.
- **Token:** `django.core.signing.dumps({"id", "email"}, salt="accounts.signup")`.
  It includes the row id, so links from a replaced row stop working.
- **Invalid, expired or used link:** a page offering "Send me a new link",
  with the email filled in.
- **Send failure:** SMTP errors are caught, saved in `last_error` and shown
  with a retry button. A failed send never returns a 500.
- **Double submit** is safe, because of `select_for_update` and the
  account-exists re-check.
- Allauth's own signup is closed (`is_open_for_signup` returns `False`), and
  `/accounts/signup/` redirects to `/accounts/sign-up/`, so there's only one
  way in.

### Login by emailed code

Turned on with `ACCOUNT_LOGIN_BY_CODE_ENABLED`. It sits next to passwords and
isn't required.

- The login page gets an "Email me a sign-in code" link to
  `/accounts/login/code/` (`account_request_login_code`). The user enters an
  email and gets a short code by email, valid for a few minutes (allauth's
  defaults: 180 s and 3 attempts). They enter it on
  `/accounts/login/code/confirm/`.
- The request form sends email, so it gets the same bot check as password
  reset (`BotCheckedRequestLoginCodeForm`) and allauth's rate limits.
- An unknown email gets the same response as a known one
  (`ACCOUNT_PREVENT_ENUMERATION`). If allauth sends an "unknown account"
  email, our template points to `/accounts/sign-up/`.
- It's useful for users who never set a password, or who forgot theirs.
- New templates: `account/request_login_code.html`,
  `account/confirm_login_code.html`, and `account/email/login_code_*.txt`.

### Bot check

`accounts/turnstile.py` is copied from hl_main. It POSTs to Cloudflare's
`siteverify` with a 5 s timeout, and it fails closed. A `BotCheckForm` base
class adds a hidden `website` honeypot field and verifies the
`cf-turnstile-response` token in `clean()`. It's used by:

- the signup email form
- the password reset form (`BotCheckedResetPasswordForm`)
- the login-code request form (`BotCheckedRequestLoginCodeForm`)

The password login form has no Turnstile. Allauth's login rate limit covers
it, and an extra widget on every login hurts real users. The widget's script
(`https://challenges.cloudflare.com/turnstile/v0/api.js`) loads only on pages
that include `templates/components/bot_check.html`, through a new
`{% block extra_head %}` in `base.html`.

### Client IP on Cloud Run

Allauth uses the client IP for rate limits. Cloud Run appends the real client
address to `X-Forwarded-For`, so the adapter trusts only the **last** entry,
as hl_main's `get_client_ip` does. Without this, anyone can bypass the rate
limits by sending their own header.

Allauth's rate limits use the Django cache. VAE uses the default local-memory
cache, so the limits are per Cloud Run instance. That's fine at
`max_instances` of 1 or 2. If VAE scales out, a shared cache would be needed.

### Login, logout and password reset

All of these use allauth's views, with project-level templates in
`templates/account/`. Project `DIRS` win over app templates, which fixes the
admin-shadowing problem.

| Page | URL (allauth name) | Notes |
|---|---|---|
| Log in | `/accounts/login/` (`account_login`) | Email, password, "Remember me". Links to *Forgot password?*, *Email me a sign-in code* and *Sign up*. Keeps `?next=`. A generic error message. |
| Log in with a code | `/accounts/login/code/` (`account_request_login_code`) | Email and bot check, then enter the code. |
| Log out | `/accounts/logout/` (`account_logout`) | POST only. The nav button stays a form. A GET shows a confirm page. |
| Forgot password | `/accounts/password/reset/` | Email and bot check. The same "check your email" page whether or not the account exists. |
| Reset from key | `/accounts/password/reset/key/…` | Set a new password, then log in (`ACCOUNT_LOGIN_ON_PASSWORD_RESET`). |
| Change password | `/accounts/password/change/` | For logged-in users, linked from My account. |

`accounts/urls.py` stops including `django.contrib.auth.urls`. The `accounts:`
namespace keeps only VAE's own views (sign-up, profile). `hl_vae/urls.py`
adds `path("accounts/", include("allauth.urls"))`. The current `registration/`
templates and the `UserRegistrationForm`, `UserPasswordChangeForm` and
`UserPasswordResetForm` classes are deleted.

Emails (`templates/account/email/*.txt`) are plain text. They cover:

- the signup link
- the "already have an account" email
- password reset
- the "password changed" notice (allauth sends it once enabled)
- the login code
- "unknown account" (pointing to sign-up)

### Profile: optional, with a banner

- The `Profile` is created in the same transaction as the `User` (signup
  completion). A `post_save` signal on `User` also covers `createsuperuser`
  and admin-created users.
- **Complete** means `first_name` and `last_name` are set on `User`. A
  `Profile.is_complete` property holds that rule in one place, so DES-013 can
  extend it. No new `Profile` fields.
- **Banner:** a dismissible banner in `base.html` for logged-in users with an
  incomplete profile ("Add your name so your work can be credited"), linking
  to the profile edit page. Dismissing it hides it for the session only.
- **Profile pages:** `accounts:profile_view` shows the profile and links to
  edit it and to change the password. A new `accounts:profile_edit` holds a
  form for first and last name. This also creates the missing
  `profile_view.html`.
- **No gating.** Nothing is blocked on an incomplete profile, and
  `submit_a_work_view` is left as it is. Gates belong to `works` and will be
  added there separately.

### Navigation

`base.html`:

- Logged out: *Log in* and *Sign up*.
- Logged in: the existing links (*Submit a work*, and *Review* with the
  permission, as now), *My account* and the *Log out* button.

Django's messages framework (already installed) is rendered once in
`base.html`, so allauth's "You have signed in" style messages show up.

### Email delivery

- **dev:** console backend (as now). `ACCOUNT_DEFAULT_HTTP_PROTOCOL = "http"`.
- **test:** locmem (Django's default under the test runner).
- **cloud.py:** Google Workspace SMTP, set up like hl_main:
  - `EMAIL_HOST = "smtp.gmail.com"`, `EMAIL_PORT = 587`, `EMAIL_USE_TLS = True`
  - `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD` from the Secret Manager
    secret (DES-003)
  - `DEFAULT_FROM_EMAIL = "Veteran Academic Exchange <info@hiredlabs.org>"`
  - `SERVER_EMAIL = DEFAULT_FROM_EMAIL`
- HiredLabs owns and provides the SMTP credentials and the Cloudflare
  Turnstile keys. That stays true through production on a custom domain
  (DES-009), until someone else maintains VAE and supplies their own keys and
  certificates.
- `infra/README.md`'s secrets runbook gets the new keys: `EMAIL_HOST_USER`,
  `EMAIL_HOST_PASSWORD`, `TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET_KEY`. The
  stage Turnstile widget must list the `run.app` hostnames.

### Cleaning up abandoned signups

`python manage.py purge_pending_signups [--dry-run] [--days 30]` deletes
`PendingSignup` rows that were never completed and were created more than 30
days ago. That's the same rule as hl_main's `reminders.expired_pending()`,
which hl_main runs inside `send_signup_reminders`. VAE has no reminders, so
it gets a command of its own. The command prints the count. With
`--dry-run`, it lists the rows and changes nothing.

For now it's run by hand, and `infra/README.md` documents it. A scheduled
Cloud Run job can come later if volume calls for one. Completed rows are kept
as a record.

### Existing users

There's no data migration. Stage data will be wiped before this ships. After
deploying, the superuser is recreated with `createsuperuser` using an email
username, and `infra/README.md`'s superuser step is updated to say so.

### Files (expected)

```
accounts/
├── adapter.py           # new: username = email, closed signup, client IP
├── turnstile.py         # new: copied from hl_main
├── signup.py            # new: email-first signup views
├── forms.py             # rewritten: BotCheckForm, SignupEmailForm, reset and login-code forms, ProfileForm
├── models.py            # + PendingSignup, Profile.is_complete
├── signals.py           # new: create Profile on User creation
├── views.py             # profile_view, profile_edit
├── urls.py              # sign-up, profile; no django.contrib.auth.urls
├── management/commands/purge_pending_signups.py   # new
├── migrations/          # PendingSignup
└── templates/registration/   # deleted
templates/
├── base.html            # nav, messages, extra_head block, profile banner
├── components/bot_check.html
└── account/             # login, logout, password_*, login code, signup*, email/*.txt
hl_vae/settings/{base,dev,test,cloud}.py
hl_vae/urls.py           # include allauth.urls
.env.example             # Turnstile keys
static/vae/css/site.css  # form, alert and banner styles
infra/README.md          # new secrets, purge command, superuser note
```

## Alternatives Considered

| Option | Pros | Cons | Why not |
|---|---|---|---|
| Allauth's built-in signup with `mandatory` verification | Much less code. Codes or links come built in | Creates a `User` before verification, so bots fill the table. That's the problem hl_main's redesign fixed | Doesn't match hl_main. Rejected in review in favour of the port |
| Keep plain `django.contrib.auth` and hand-roll the rest | No new dependency | Email login, rate limits, email records and reset-on-login all need writing. Diverges from hl_main | More code than allauth for less |
| Custom `AUTH_USER_MODEL` (email as `USERNAME_FIELD`, no username) | Cleanest model. No username/email sync | Means resetting the `accounts` and `works` migrations and the stage DB. Diverges from hl_main | Rejected in review: too disruptive for little benefit |
| Code login only (no passwords) | Modern, nothing to forget or reset | Every login waits on email delivery. Unfamiliar to some users | Codes are offered *alongside* passwords instead |
| reCAPTCHA or hCaptcha instead of Turnstile | Well known | Tracking, image puzzles, a different vendor from hl_main | Turnstile was requested and matches hl_main |

## Implementation Plan

- [x] Add `django-allauth` and `requests`. Wire up the settings (Turnstile
  keys in `dev`, `test` and `cloud` only), middleware and URLs, and remove
  `django.contrib.auth.urls` and the old forms and templates.
- [x] Add the adapter, `turnstile.py`, `BotCheckForm` and the bot-check
  component.
- [x] Add the `PendingSignup` model and the email-first signup views,
  templates and emails.
- [x] Add allauth templates for login, login by code, logout, and password
  reset and change, with `site.css` styles.
- [x] Add the Profile signal, `is_complete`, the profile view and edit pages,
  and the banner.
- [x] Add the `purge_pending_signups` command.
- [x] Add the email and Turnstile settings to `cloud.py` and `.env.example`,
  and update `infra/README.md` (secrets, purge command, superuser).
- [ ] Add the stage secret values by hand (HiredLabs supplies them) **before**
  promoting to `staging`; without them the new revision fails at startup.
- [x] Replace the obsolete tests in `accounts/tests.py` and
  `accounts/test_login_experience.py` (the username-form and
  `registration/`-template tests, and the xfails this design fixes), and add
  the tests below. Leave the `reviewer_view` xfail for BUG-002.
- [x] Run the README's *Check your work* command, then open a PR into
  `develop`.

## Testing / Verification

**Automated (`uv run pytest`; `CI / checks`)**

Turnstile is stubbed in tests by mocking `turnstile.verify`.

- **Signup:**
  - Posting an email creates no `User`, creates a `PendingSignup` and sends
    one email with a link.
  - New and existing emails get identical responses. An existing email gets
    the "already have an account" email.
  - A valid link and password create the user (username = email, lower-cased),
    a verified `EmailAddress` and a `Profile`, and log the user in.
  - Expired, tampered, replaced or reused links show the invalid-link page.
  - A double submit creates one user.
  - An SMTP error shows the retry message, not a 500.
  - A failed bot check or a filled honeypot is rejected.
  - Rate limits return 429.
- **Login:**
  - Login by email works, case-insensitively.
  - Login by username isn't offered.
  - `next` is honoured.
  - A wrong password shows a generic error.
  - "Remember me" off gives a browser-session cookie.
- **Login by code:**
  - Requesting a code sends one email.
  - The right code logs the user in.
  - A wrong code, or more than the allowed attempts, fails.
  - An expired code fails.
  - An unknown email gets the same response.
  - A failed bot check is rejected.
- **Logout:** a POST logs out, and a GET doesn't.
- **Password reset:**
  - The full flow works, sends the email, and logs the user in afterwards.
  - An unknown email gets the same response.
  - A failed bot check is rejected.
- **Profile:**
  - A `Profile` exists for signup, `createsuperuser` and admin-created users.
  - The banner shows only when the first or last name is missing.
- **Purge command:**
  - Deletes uncompleted rows older than the cutoff.
  - Keeps newer rows and completed rows.
  - `--dry-run` deletes nothing.
- **Client IP:** the adapter uses the last `X-Forwarded-For` entry.
- **Works untouched:** nothing in `works`' code changes, and its tests pass.
  One test helper changed: `make_author` in `works/test_models.py` created
  the `Profile` itself, which the new signal now does (see Changelog).

**Manual**

- **Dev walkthrough:**
  1. Sign up and read the link in the console.
  2. Close the tab and sign up again with the same email.
  3. Resend the link, set a password, and land on home with the banner.
  4. Fill in your name and check the banner is gone.
  5. Log out, then log back in from the nav.
  6. Log out, then log in with an emailed code from the console.
  7. Reset the password.
  8. Run `purge_pending_signups --dry-run`.
- **Stage:**
  - The signup, reset and login-code emails arrive from `info@hiredlabs.org`.
  - The message headers show SPF, DKIM and DMARC passing.
  - The Turnstile widget renders and passes on the `run.app` URL.

## Open Questions

None. These were resolved in review on 2026-12-03:

1. **Gate or remind:** banner only. No `works` changes. Gates come later,
   separately.
2. **Profile "complete":** first and last name for now. A full profile design
   is DES-013 (Idea).
3. **User model:** `auth.User` with username = email.
4. **Signup flow:** port hl_main's email-first flow.
5. **Sender:** `info@hiredlabs.org` through Google Workspace SMTP, like
   hl_main. HiredLabs provides the credentials and Turnstile keys.
6. **Turnstile defaults:** follow DES-003. They're not in `base.py`.
7. **Existing users:** none. Stage is wiped, and there's no data migration.
8. **Change email:** DES-014 (Idea).
9. **Login by code:** now.
10. **`reviewer_view` permission:** BUG-002, fixed separately.
11. **Abandoned signups:** add the `purge_pending_signups` command.

## Changelog

- 2026-12-03 — Created as a draft for review.
- 2026-12-03 — Reviewed and updated.
- 2026-12-03 — Review decisions incorporated into the design. Login by code,
  the purge command and the DES-013, DES-014 and BUG-002 follow-ups were added.
  The works gate and the data migration were removed. Status: Designed.
- 2026-12-03 — Implementation started (Status: In Progress). Notes from
  building it against allauth 65.23:
  - `django.contrib.sites` and `SITE_ID` aren't needed without
    `socialaccount`; emails name the site directly.
  - The `request_login_code` form key exists as designed. The per-address
    signup email limit is a custom `ACCOUNT_RATE_LIMITS` entry
    (`signup_email: 5/h/key`), because 65.x's `ratelimit.consume` no longer
    takes an amount and duration.
  - `ACCOUNT_EMAIL_NOTIFICATIONS = True` turns on the "password changed" and
    "password reset" notices.
  - One deviation from "works tests pass as they are": `make_author` in
    `works/test_models.py` called `Profile.objects.create(user=...)`, which
    now raises `IntegrityError` because the `post_save` signal already made
    the Profile. The helper now fetches that Profile. No `works` app code
    changed.
  - A user made with `createsuperuser` has no `EmailAddress` row, so their
    first site login emails a confirmation link (admin login is unaffected).
    `infra/README.md` says so.
