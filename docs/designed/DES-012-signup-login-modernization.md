# DES-012: Signup, login and logout modernization

- **Status:** Designed (draft for review)
- **Area:** Accounts
- **Created:** 2026-12-03
- **Updated:** 2026-12-03
- **Related:** branch `design/DES-012-signup-login`. Replaces the auth flow added
  in PRs #24 and #27 (`accounts` app). Modelled on hl_main's
  `docs/designs/completed/signup-login-redesign.md`. Secrets follow
  [DES-003](../archive/DES-003-env-config-and-secrets.md). Stage from
  [DES-008](../archive/DES-008-gcp-infrastructure.md). The sending domain may
  depend on DES-009 (custom domain).

## Summary

Rebuild signup, login, logout and password reset to match hl_main's flow.
Users sign up with only an email address. A Cloudflare Turnstile bot check
runs first, then a verification link is emailed, and the user sets a password
after clicking it. The email address is the username. Unlike hl_main, there's
no forced onboarding: a profile is optional until the user wants to submit a
work.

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

- The email address is the user's only identifier, and login is by email and
  password.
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
- Stage sends real email.
- A `Profile` always exists for every user. Filling it in is optional, with a
  gentle reminder once the user is logged in (see Open Questions for gating).
- The pages are plain Django templates styled with `site.css`. There's no
  build step, as in DES-010.

**Non-goals**

- Forced onboarding or a multi-step profile wizard. hl_main has one; VAE
  doesn't need one.
- Social login (Google and so on), MFA and passkeys. Allauth supports all of
  them, so they can be added later without rework.
- hl_main's reminder emails, *Stuck signups* staff page and purge command.
  VAE's volume doesn't justify them yet.
- Changing the email address on an account. This is deferred; see Open
  Questions.
- Fixing `reviewer_view`'s missing permission check (it's an authorization bug,
  not part of the auth flow). It should be logged as its own BUG; see Open
  Questions.
- Final copy and visual polish beyond clean, usable forms.

## Proposed Design

### Library: django-allauth (as in hl_main)

Add `django-allauth` (latest 65.x, which supports Django 5.x) and `requests`
to `pyproject.toml`. Only `allauth` and `allauth.account` go into
`INSTALLED_APPS`, not `socialaccount`. Allauth provides login by email,
password reset with a bot check, password change, rate limits, email address
records and logout. That's the same base as hl_main, so the two projects stay
similar.

Settings in `base.py`:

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
ACCOUNT_SESSION_REMEMBER = None            # show a "Remember me" checkbox
ACCOUNT_LOGOUT_ON_GET = False
ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"    # overridden to http in dev.py
ACCOUNT_ADAPTER = "accounts.adapter.AccountAdapter"
ACCOUNT_FORMS = {"reset_password": "accounts.forms.BotCheckedResetPasswordForm"}

LOGIN_URL = "account_login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "home"

TURNSTILE_SITE_KEY = env("TURNSTILE_SITE_KEY", default="1x00000000000000000000AA")
TURNSTILE_SECRET_KEY = env(
    "TURNSTILE_SECRET_KEY", default="1x0000000000000000000000000000000AA"
)
```

The Turnstile defaults are Cloudflare's test keys, which always pass. That
breaks the DES-003 rule that `base.py` reads nothing from the environment. The
alternative is to put the test keys in `dev.py` and `test.py` and require real
ones in `cloud.py`; see Open Questions. Either way, `cloud.py` requires
`TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET_KEY`, so stage fails to start
without them.

Allauth's setting names changed in 65.x (`ACCOUNT_LOGIN_METHODS` and
`ACCOUNT_SIGNUP_FIELDS` replace hl_main's `ACCOUNT_AUTHENTICATION_METHOD` and
friends). Check them against the installed version during implementation. Also
check whether `django.contrib.sites` and `SITE_ID` are still needed without
`socialaccount`.

### User model: keep `auth.User`, with username = email

Keep Django's built-in `User`, as hl_main does. The adapter sets
`user.username = user.email` (lower-cased), so `username` is never typed by
anyone and admin login still works. `User.username` is limited to 150
characters, so the signup email field is too.

A custom `AUTH_USER_MODEL` with no username is cleaner, but swapping it now
means rewriting the `accounts` and `works` migrations. It's in Alternatives and
Open Questions, because this is the last cheap moment to do it.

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
  logged in ─► home, showing the "complete your profile" reminder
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

### Bot check

`accounts/turnstile.py` is copied from hl_main. It POSTs to Cloudflare's
`siteverify` with a 5 s timeout, and it fails closed. A `BotCheckForm` base
class adds a hidden `website` honeypot field and verifies the
`cf-turnstile-response` token in `clean()`. It's used by:

- the signup email form
- the password reset form (`BotCheckedResetPasswordForm`)

Login has no Turnstile. Allauth's login rate limit covers it, and an extra
widget on every login hurts real users. The widget's script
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
| Log in | `/accounts/login/` (`account_login`) | Email, password, "Remember me". Links to *Forgot password?* and *Sign up*. Keeps `?next=`. A generic error message. |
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

### Profile: optional, with a reminder

- The `Profile` is created in the same transaction as the `User` (signup
  completion). A `post_save` signal on `User` also covers `createsuperuser`
  and admin-created users.
- "Complete" means `first_name` and `last_name` are set on `User`, plus any
  profile fields chosen in Open Questions. A `Profile.is_complete` property
  holds that rule in one place.
- **Reminder:** a dismissible banner in `base.html` for logged-in users with
  an incomplete profile: "Add your name so your work can be credited", linking
  to the profile edit page. Dismissing it hides it for the session only.
- **Profile pages:** `accounts:profile_view` shows the profile and links to
  edit it and to change the password. A new `accounts:profile_edit` holds a
  simple form for the name and the profile fields. This also creates the
  missing `profile_view.html`.
- **Gating submissions (proposed):** `submit_a_work_view` gets
  `@login_required`. If the profile is incomplete, it redirects to
  `profile_edit?next=/submit_a_work/` with a message. `Author` links to
  `Profile`, so a work can't be credited without a name. This is the only
  gate; browsing never needs a profile.

### Navigation

`base.html`:

- Logged out: *Log in* and *Sign up*.
- Logged in: *Submit a work* (and *Review* with the permission, as now),
  *My account* and the *Log out* button.

Django's messages framework (already installed) is rendered once in
`base.html`, so allauth's "You have signed in" style messages show up.

### Email delivery

- **dev:** console backend (as now). `ACCOUNT_DEFAULT_HTTP_PROTOCOL = "http"`.
- **test:** locmem (Django's default under the test runner).
- **cloud.py:** SMTP, with `EMAIL_HOST`, `EMAIL_PORT=587`, `EMAIL_USE_TLS`,
  `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD` read from the Secret Manager
  secret (DES-003). `DEFAULT_FROM_EMAIL` and `SERVER_EMAIL` are set too. hl_main
  uses Google Workspace SMTP from `info@hiredlabs.org`, and VAE can do the same
  at its volume. The sender address and domain are an Open Question, because
  SPF, DKIM and DMARC have to pass for the From domain.
- `infra/README.md`'s secrets runbook gets the new keys: `EMAIL_HOST_USER`,
  `EMAIL_HOST_PASSWORD`, `TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET_KEY`. The
  stage Turnstile widget must list the `run.app` hostnames.

### Existing users

Stage has the superuser from `infra/README.md` and possibly test signups. A
data migration lower-cases each user's email, sets `username = email` where
the email is present and unique, and creates a verified primary
`EmailAddress` row. Users without a usable email are left alone and can still
use admin by username. If stage has no real users, the simpler route is to
skip the data migration and recreate the superuser with an email username;
see Open Questions.

### Files (expected)

```
accounts/
├── adapter.py           # new: username = email, closed signup, client IP
├── turnstile.py         # new: copied from hl_main
├── signup.py            # new: email-first signup views
├── forms.py             # rewritten: BotCheckForm, SignupEmailForm, reset form, ProfileForm
├── models.py            # + PendingSignup, Profile.is_complete
├── signals.py           # new: create Profile on User creation
├── views.py             # profile_view, profile_edit
├── urls.py              # sign-up, profile; no django.contrib.auth.urls
├── migrations/          # PendingSignup, data migration for existing users
└── templates/registration/   # deleted
templates/
├── base.html            # nav, messages, extra_head block, profile banner
├── components/bot_check.html
└── account/             # login, logout, password_*, signup*, email/*.txt
hl_vae/settings/{base,dev,cloud}.py
hl_vae/urls.py           # include allauth.urls
works/views.py           # submit_a_work gate
static/vae/css/site.css  # form, alert and banner styles
infra/README.md          # new secrets
```

## Alternatives Considered

| Option | Pros | Cons | Why not |
|---|---|---|---|
| Allauth's built-in signup with `mandatory` verification | Much less code. Codes or links come built in | Creates a `User` before verification, so bots fill the table. That's the problem hl_main's redesign fixed | Doesn't match hl_main. Keep as the fallback if the port is too heavy (Open Questions) |
| Keep plain `django.contrib.auth` and hand-roll the rest | No new dependency | Email login, rate limits, email records and reset-on-login all need writing. Diverges from hl_main | More code than allauth for less |
| Custom `AUTH_USER_MODEL` (email as `USERNAME_FIELD`, no username) | Cleanest model. No username/email sync | Means resetting the `accounts` and `works` migrations and the stage DB. Diverges from hl_main | Proposed against, but cheapest now if wanted (Open Questions) |
| Magic-link or code login (no passwords) | Modern, nothing to forget or reset | Every login waits on email delivery. Unfamiliar to some users | Could be added alongside passwords later (`ACCOUNT_LOGIN_BY_CODE_ENABLED`) |
| reCAPTCHA or hCaptcha instead of Turnstile | Well known | Tracking, image puzzles, a different vendor from hl_main | Turnstile was requested and matches hl_main |

## Implementation Plan

- [ ] Add `django-allauth` and `requests`. Wire up the settings, middleware and
  URLs, and remove `django.contrib.auth.urls` and the old forms and templates.
- [ ] Add the adapter, `turnstile.py`, `BotCheckForm` and the bot-check
  component.
- [ ] Add the `PendingSignup` model and the email-first signup views,
  templates and emails.
- [ ] Add allauth templates for login, logout, password reset and change, with
  `site.css` styles.
- [ ] Add the Profile signal, `is_complete`, the profile view and edit pages,
  the banner and the `submit_a_work` gate.
- [ ] Add a data migration for existing users (or decide to skip it).
- [ ] Add the email and Turnstile settings to `cloud.py`, document the new
  secrets in `infra/README.md`, and add the stage secret values by hand.
- [ ] Replace the obsolete tests in `accounts/tests.py` and
  `accounts/test_login_experience.py` (the username-form and
  `registration/`-template tests, and the xfails this design fixes), and add
  the tests below.
- [ ] Run the README's *Check your work* command, then open a PR into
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
- **Logout:** a POST logs out, and a GET doesn't.
- **Password reset:**
  - The full flow works, sends the email, and logs the user in afterwards.
  - An unknown email gets the same response.
  - A failed bot check is rejected.
- **Profile:**
  - A `Profile` exists for signup, `createsuperuser` and admin-created users.
  - The banner shows only when the profile is incomplete.
  - `submit_a_work` redirects anonymous users to login and users with an
    incomplete profile to `profile_edit`.
- **Client IP:** the adapter uses the last `X-Forwarded-For` entry.

**Manual**

- **Dev walkthrough:**
  1. Sign up and read the link in the console.
  2. Close the tab and sign up again with the same email.
  3. Resend the link, set a password, and land on home with the banner.
  4. Log out, then log back in from the nav.
  5. Reset the password.
  6. Try to submit a work, fill in the profile, and submit.
- **Stage:**
  - The signup and reset emails arrive.
  - The message headers show SPF, DKIM and DMARC passing.
  - The Turnstile widget renders and passes on the `run.app` URL.

## Open Questions

1. **Gate submissions on a complete profile, or only remind?** The draft
   does both: a banner for everyone and a gate on *Submit a work*.
**Answer** Banner only. Changes to the works app are out of scope. Nothing in works should change. The gates will be added there separately, and are not necessary for this effort. Only make changes to the accounts app and whatever project-level files are associated (e.g. settings, base.html, etc.). 
2. **What makes a profile "complete"?** The draft uses first and last name
   only. Should it also include institution, branch of service, veteran
   status, a bio or anything else? Any new fields also need adding to
   `Profile`.
**Answer** Defer a full profile design to a later effort by adding only the idea to the backlog - no design draft, just log the idea. Can be first and last name for the current design (DES-012).
3. **Custom user model now, or `auth.User` with username = email (as in
   hl_main)?** The draft keeps `auth.User`. A custom model is cleaner but means
   resetting the `accounts` and `works` migrations (and the stage DB). It only
   gets more expensive later.
**Answer** auth.User with username = email. No custom user - the change is unnecessarily disruptive for little pay off.
4. **Full hl_main-style email-first signup, or allauth's built-in signup with
   mandatory verification?** The draft ports hl_main's flow (no `User` until
   verified, no enumeration). The built-in one is far less code but stores
   unverified users.
**Answer** Porting hl_main's flow as in the draft is approved.
5. **Sender address and domain.** Should email come from `info@hiredlabs.org`
   through the existing Google Workspace SMTP, or from a
   `veteranacademicexchange.org` address? The second needs DNS (SPF, DKIM,
   DMARC) and may need DES-009 first. Who owns the SMTP credentials and the
   Cloudflare account for the Turnstile site keys?
**Answer** `info@hiredlabs.org` through the existing Google Workspace SMTP exactly like hl_main. HiredLabs currently owns all the keys and credentials needed, and will provide them if VAE goes to full production with a custom URL (DES-009) up until VAE is not maintained by HiredLabs, at which point whoever takes over will provide keys and certificates.
6. **Turnstile test-key defaults in `base.py`** (like hl_main), or only in
   `dev.py` and `test.py` (keeping DES-003's "base.py reads nothing" rule)?
   The draft leans towards `dev.py` and `test.py`.
**Answer** Follow current project rules and norms (DES-003).
7. **Existing users on stage.** Are there any real accounts worth migrating,
   or can stage users be wiped and the superuser recreated with an email
   username?
**Answer** Staging data will be wiped before this goes to stage regardless, so there are no users to keep.
8. **Changing the email address.** Leave it out for now (admins can change it)
   or include allauth's email management page in this design?
**Answer** Add it to the backlog as a separate effort.
9. **Login by emailed code** as an option next to passwords: now, later or
   never? 
**Answer** Now.
10. **`reviewer_view` has no permission check** (only the nav link is hidden;
    there's an xfail for it). Should it be logged as a BUG and fixed
    separately, or folded into this work?
**Answer** Logged as a bug and fixed separately.
11. **Cleanup of abandoned `PendingSignup` rows.** Leave them for now (low
    volume), or add a small command that deletes rows older than 30 days, as
    hl_main does?
**Answer** add the cleanup command like in hl_main 

## Changelog

- 2026-12-03 — Created as a draft for review.
- 2026-12-03 - Reviewed and updated.
